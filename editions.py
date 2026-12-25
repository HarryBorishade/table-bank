"""Card effects and standard bank payments for the physical Classic boards."""


def classic(uk):
    station = 'station' if uk else 'railroad'
    red, blue, pink, trip = (
        ('Trafalgar Square', 'Mayfair', 'Pall Mall', 'King’s Cross Station') if uk
        else ('Illinois Avenue', 'Boardwalk', 'St. Charles Place', 'Reading Railroad')
    )
    # Entries describe the effect of the physical card, not a virtual draw.
    chance = {
        'go': dict(name='Advance to GO', amount=200),
        'red': dict(name=red, move=24),
        'blue': dict(name=blue, move=39),
        'pink': dict(name=pink, move=11),
        'station': dict(name='Nearest ' + station, move='station', copies=2),
        'utility': dict(name='Nearest utility', move='utility'),
        'dividend': dict(name='Bank dividend', amount=50),
        'chance_pass': dict(name='Get Out of Jail Free', note='Keep the physical card until it is used or traded.'),
        'back': dict(name='Back three spaces', move='back'),
        'jail': dict(name='Go to Jail', note='Go straight to Jail. No GO salary.'),
        'repairs': dict(name='General repairs', repairs=[25, 100]),
        'speed': dict(name='Speeding fine', amount=-15),
        'trip': dict(name=trip, move=5),
        'chair': dict(name='Chairman of the Board', each=-50),
        'loan': dict(name='Building loan matures', amount=150),
    }
    chest = {
        'chest_go': dict(name='Advance to GO', amount=200),
        'error': dict(name='Bank error in your favour', amount=200),
        'doctor': dict(name='Doctor’s fee', amount=-50),
        'stock': dict(name='Sale of stock', amount=50),
        'chest_pass': dict(name='Get Out of Jail Free', note='Keep the physical card until it is used or traded.'),
        'chest_jail': dict(name='Go to Jail', note='Go straight to Jail. No GO salary.'),
        'holiday': dict(name='Holiday fund', amount=100),
        'refund': dict(name='Income tax refund', amount=20),
        'birthday': dict(name='Birthday', each=10),
        'insurance': dict(name='Life insurance', amount=100),
        'hospital': dict(name='Hospital fees', amount=-100),
        'school': dict(name='School fees', amount=-50),
        'consult': dict(name='Consultancy fee', amount=25),
        'street': dict(name='Street repairs', repairs=[40, 115]),
        'beauty': dict(name='Beauty contest · second prize', amount=10),
        'inherit': dict(name='Inheritance', amount=100),
    }
    for deck, cards in [('Chance', chance), ('Community Chest', chest)]:
        for card in cards.values():
            card['deck'] = deck
    return dict(title='UK Classic' if uk else 'US Classic', symbol='£' if uk else '$', start=1500,
                salary=200, income=200, tax=100, taxName='Super Tax' if uk else 'Luxury Tax',
                jail=50, cards=chance | chest)


EDITIONS = {'uk': classic(True), 'us': classic(False)}
