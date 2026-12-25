"""Cash ledger for a physical game. All amounts are whole game units."""

from copy import deepcopy
from datetime import datetime, timedelta, timezone
from secrets import token_hex

from editions import EDITIONS

BANK = '0'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, minimum=1, maximum=1_000_000_000):
    require(type(value) is int and minimum <= value <= maximum,
            f'Enter a whole number between {minimum:,} and {maximum:,}.')
    return value


def label(value, limit=80):
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit and value.isprintable(),
            f'Enter a description of up to {limit} characters.')
    return value.strip()


def new_game(data):
    names = data.get('names')
    require(isinstance(names, list) and 2 <= len(names) <= 6, 'Add two to six players.')
    names = [label(name, 22) for name in names]
    require(len(set(name.casefold() for name in names)) == len(names), 'Use different player names.')
    mode = data.get('mode')
    require(mode in ('strict', 'house'), 'Choose a mode.')
    edition = data.get('edition')
    if edition == 'other':
        rules = dict(title=label(data.get('title'), 30), symbol=label(data.get('symbol'), 4),
                     start=number(data.get('start')), salary=number(data.get('salary'), 0),
                     income=number(data.get('income'), 0), tax=number(data.get('tax'), 0),
                     jail=number(data.get('jail'), 0), taxName='Second tax', cards={})
    else:
        require(edition in EDITIONS, 'Choose a board.')
        rules = deepcopy(EDITIONS[edition])
    players = {str(i): dict(name=name, cash=rules['start'], out=False)
               for i, name in enumerate(names, 1)}
    host = data.get('host', '')
    require(host == '' or host in players, 'Choose your seat.')
    return dict(id=token_hex(8), mode=mode, rules=rules, host=host, players=players,
                debts=[], pending={}, log=[], revision=0)


def add_player(game, name):
    players = game['players']
    require(sum(not player['out'] for player in players.values()) < 6,
            'A game can have at most six active players.')
    name = label(name, 22)
    require(name.casefold() not in {player['name'].casefold() for player in players.values()},
            'Use a different player name.')
    seat = str(max((int(seat) for seat in players), default=0) + 1)
    players[seat] = dict(name=name, cash=game['rules']['start'], out=False)
    return seat


def remove_player(game, seat):
    players = game['players']
    require(isinstance(seat, str) and seat in players and not players[seat]['out'],
            'Choose an active player.')
    require(sum(not player['out'] for player in players.values()) > 1,
            'Keep at least one active player.')
    name = players[seat]['name']
    post(game, dict(kind='bankrupt', seat=seat, title=name + ' · Removed from game',
                    note='Resolve the player’s physical assets at the table.',
                    payments=[], compulsory=True, review=False), BANK, True)
    players[seat]['removed'] = True
    if game['host'] == seat:
        game['host'] = ''
    game['pending'] = {
        code: request for code, request in game['pending'].items()
        if request['actor'] != seat and not any(
            seat in payment[:2] for payment in request['plan']['payments'])
    }


