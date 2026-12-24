"""Shows a web page on this computer only, and saves what the page hands over: for what no 3D file format carries, such as
hairs, or anything else a page works out by itself.

    blender --background --factory-startup --python receive.py -- --serve path/to/page --into source --port 8125

The page is only read. Open http://localhost:8125/ in a browser and let the page send, for example from the console:

    await fetch('/save/points.bin', { method: 'POST', body: float32Array.buffer })

Names may hold letters, digits, - and _, and end in .bin, .json, .png or .glb. It runs until http://localhost:8125/stop is
asked for, or for --minutes."""
import argparse
import http.server
import os
import re
import sys
import threading

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument('--serve', required=True, help='the folder with the page')
parser.add_argument('--into', required=True, help='the folder for what comes back; never the folder of the page')
parser.add_argument('--port', type=int, default=8125)
parser.add_argument('--minutes', type=float, default=30)
a = C.options(parser)
site, into = os.path.abspath(a.serve), os.path.abspath(a.into)
if not os.path.isdir(site):
    C.stop(f'there is no folder {site}')
if os.path.normcase(into + os.sep).startswith(os.path.normcase(site + os.sep)):
    C.stop('--into lies inside the folder of the page, which must stay as it is')
os.makedirs(into, exist_ok=True)


class Desk(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=site)

    def answer(self, code, text):
        self.send_response(code)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.end_headers()
        self.wfile.write(text.encode())

    def do_GET(self):
        if self.path == '/stop':
            self.answer(200, 'stopped')
            threading.Thread(target=self.server.shutdown).start()
        else:
            super().do_GET()

    def do_POST(self):
        m = re.fullmatch(r'/save/([A-Za-z0-9_-]+\.(?:bin|json|png|glb))', self.path)
        if not m or self.headers.get('Origin', f'http://localhost:{a.port}') not in (f'http://localhost:{a.port}', f'http://127.0.0.1:{a.port}'):
            return self.answer(403, 'not taken')                  # another page in the browser must not write here
        left, n = int(self.headers.get('Content-Length', 0)), 0
        with open(os.path.join(into, m[1]), 'wb') as f:
            while n < left:
                part = self.rfile.read(min(1 << 20, left - n))
                if not part:
                    break
                n += f.write(part)
        print(f'SAVED {m[1]} {n} bytes', flush=True)
        self.answer(200, f'saved {n}')

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(('127.0.0.1', a.port), Desk)
threading.Timer(a.minutes * 60, server.shutdown).start()
print(f'SERVING {site} at http://localhost:{a.port}/ and saving into {into}', flush=True)
server.serve_forever()
print('STOPPED serving', flush=True)
os._exit(0)                                                       # the timer would keep Blender open
