# HOSFLOW

Hospital Access and Patient Flow Management System for Rwanda. It registers
patients, prints queue tickets, calls patients on a waiting-room screen and
shows directions, in Kinyarwanda, English and French. It runs on the hospital's
own network and needs no internet. Patients need no phone.

**HOSFLOW never diagnoses, triages or suggests urgency.** Only a nurse or
doctor can mark a ticket urgent, and the decision is logged.

> Status: in development. Not ready for real patient data; see
> [Before a hospital trial](#before-a-hospital-trial).

## Try it on your computer (Windows)

```powershell
python -m venv myenv
myenv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

In `.env`, set `SECRET_KEY` (the file explains how) and `DEBUG=True`. Then:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py create_demo_data
python manage.py runserver
```

`create_demo_data` prints the demo usernames and their password once.

| Page | Address | Who |
|---|---|---|
| Work | http://127.0.0.1:8000/ | Staff; each role gets its own start page |
| Waiting-room screen | http://127.0.0.1:8000/screen/ | Everyone, no login |
| Directions | http://127.0.0.1:8000/directions/ | Everyone, no login |
| Setup | http://127.0.0.1:8000/admin/ | Superuser: services, rooms, directions, announcements, logbook |

## Roles

| Role | Can do |
|---|---|
| Receptionist | Find, register, edit and hide patients; give and cancel tickets |
| Nurse | The same, and call patients of their own services |
| Doctor | See and call only patients waiting for their own services |
| Service staff | See and call patients of their own services, e.g. pharmacy; cannot mark urgency |
| Administrator | Staff accounts, reports, restoring hidden records; no patient names |

## Code

| App | Purpose |
|---|---|
| `accounts` | Staff, roles, start pages |
| `hospitals` | Hospital, services, rooms |
| `patients` | Registration, search, duplicate warnings |
| `queues` | Visits, tickets, calling patients |
| `notifications` | Waiting-room screen, announcements and SMS |
| `navigation` | Directions |
| `analytics` | Totals for administrators |
| `audit` | Permanent logbook |

The rules of each app are in its `services.py`; views only handle pages.

## Queue only

A hospital that already registers patients elsewhere can use HOSFLOW just for
the queue. In `/admin/`, open the hospital and untick **Register patients**.
Reception then gives tickets without asking who the patient is, and no names
are stored or shown. Tick it again to return; nothing is deleted.

## SMS (optional)

Patients who agree get an SMS with their number, and another when at most three
people are before them. Messages never contain a name, service or illness. Keep
this running next to the server:

```powershell
python manage.py send_sms
```

By default it only **shows** messages in the terminal. To send real ones, add a
sender for the chosen SMS company or GSM modem in `notifications/senders.py` and
set `SMS_SENDER` in `.env`. The words are in `notifications/texts.py`.

## Tests

```powershell
python manage.py test
```

One test checks many desks working at once. It is skipped on SQLite and runs
when `DATABASE_URL` points to PostgreSQL.

## Translations

Edit `locale/rw/LC_MESSAGES/django.po` (or `fr`), then:

```powershell
pip install babel
pybabel compile -d locale -D django
```

The words on printed tickets are in `queues/texts.py`. The Kinyarwanda texts are
a draft and must be checked by a Kinyarwanda speaker.

## Running on a hospital server

1. Install PostgreSQL, create a database, and set `DATABASE_URL` in `.env`.
2. In `.env`, set `DEBUG=False`, a new `SECRET_KEY`, and `ALLOWED_HOSTS` to the
   server's address.
3. Run `python manage.py migrate`, `python manage.py collectstatic` and
   `python manage.py createsuperuser`. In `/admin/`, add the hospital, then run
   `python manage.py create_default_services`.
4. Start it with `waitress-serve --listen=0.0.0.0:8000 config.wsgi:application`.

### Before a hospital trial

- [ ] All tests pass on PostgreSQL, including the "many desks" test
- [ ] HTTPS is set up, then `USE_HTTPS=True`
- [ ] The login limit sees each computer's own address behind the HTTPS server
- [ ] Daily encrypted backups (`pg_dump`), and restoring one has been tested
- [ ] The server's disk is encrypted, and it has a battery (UPS)
- [ ] A Kinyarwanda speaker has checked all texts
- [ ] The hospital has confirmed its duties under Law No. 058/2021 on personal data
- [ ] If SMS is used: a real sender is connected, and the hospital has agreed terms
      with the SMS company, which will see patients' phone numbers
- [ ] Staff have practised with invented patients

### If the power or server fails

Keep numbered paper tickets and a paper list at every service. Call patients by
number, never by name and illness. When HOSFLOW is back, start new tickets for
the patients who are still waiting; do not mix paper and HOSFLOW numbers.