def quote(game, action):
    """Calculate the cash effect without changing a balance."""
    players, rules = game['players'], game['rules']
    active = [seat for seat, player in players.items() if not player['out']]
    kind, seat = action.get('kind'), action.get('seat')
    require(seat in active and len(active) > 1, 'Choose an active player.')
    plan = dict(kind=kind, seat=seat, title='', note='', payments=[], compulsory=False, review=False)
    payments = plan['payments']
    money = rules['symbol']

    if kind in ('pay', 'bill'):
        other = action.get('other')
        require(other in active and other != seat, 'Choose another player.')
        plan['title'] = label(action.get('reason'))
        require(plan['title'] in ('Rent', 'Trade', 'Other payment'), 'Choose a player payment.')
        plan['review'] = kind == 'bill'
        plan['compulsory'] = kind == 'bill' or plan['title'] == 'Rent'
        payments.append([seat, other, number(action.get('amount'))])

    elif kind == 'bank':
        reason = action.get('reason')
        fixed = {'GO': rules['salary'], 'Income Tax': -rules['income'],
                 rules['taxName']: -rules['tax'], 'Leave Jail': -rules['jail']}
        plan['compulsory'] = reason not in ('Buy property', 'Auction', 'Buy building',
                                            'Building auction', 'Redeem mortgage')
        if reason in fixed:
            amount = fixed[reason]
            require(amount, 'This board has no payment for that event.')
        else:
            amount = number(action.get('amount'))
            if reason in ('Buy property', 'Auction', 'Buy building', 'Building auction'):
                amount = -amount
                if 'auction' in reason.lower() and rules['cards']:
                    require(amount <= -10, 'Classic bids start at 10.')
            elif reason in ('Redeem mortgage', 'Mortgage interest'):
                interest = (amount + 9) // 10
                amount = -interest if reason == 'Mortgage interest' else -(amount + interest)
            elif reason == 'Sell building':
                require(amount % 2 == 0, 'Use the full building price printed on the deed.')
                amount //= 2
            elif reason == 'custom':
                reason = label(action.get('description'))
                require(action.get('direction') in ('pay', 'collect'), 'Choose pay or collect.')
                if action['direction'] == 'pay':
                    amount = -amount
            else:
                require(reason == 'Mortgage', 'Choose a bank payment.')
            # The banker checks amounts that depend on a physical deed.
            plan['review'] = True
        plan['title'] = reason
        plan['compulsory'] = plan['compulsory'] and amount < 0
        if reason in ('Mortgage', 'Redeem mortgage', 'Mortgage interest'):
            plan['note'] = f"Printed mortgage value {money}{action['amount']:,}"
        if reason == 'Sell building':
            plan['note'] = 'Half the listed building price'
        payments.append([seat, BANK, -amount] if amount < 0 else [BANK, seat, amount])

    elif kind == 'card':
        key = action.get('key')
        require(key in rules['cards'], 'Choose the physical card.')
        card = rules['cards'][key]
        plan['title'] = card['deck'] + ' · ' + card['name']
        plan['compulsory'] = True
        if 'amount' in card:
            amount = card['amount']
            payments.append([seat, BANK, -amount] if amount < 0 else [BANK, seat, amount])
        elif 'each' in card:
            amount = card['each']
            for player in active:
                if player != seat:
                    payments.append([seat, player, -amount] if amount < 0 else [player, seat, amount])
            plan['review'] = amount > 0
        elif 'repairs' in card:
            houses = number(action.get('houses'), 0, 32)
            hotels = number(action.get('hotels'), 0, 12)
            house, hotel = card['repairs']
            plan['note'] = f'{houses} houses and {hotels} hotels'
            if houses or hotels:
                payments.append([seat, BANK, houses * house + hotels * hotel])
        elif 'move' in card:
            source = action.get('source')
            require(source in (7, 22, 36), 'Choose the Chance square.')
            move = card['move']
            destination = {'station': {7: 15, 22: 25, 36: 5},
                           'utility': {7: 12, 22: 28, 36: 12},
                           'back': {7: 4, 22: 19, 36: 33}}.get(move, {}).get(source, move)
            if destination < source and move != 'back':
                payments.append([BANK, seat, rules['salary']])
            if destination == 4:
                plan['note'] = 'Income Tax'
                payments.append([seat, BANK, rules['income']])
            elif destination == 33:
                plan['note'] = 'Draw a Community Chest card and record it separately.'
            else:
                plan['note'] = 'Pay requested rent or buy or auction the unowned property at the table.'
                owner = action.get('other')
                if owner:
                    require(owner in active and owner != seat, 'Choose the owner.')
                    if move == 'utility':
                        amount = number(action.get('dice'), 2, 12) * 10
                        plan['note'] = f"Fresh roll of {action['dice']} × 10"
                    elif move == 'station':
                        count = number(action.get('stations'), 1, 4)
                        amount = 50 * 2 ** (count - 1)
                        plan['note'] = f'{count} stations · double rent'
                    else:
                        amount = number(action.get('amount'))
                        plan['note'] = 'Rent from the title deed'
                    payments.append([seat, owner, amount])
        else:
            plan['note'] = card['note']

    elif kind == 'bankrupt':
        require(any(d['from'] == seat for d in game['debts']), 'This player has no outstanding bill.')
        plan['title'] = players[seat]['name'] + ' · Bankruptcy'
        plan['note'] = 'Close unpaid bills. Handle the physical assets at the table.'
    else:
        raise ValueError('Choose a transaction.')

    if not plan['compulsory'] and payments and payments[0][0] == seat:
        require(players[seat]['cash'] >= payments[0][2], 'Insufficient funds. Raise cash first.')
    return plan


