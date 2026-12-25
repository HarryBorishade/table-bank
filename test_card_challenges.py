import unittest

from rules import BANK, handle, new_game, post, quote


class CardChallengeTests(unittest.TestCase):
    def new_game(self, mode='house'):
        return new_game({
            'names': ['Alice', 'Bob', 'Cara'], 'mode': mode, 'edition': 'uk', 'host': ''
        })

    def post_card(self, game, key, seat='1', approved=False, actor=None, **values):
        plan = quote(game, {'kind': 'card', 'seat': seat, 'key': key, **values})
        post(game, plan, actor or seat, approved)
        return game['log'][-1]

    def challenge_and_reverse(self, game, receipt, challenger='2'):
        self.assertEqual(handle(game, challenger, {
            'op': 'challenge', 'id': receipt['id'], 'reason': 'That card was not drawn.'
        }), 'Challenge sent to the banker')
        self.assertEqual(handle(game, BANK, {'op': 'reverse', 'id': receipt['id']}), 'Claim overturned')
        return game['log'][-1]

    def test_debit_card_can_be_challenged_and_refunded(self):
        game = self.new_game()
        receipt = self.post_card(game, 'doctor')

        self.assertEqual(game['players']['1']['cash'], 1450)
        reversal = self.challenge_and_reverse(game, receipt)

        self.assertEqual(game['players']['1']['cash'], 1500)
        self.assertEqual(game['debts'], [])
        self.assertEqual(reversal['payments'], [[BANK, '1', 50]])

    def test_card_transfers_to_other_players_are_reversed(self):
        game = self.new_game()
        receipt = self.post_card(game, 'chair')

        self.challenge_and_reverse(game, receipt)

        self.assertEqual([game['players'][seat]['cash'] for seat in ('1', '2', '3')],
                         [1500, 1500, 1500])

    def test_approved_birthday_claim_can_be_challenged(self):
        game = self.new_game()
        receipt = self.post_card(game, 'birthday', approved=True)

        self.challenge_and_reverse(game, receipt)

        self.assertEqual([game['players'][seat]['cash'] for seat in ('1', '2', '3')],
                         [1500, 1500, 1500])

    def test_banker_recorded_card_can_be_challenged_by_another_player(self):
        game = self.new_game()
        receipt = self.post_card(game, 'dividend', approved=True, actor=BANK)

        with self.assertRaisesRegex(ValueError, 'another player'):
            handle(game, '1', {
                'op': 'challenge', 'id': receipt['id'], 'reason': 'I entered this claim.'
            })
        self.challenge_and_reverse(game, receipt)

        self.assertEqual(game['players']['1']['cash'], 1500)

    def test_existing_unreviewed_bank_reward_challenge_still_works(self):
        game = self.new_game()
        plan = quote(game, {'kind': 'bank', 'seat': '1', 'reason': 'GO'})
        post(game, plan, '1')
        receipt = game['log'][-1]

        self.challenge_and_reverse(game, receipt)

        self.assertEqual(game['players']['1']['cash'], 1500)

    def test_no_cash_card_can_be_challenged(self):
        game = self.new_game()
        receipt = self.post_card(game, 'jail')

        reversal = self.challenge_and_reverse(game, receipt)

        self.assertEqual(reversal['payments'], [])
        self.assertEqual(receipt['decision'], 'reverse')

    def test_overturn_cancels_unpaid_amount_and_undo_restores_it(self):
        game = self.new_game()
        game['players']['1']['cash'] = 20
        receipt = self.post_card(game, 'doctor')
        self.assertEqual(game['debts'][0]['amount'], 30)

        reversal = self.challenge_and_reverse(game, receipt)

        self.assertEqual(game['players']['1']['cash'], 20)
        self.assertEqual(game['debts'], [])
        handle(game, BANK, {'op': 'undo', 'id': reversal['id']})
        self.assertEqual(game['players']['1']['cash'], 0)
        self.assertEqual(game['debts'][0]['amount'], 30)
        self.assertNotIn('decision', receipt)

    def test_only_another_player_can_challenge_in_house_rules(self):
        game = self.new_game()
        receipt = self.post_card(game, 'stock')

        with self.assertRaisesRegex(ValueError, 'another player'):
            handle(game, '1', {
                'op': 'challenge', 'id': receipt['id'], 'reason': 'I want to change this.'
            })
        strict = self.new_game(mode='strict')
        strict_receipt = self.post_card(strict, 'stock')
        with self.assertRaisesRegex(ValueError, 'another player'):
            handle(strict, '2', {
                'op': 'challenge', 'id': strict_receipt['id'], 'reason': 'Strict mode.'
            })


if __name__ == '__main__':
    unittest.main()
