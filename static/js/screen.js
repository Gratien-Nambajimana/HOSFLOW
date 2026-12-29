// Waiting-room screen: asks the hospital server for changes every 3 seconds.
const url = document.body.dataset.url;
const byId = (id) => document.getElementById(id);
let known = null; // calls already shown, to notice new ones
let failures = 0;
let announcements = [];
let turn = 0;
let audio = null;

function element(tag, text, className = '') {
  const node = document.createElement(tag);
  node.textContent = text; // textContent, so text can never run as code
  node.className = className;
  return node;
}

function chime() {
  if (!audio) return;
  [660, 880].forEach((pitch, i) => {
    const tone = audio.createOscillator();
    const volume = audio.createGain();
    const at = audio.currentTime + i * 0.35;
    tone.frequency.value = pitch;
    volume.gain.setValueAtTime(0.4, at);
    volume.gain.exponentialRampToValueAtTime(0.001, at + 0.6);
    tone.connect(volume).connect(audio.destination);
    tone.start(at);
    tone.stop(at + 0.6);
  });
}

function show(data) {
  byId('called').replaceChildren(...data.called.map((call) => {
    const row = element('li', '', call.is_new ? 'new' : '');
    row.append(element('b', call.ticket), element('span', `→ ${call.room}`));
    return row;
  }));
  byId('waiting').replaceChildren(
    ...data.waiting.map((line) => element('p', line.join('  '))),
  );
  announcements = data.announcements;
  const calls = data.called.filter((c) => c.is_new).map((c) => c.ticket + c.time);
  if (known && calls.some((call) => !known.has(call))) chime();
  known = new Set(calls);
}

async function refresh() {
  try {
    // Without cookies, so an open screen never keeps a staff login alive.
    const response = await fetch(url, {
      credentials: 'omit', cache: 'no-store', signal: AbortSignal.timeout(5000),
    });
    if (!response.ok) throw new Error(response.status);
    show(await response.json());
    failures = 0;
  } catch {
    failures += 1;
  }
  byId('offline').hidden = failures < 3;
  setTimeout(refresh, 3000);
}

function tick() {
  byId('clock').textContent = new Date().toLocaleTimeString('fr', {
    hour: '2-digit', minute: '2-digit',
  });
}

function nextAnnouncement() {
  byId('announcement').textContent = announcements.length
    ? announcements[turn++ % announcements.length] : '';
}

// Browsers allow sound only after someone has clicked on the page.
byId('sound').addEventListener('click', (event) => {
  audio = new AudioContext();
  event.target.hidden = true;
  chime();
});

tick();
setInterval(tick, 5000);
setInterval(nextAnnouncement, 7000);
if (url) refresh().then(nextAnnouncement);