def post(game, plan, actor, approved=False):
    """Apply one atomic receipt, including any arrears settled by its proceeds."""
    players, debts = game['players'], game['debts']
    receipt = dict(plan, id=token_hex(8), actor=actor, approved=approved,
                   time=datetime.now(timezone.utc).isoformat(timespec='seconds'), settled=[])
    game['undo'] = {key: deepcopy(game[key]) for key in ('players', 'debts', 'host')}
    game['log'].append(receipt)
    if plan['kind'] == 'bankrupt':
        seat = plan['seat']
        players[seat]['out'] = True
        debts[:] = [d for d in debts if d['from'] != seat]
        for debt in debts:
            if debt['to'] == seat:
                debt['to'] = BANK
    # Credit the GO salary before taking rent on a movement card.
    for src, dst, amount in plan['payments']:
        paid = amount if src == BANK else min(amount, players[src]['cash'])
        if src != BANK:
            players[src]['cash'] -= paid
        if dst != BANK:
            players[dst]['cash'] += paid
        if paid < amount:
            debts.append({'from': src, 'to': dst, 'amount': amount - paid,
                          'title': plan['title'], 'id': receipt['id']})

    # A creditor can also owe money. Offset circular bills before forwarding cash.
    while any(players[d['from']]['cash'] for d in debts):
        first = {}
        for debt in debts:
            first.setdefault(debt['from'], debt)
        for debtor in first:
            path = {}
            seat = debtor
            while seat in first and seat not in path:
                path[seat] = first[seat]
                seat = first[seat]['to']
            if seat in path and players[debtor]['cash']:
                cycle = list(path.values())[list(path).index(seat):]
                offset = min(d['amount'] for d in cycle)
                for d in cycle:
                    d['amount'] -= offset
                    receipt['settled'].append([d['from'], d['to'], offset])
                break
        for debt in debts:
            src, dst = debt['from'], debt['to']
            paid = min(debt['amount'], players[src]['cash'])
            if paid:
                players[src]['cash'] -= paid
                if dst != BANK:
                    players[dst]['cash'] += paid
                debt['amount'] -= paid
                receipt['settled'].append([src, dst, paid])
        debts[:] = [d for d in debts if d['amount']]
    receipt['owed'] = [d.copy() for d in debts if d['id'] == receipt['id']]
    return 'Recorded'


def reverse_claim(game, receipt):
    """Reverse cash already paid for a challenged claim and cancel its remaining debt."""
    code = receipt['id']
    unpaid = {}
    for debt in game['debts']:
        if debt['id'] == code:
            pair = debt['from'], debt['to']
            unpaid[pair] = unpaid.get(pair, 0) + debt['amount']
    payments = []
    for source, destination, amount in receipt['payments']:
        pair = source, destination
        still_owed = min(amount, unpaid.get(pair, 0))
        unpaid[pair] = unpaid.get(pair, 0) - still_owed
        paid = amount - still_owed
        if paid:
            payments.append([destination, source, paid])

    previous_debts = deepcopy(game['debts'])
    game['debts'][:] = [debt for debt in game['debts'] if debt['id'] != code]
    reversal = dict(kind='reversal', title='Reversal · ' + receipt['title'],
                    seat=receipt['seat'], review=False,
                    note='Banker overturned the disputed claim.', payments=payments,
                    compulsory=True, original=code)
    post(game, reversal, BANK, True)
    game['undo']['debts'] = previous_debts
    return 'Claim overturned'


