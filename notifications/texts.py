"""Words sent by SMS, in the patient's language.

Families share phones, so never add a name, service, room or illness.
Stay under 160 characters and avoid letters such as "ê" and "ô": they are not
in the basic SMS alphabet and would double the price.
"""

SMS_TEXTS = {
    'rw': {
        'ticket': 'HOSFLOW: nimero yawe ni {number}. Tegereza ko igaragara kuri ekara.',
        'soon': 'HOSFLOW: nimero {number} iri hafi guhamagarwa. Garuka aho bategerereza.',
    },
    'en': {
        'ticket': 'HOSFLOW: your number is {number}. '
                  'Please wait until it appears on the screen.',
        'soon': 'HOSFLOW: number {number} will be called soon. '
                'Please come back to the waiting area.',
    },
    'fr': {
        'ticket': "HOSFLOW : votre numéro est {number}. "
                  "Veuillez attendre qu'il s'affiche à l'écran.",
        'soon': "HOSFLOW : le tour du numéro {number} approche. "
                "Veuillez revenir dans la salle d'attente.",
    },
}
