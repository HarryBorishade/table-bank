"""Run the banker on loopback and the player wallets on the Tailscale address."""

import argparse
import csv
import ipaddress
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import threading
import time
import webbrowser
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from rules import BANK, add_player, handle, new_game, remove_player, require

ROOT = Path(__file__).resolve().parent
TAILNET = ipaddress.ip_network('100.64.0.0/10')
FILES = {'/': ('index.html', 'text/html'), '/wallet.js': ('wallet.js', 'text/javascript'),
         '/style.css': ('style.css', 'text/css'), '/banknote.jpg': ('banknote.jpg', 'image/jpeg')}


def serve_url(port, cli=None):
    """Find a tailnet-only HTTPS route for the player port."""
    cli = cli or ['tailscale']
    try:
        status = json.loads(subprocess.check_output(
            [*cli, 'serve', 'status', '--json'], stderr=subprocess.DEVNULL, timeout=3))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    target = f'http://127.0.0.1:{port}'
    for host, site in status.get('Web', {}).items():
        handler = site.get('Handlers', {}).get('/', {})
        listener = status.get('TCP', {}).get(host.rsplit(':', 1)[-1], {})
        if (handler.get('Proxy') == target and listener.get('HTTPS')
                and not status.get('AllowFunnel', {}).get(host)):
            return 'https://' + host.removesuffix(':443')
    return None