def handle(game, actor, data):
    """The local banker is seat zero. A phone can act only for its paired seat."""
    op = data.get('op')
    pending = game['pending']
    banker = actor == BANK
    if not banker:
        require(not game['players'][actor]['out'], 'This seat is out of the game.')
    if op in ('preview', 'submit'):
        action = data.get('action')
        require(isinstance(action, dict), 'Choose a transaction.')
        plan = quote(game, action)
        seat, kind = plan['seat'], plan['kind']
        if kind == 'bill':
            require(banker or actor == plan['payments'][0][1], 'Request a payment to your own seat.')
        else:
            require(banker or actor == seat, 'Choose your own payment.')
        require(kind != 'bankrupt' or banker, 'Only the banker can record this.')
        if not banker and game['mode'] == 'house' and plan['payments'] and plan['payments'][0][0] == BANK:
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=1)
            plan['review'] |= any(r['seat'] == seat and r['title'] == plan['title'] and not r.get('undone')
                                  and datetime.fromisoformat(r['time']) >= cutoff for r in game['log'])
        plan['review'] = not banker and (game['mode'] == 'strict' or plan['review'])
        if op == 'preview':
            return plan
        require(data.get('plan') == plan, 'The terms changed. Review the new amount first.')
        require(not any(p['plan']['title'] == plan['title'] and p['plan']['payments'] == plan['payments']
                        and p['plan']['seat'] == seat for p in pending.values()), 'This entry is already waiting.')
        if plan['review']:
            code = token_hex(8)
            pending[code] = dict(id=code, actor=actor, action=action, plan=plan)
            return 'Sent to the banker'
        return post(game, plan, actor, banker)

    code = data.get('id')
    if op in ('approve', 'decline'):
        require(code in pending, 'This request has already been handled.')
        request = pending[code]
        require(banker or (op == 'decline' and request['actor'] == actor), 'Only the banker can approve this.')
        if op == 'decline':
            del pending[code]
            return 'Request closed'
        plan = quote(game, request['action'])
        plan['review'] = True
        require(request['plan'] == plan, 'Terms changed. Decline this request and enter it again.')
        del pending[code]
        return post(game, plan, request['actor'], banker)

    if op == 'undo':
        require(banker and game.get('undo') and game['log'][-1]['id'] == code, 'Only the latest entry can be undone.')
        game.update(game.pop('undo'))
        last = game['log'][-1]
        last['undone'] = True
        last.pop('challenge', None)
        if last['kind'] == 'reversal':
            original = next(r for r in game['log'] if r['id'] == last['original'])
            original.pop('decision')
        return 'Entry undone'

    receipt = next((r for r in game['log'] if r['id'] == code), None)
    require(receipt and not receipt.get('undone'), 'Choose an active receipt.')
    if op == 'challenge':
        card_claim = (receipt['kind'] == 'card' and receipt['seat'] != actor
                      and receipt['actor'] != actor)
        bank_reward = (receipt['kind'] == 'bank' and not receipt['approved'] and receipt['payments']
                       and receipt['payments'][0][0] == BANK and receipt['actor'] not in (BANK, actor))
        require(game['mode'] == 'house' and not receipt.get('challenge') and not receipt.get('decision')
                and (card_claim or bank_reward) and not game['players'][receipt['seat']]['out'],
                'Only another player’s card claim or unreviewed bank reward can be challenged.')
        receipt['challenge'] = dict(by=actor, reason=label(data.get('reason')))
        return 'Challenge sent to the banker'
    require(banker and op in ('uphold', 'reverse') and receipt.get('challenge'), 'Choose an open challenge.')
    receipt['decision'] = op
    if op == 'uphold':
        return 'Claim upheld'
    require(not game['players'][receipt['seat']]['out'], 'This player has left the game.')
    return reverse_claim(game, receipt)
