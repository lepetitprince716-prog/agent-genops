"""Run a local, blind paired-image comparison."""
import argparse
import json
import threading
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from catalog import Catalog
from session import Session, Stale

WEB = Path(__file__).resolve().parent / 'web'


def make_server(session, port=0):
    lock = threading.Lock()
    assets = {}
    for route, name, mime in [('/', 'index.html', 'text/html; charset=utf-8'),
                              ('/eye.js', 'eye.js', 'text/javascript'),
                              ('/eye.css', 'eye.css', 'text/css')]:
        assets[route] = ((WEB / name).read_bytes(), mime)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        @property
        def authority(self):
            return f'127.0.0.1:{self.server.server_port}'

        def reply(self, status, body=b'', mime='text/plain', cache='no-store'):
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', cache)
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy',
                             "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                             "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def json(self, state):
            self.reply(200, json.dumps(state, allow_nan=False).encode(), 'application/json')

        def do_GET(self):
            if self.headers.get('Host') != self.authority:
                return self.reply(403)
            if self.path in assets:
                return self.reply(200, *assets[self.path])
            if self.path == '/trial':
                with lock:
                    state = session.public()
                return self.json(state)
            if self.path.startswith('/image/'):
                png = session.catalog.bank.get(self.path[7:])
                if png is not None:
                    return self.reply(200, png, 'image/png', 'private, max-age=3600, immutable')
            self.reply(404)

        def do_POST(self):
            if (self.headers.get('Host') != self.authority or
                    self.headers.get('Origin') != 'http://' + self.authority):
                return self.reply(403)
            if self.path != '/action':
                return self.reply(404)
            if self.headers.get_content_type() != 'application/json':
                return self.reply(415)
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 4096:
                    return self.reply(400)
                msg = json.loads(self.rfile.read(size))
                with lock:
                    state = session.change(msg['ticket'], msg['action'])
            except Stale:
                return self.reply(409)
            except (KeyError, ValueError, TypeError):
                return self.reply(400)
            except OSError:
                return self.reply(500)
            self.json(state)

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', type=Path, help='flat images or matched version directories')
    parser.add_argument('--out', type=Path, default=Path('eye-session'), help='saved session directory')
    parser.add_argument('--trials', type=int, help='override the automatic pair budget')
    parser.add_argument('--port', type=int, default=0, help='loopback port; 0 selects a free port')
    args = parser.parse_args()
    try:
        catalog = Catalog(args.images)
        with closing(Session(catalog, args.out, args.trials)) as session:
            with make_server(session, args.port) as server:
                print(f'http://127.0.0.1:{server.server_port}', flush=True)
                server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as exc:
        parser.exit(2, f'{exc}\n')


if __name__ == '__main__':
    main()
