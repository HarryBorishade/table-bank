import json
import sqlite3
import unittest

from bank import transact


class PlayerManagementTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.executescript('''
            CREATE TABLE games (id TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE seats (game TEXT, seat TEXT, code TEXT, session TEXT,
                                PRIMARY KEY (game, seat), UNIQUE (game, code));
            CREATE TABLE requests (game TEXT, actor TEXT, id TEXT, PRIMARY KEY (game, actor, id));
        ''')
        result, _ = self.send(True, {
            'op': 'new', 'game': '', 'names': ['Alice', 'Bob'], 'mode': 'strict',
            'edition': 'uk', 'host': '2'
        })
        self.game_id = result['game']['id']
        self.codes = result['codes']

    def tearDown(self):
        self.db.close()

    def send(self, banker, data, session=''):
        try:
            result = transact(self.db, banker, session, data, 'http://127.0.0.1:8766')
            self.db.commit()
            return result
        except Exception:
            self.db.rollback()
            raise

    def test_add_player_gets_starting_balance_and_new_code(self):
        result, _ = self.send(True, {
            'op': 'add_player', 'game': self.game_id, 'name': 'Cara', 'request': 'a' * 32
        })
        player = result['game']['players']['3']
        self.assertEqual(player, {'name': 'Cara', 'cash': 1500, 'out': False})
        self.assertRegex(result['codes']['3'], r'^\d{8}$')

    def test_only_banker_can_add_players(self):
        _, session = self.send(False, {'op': 'join', 'game': self.game_id, 'code': self.codes['2']})
        with self.assertRaisesRegex(ValueError, 'Only the banker'):
            self.send(False, {
                'op': 'add_player', 'game': self.game_id, 'name': 'Cara', 'request': 'b' * 32
            }, session)

    def test_add_rejects_duplicate_names_and_a_seventh_active_player(self):
        with self.assertRaisesRegex(ValueError, 'different player name'):
            self.send(True, {
                'op': 'add_player', 'game': self.game_id, 'name': 'alice', 'request': 'c' * 32
            })
        for index, name in enumerate(('Cara', 'Dan', 'Eli', 'Fran'), start=1):
            self.send(True, {
                'op': 'add_player', 'game': self.game_id, 'name': name,
                'request': f'{index:032d}'
            })
        with self.assertRaisesRegex(ValueError, 'six active players'):
            self.send(True, {
                'op': 'add_player', 'game': self.game_id, 'name': 'Gina', 'request': 'd' * 32
            })

    def test_remove_revokes_session_handles_debts_and_can_be_undone(self):
        _, session = self.send(False, {'op': 'join', 'game': self.game_id, 'code': self.codes['2']})
        row = self.db.execute('SELECT body FROM games WHERE id=?', (self.game_id,)).fetchone()
        game = json.loads(row[0])
        game['debts'] = [
            {'from': '2', 'to': '1', 'amount': 100, 'title': 'Rent', 'id': 'owed-by-bob'},
            {'from': '1', 'to': '2', 'amount': 50, 'title': 'Rent', 'id': 'owed-to-bob'}
        ]
        game['pending'] = {
            'bob-request': {'actor': '2', 'plan': {'payments': [['2', '1', 10]]}},
            'alice-request': {'actor': '1', 'plan': {'payments': [['1', '0', 10]]}}
        }
        self.db.execute('UPDATE games SET body=? WHERE id=?', (json.dumps(game), self.game_id))
        self.db.commit()

        result, _ = self.send(True, {
            'op': 'remove_player', 'game': self.game_id, 'seat': '2', 'request': 'e' * 32
        })
        removed_game = result['game']
        self.assertTrue(removed_game['players']['2']['out'])
        self.assertTrue(removed_game['players']['2']['removed'])
        self.assertEqual(removed_game['host'], '')
        self.assertEqual(removed_game['debts'], [])
        self.assertEqual(list(removed_game['pending']), ['alice-request'])
        self.assertIn('Removed from game', removed_game['log'][-1]['title'])
        seat = self.db.execute('SELECT code, session FROM seats WHERE game=? AND seat=?',
                               (self.game_id, '2')).fetchone()
        self.assertEqual(seat, (None, None))
        disconnected, _ = self.send(False, {'op': 'read'}, session)
        self.assertIsNone(disconnected['game'])
        self.assertIsNone(disconnected['actor'])

        undone, _ = self.send(True, {
            'op': 'undo', 'game': self.game_id, 'id': removed_game['log'][-1]['id'],
            'request': 'f' * 32
        })
        self.assertFalse(undone['game']['players']['2']['out'])
        self.assertEqual(undone['game']['host'], '2')

    def test_cannot_remove_the_last_active_player(self):
        self.send(True, {
            'op': 'remove_player', 'game': self.game_id, 'seat': '2', 'request': '1' * 32
        })
        with self.assertRaisesRegex(ValueError, 'at least one active player'):
            self.send(True, {
                'op': 'remove_player', 'game': self.game_id, 'seat': '1', 'request': '2' * 32
            })


if __name__ == '__main__':
    unittest.main()
