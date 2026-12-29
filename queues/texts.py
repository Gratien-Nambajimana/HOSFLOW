"""Words printed on tickets.

A ticket uses the patient's language, not the language of the staff member's
screen, so these words are kept apart from the normal page translations.
"""

TICKET_TEXTS = {
    'rw': {
        'your_number': 'Nimero yawe',
        'where': 'Aho ujya',
        'wait': 'Tegereza ko nimero yawe igaragara kuri ekara.',
    },
    'en': {
        'your_number': 'Your number',
        'where': 'Where to go',
        'wait': 'Please wait until your number appears on the screen.',
    },
    'fr': {
        'your_number': 'Votre numéro',
        'where': 'Où aller',
        'wait': 'Veuillez attendre que votre numéro s’affiche à l’écran.',
    },
}