def dedicated_url(port, directory):
    """Reconnect a previously paired Windows node using its own state and pipe."""
    install = Path(os.environ['ProgramFiles']) / 'Tailscale'
    identity = subprocess.check_output(['whoami', '/user', '/fo', 'csv', '/nh'], text=True)
    sid = next(csv.reader([identity.strip()]))[1]
    pipe = fr'\\.\pipe\tailscale-{sid}'
    cli = [str(install / 'tailscale.exe'), '--socket=' + pipe]
    address = serve_url(port, cli)
    if address:
        return address
    # Windows named pipes are not regular files. Use the CLI to check the daemon.
    try:
        running = subprocess.run([*cli, 'status', '--json'], capture_output=True, timeout=3)
    except subprocess.TimeoutExpired:
        running = None
    if running is None or running.returncode:
        subprocess.Popen([str(install / 'tailscaled.exe'), '--windows-mode=dev',
                          '--tun=userspace-networking', '--port=0', '--statedir=' + str(directory)],
                         creationflags=subprocess.CREATE_NO_WINDOW, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    for _ in range(20):
        time.sleep(.25)
        address = serve_url(port, cli)
        if address:
            return address
    raise SystemExit('The dedicated Table Bank node is unavailable. Check its Tailscale Serve route.')


def pair(db, game, seat):
    code = f'{secrets.randbelow(100_000_000):08d}'
    db.execute('INSERT OR REPLACE INTO seats VALUES (?, ?, ?, NULL)', (game, seat, code))


def transact(db, banker, session, data, address):
    # Each mutation reads, checks and writes under one SQLite writer lock.
    op = data.get('op', 'read')
    write = op not in ('read', 'preview')
    db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    current = db.execute('SELECT body FROM games ORDER BY rowid DESC LIMIT 1').fetchone()
    game = json.loads(current[0]) if current else None
    game_id = game['id'] if game else ''
    actor = BANK if banker else None
    cookie = None
    if not banker and game:
        row = db.execute('SELECT seat FROM seats WHERE game=? AND session=?', (game_id, session)).fetchone()
        if row:
            actor = row[0]
    result = dict(banker=banker, address=address if banker else None, actor=actor, game=None)
    if op == 'join':
        require(not banker and game, 'Wait for the banker to start the game.')
        code = data.get('code')
        require(isinstance(code, str) and len(code) == 8, 'Enter the eight digits from the banker.')
        row = db.execute('SELECT seat FROM seats WHERE game=? AND code=?', (game_id, code)).fetchone()
        require(row, 'Check the code or ask the banker for a new one.')
        actor = result['actor'] = row[0]
        cookie = secrets.token_urlsafe(32)
        db.execute('UPDATE seats SET code=NULL, session=? WHERE game=? AND seat=?', (cookie, game_id, actor))
    elif op == 'new':
        require(banker and data.get('game') == game_id, 'Refresh the banker page.')
        game = new_game(data)
        game_id = game['id']
        for seat in game['players']:
            pair(db, game_id, seat)
        db.execute('INSERT INTO games VALUES (?, ?)', (game_id, json.dumps(game)))
    elif op != 'read':
        require(game and actor and game_id == data.get('game'), 'Reconnect to the current game.')
        if op == 'preview':
            return {'plan': handle(game, actor, data)}, None
        request_id = data.get('request')
        require(isinstance(request_id, str) and len(request_id) == 32, 'Refresh and try again.')
        duplicate = db.execute('SELECT 1 FROM requests WHERE game=? AND actor=? AND id=?',
                               (game_id, actor, request_id)).fetchone()
        if duplicate:
            result['message'] = 'Already received'
        else:
            if op in ('add_player', 'remove_player'):
                require(banker and game and data.get('game') == game_id,
                        'Only the banker can manage players in the current game.')
                if op == 'add_player':
                    seat = add_player(game, data.get('name'))
                    pair(db, game_id, seat)
                    result['message'] = 'Player added. Share their code from Invite players.'
                else:
                    seat = data.get('seat')
                    remove_player(game, seat)
                    db.execute('UPDATE seats SET code=NULL, session=NULL WHERE game=? AND seat=?',
                               (game_id, seat))
                    result['message'] = 'Player removed from the game.'
            elif op == 'pair':
                require(banker and data.get('seat') in game['players'], 'Choose a seat on the banker laptop.')
                pair(db, game_id, data['seat'])
                result['message'] = 'New code ready'
            else:
                result['message'] = handle(game, actor, data)
            db.execute('INSERT INTO requests VALUES (?, ?, ?)', (game_id, actor, request_id))
            game['revision'] += 1
            db.execute('UPDATE games SET body=? WHERE id=?', (json.dumps(game), game_id))
    if game and actor:
        game.pop('undo', None)
        result['game'] = game
        if banker:
            result['codes'] = dict(db.execute('SELECT seat, code FROM seats WHERE game=?', (game_id,)))
    return result, cookie


class WalletHTTP(BaseHTTPRequestHandler):
    """HTTP adapter only. Game decisions and storage use the functions above."""

    def log_message(self, *_):
        pass

    def respond(self, status, body, content_type='application/json', cookie=None):
        self.send_response(status)
        self.send_header('Content-Type', content_type if content_type == 'image/jpeg' else content_type + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'private, max-age=86400' if content_type == 'image/jpeg' else 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; "
                                                  "base-uri 'none'; form-action 'self'")
        if cookie:
            secure = '; Secure' if self.server.origin.startswith('https://') else ''
            self.send_header('Set-Cookie', f'wallet={cookie}; Path=/; HttpOnly; SameSite=Strict{secure}')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.serve(False)

    def do_POST(self):
        self.serve(True)

    def serve(self, post):
        self.connection.settimeout(8)
        banker = self.server.banker
        origin = self.server.origin
        try:
            require(self.headers.get('Host') == urlsplit(origin).netloc, 'Use the address shown by the banker.')
            if not banker and origin.startswith('http://'):
                require(ipaddress.ip_address(self.client_address[0]) in TAILNET, 'Connect through Tailscale.')
            if not post and self.path in FILES:
                file, content_type = FILES[self.path]
                self.respond(200, (ROOT / file).read_bytes(), content_type)
                return
            if self.path != '/api':
                self.respond(404, b'{}')
                return
            data = {}
            if post:
                require(self.headers.get('Origin') == origin and self.headers.get_content_type() == 'application/json',
                        'Open the wallet directly in your browser.')
                size = int(self.headers.get('Content-Length', 0))
                require(0 < size < 8192, 'Invalid request size.')
                data = json.loads(self.rfile.read(size))
                require(isinstance(data, dict) and isinstance(data.get('op'), str), 'Invalid request.')
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            session = cookies['wallet'].value if 'wallet' in cookies else ''
            with closing(sqlite3.connect(self.server.database, timeout=5)) as db, db:
                result, cookie = transact(db, banker, session, data, self.server.player_address)
            self.respond(200, json.dumps(result).encode(), cookie=cookie)
        except (ValueError, TypeError, KeyError, OverflowError) as error:
            self.respond(400, json.dumps({'error': str(error)}).encode())
        except sqlite3.Error:
            self.respond(503, b'{"error":"Bank storage unavailable. Check the laptop and try again."}')
        except ConnectionError:
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    connection = parser.add_mutually_exclusive_group()
    connection.add_argument('--address', help='Use the laptop Tailscale IPv4 address directly')
    connection.add_argument('--serve-url', help='Use an existing Tailscale Serve HTTPS player URL')
    parser.add_argument('--port', type=int, default=8765, help='Banker port. Players use the next port.')
    parser.add_argument('--db', type=Path, default=Path(os.getenv('LOCALAPPDATA', Path.home())) / 'TableBank' / 'bank.sqlite')
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.db)) as db:
        db.executescript('''
            CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS seats (game TEXT, seat TEXT, code TEXT, session TEXT,
                                              PRIMARY KEY (game, seat), UNIQUE (game, code));
            CREATE TABLE IF NOT EXISTS requests (game TEXT, actor TEXT, id TEXT, PRIMARY KEY (game, actor, id));
        ''')
    player_port = args.port + 1
    directory = Path(os.getenv('LOCALAPPDATA', Path.home())) / 'TableBank' / 'Network'
    proxy = args.serve_url
    if not proxy and not args.address:
        if os.name == 'nt' and (directory / 'tailscaled.state').is_file():
            proxy = dedicated_url(player_port, directory)
        else:
            proxy = serve_url(player_port)
    if proxy:
        url = urlsplit(proxy)
        require(url.scheme == 'https' and url.hostname and url.hostname.endswith('.ts.net')
                and not url.username and not url.password and not url.query and not url.fragment
                and url.path in ('', '/'), 'Use the HTTPS root URL reported by Tailscale Serve.')
        bind = '127.0.0.1'
        player_address = 'https://' + url.netloc
    else:
        addresses = socket.gethostbyname_ex(socket.gethostname())[2]
        bind = args.address or next((ip for ip in addresses if ipaddress.ip_address(ip) in TAILNET), None)
        if bind:
            require(ipaddress.ip_address(bind) in TAILNET, 'Use the Tailscale IPv4 address.')
        player_address = f'http://{bind}:{player_port}' if bind else None
    local = f'http://127.0.0.1:{args.port}'
    with ThreadingHTTPServer(('127.0.0.1', args.port), WalletHTTP) as bank:
        bank.database = args.db
        bank.banker = True
        bank.origin = local
        if bind:
            phones = ThreadingHTTPServer((bind, player_port), WalletHTTP)
            phones.banker = False
            phones.origin = player_address
            phones.database = args.db
            phones.player_address = player_address
            threading.Thread(target=phones.serve_forever, daemon=True).start()
        bank.player_address = player_address
        print(f'Banker   {local}\nPlayers  {player_address or "Connect Tailscale and restart the bank."}', flush=True)
        if not args.no_browser:
            webbrowser.open(local)
        try:
            bank.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if bind:
                phones.shutdown()
                phones.server_close()


if __name__ == '__main__':
    main()
