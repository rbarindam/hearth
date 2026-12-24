#!/usr/bin/env python3
"""Hearth local server. Standard library only; data lives beside this file."""
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from datetime import datetime, date
from urllib.parse import urlparse, unquote
import json, os, threading, uuid, mimetypes, zipfile, io, argparse, webbrowser

CODE_ROOT = Path(__file__).resolve().parent
DATA_ROOT = Path(os.environ.get('HEARTH_DATA_DIR', str(CODE_ROOT / 'data'))).expanduser()
DB = DATA_ROOT / 'inventory.json'
LOCK = threading.RLock()
DEFAULT = {'version': 1, 'locations': [], 'categories': ['Household','Personal care','Vehicle','Documents','Other'], 'items': []}

def validate(data):
    if not isinstance(data, dict) or not isinstance(data.get('locations'), list) or not isinstance(data.get('items'), list): raise ValueError('Database must contain locations and items lists.')
    if not isinstance(data.get('categories', []), list): raise ValueError('Categories must be a list.')
    lids = set(); names = set(); iids = set()
    for loc in data['locations']:
        if not isinstance(loc, dict) or not loc.get('id') or not str(loc.get('name','')).strip(): raise ValueError('Each location needs an ID and name.')
        if loc['id'] in lids: raise ValueError('Duplicate location ID.')
        lids.add(loc['id'])
        folded = str(loc['name']).strip().casefold()
        if folded in names: raise ValueError('Location names must be unique.')
        names.add(folded)
    for item in data['items']:
        if not isinstance(item, dict) or not item.get('id') or not str(item.get('name','')).strip(): raise ValueError('Each item needs an ID and name.')
        if item['id'] in iids: raise ValueError('Duplicate item ID.')
        iids.add(item['id'])
        if item.get('locationId') and item['locationId'] not in lids: raise ValueError('An item refers to a missing location.')
        if item.get('quantity') not in (None, ''):
            try:
                if float(item['quantity']) < 0: raise ValueError('Quantity cannot be negative.')
            except (ValueError, TypeError): raise ValueError('Quantity must be a non-negative number.')
    return data

def check_conflicts():
    conflicts = [p.name for p in DB.parent.glob('inventory*') if p != DB and ('conflict' in p.name.lower() or p.name.endswith('.icloud'))]
    if conflicts: raise RuntimeError('iCloud conflict or incomplete files need review before Hearth can read or write: ' + ', '.join(conflicts))

def read_db():
    with LOCK:
        check_conflicts()
        if not DB.exists():
            data = dict(DEFAULT); data['locations'] = [{'id':str(uuid.uuid4()),'name':'Home'}, {'id':str(uuid.uuid4()),'name':'Native home'}, {'id':str(uuid.uuid4()),'name':'Work apartment'}]
            write_db(data); return data
        try:
            with DB.open(encoding='utf-8') as f: return validate(json.load(f))
        except Exception as e: raise RuntimeError('Could not read the inventory file. It was left untouched. '+str(e))

def flush_files():
    check_conflicts()
    files = ([DB] if DB.exists() else []) + [p for p in (DATA_ROOT/'media').rglob('*') if p.is_file()]
    for path in files:
        with path.open('rb') as f: os.fsync(f.fileno())
    for directory in {DB.parent, DATA_ROOT/'media', DATA_ROOT/'media'/'items'}:
        if directory.exists():
            fd=os.open(str(directory), os.O_RDONLY)
            try: os.fsync(fd)
            finally: os.close(fd)

def write_db(data):
    validate(data); DB.parent.mkdir(parents=True, exist_ok=True); check_conflicts()
    tmp = DB.with_name(DB.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with tmp.open('w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, DB)
    finally:
        try: tmp.unlink()
        except FileNotFoundError: pass

class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*a,**kw): super().__init__(*a,directory=str(CODE_ROOT),**kw)
    def log_message(self, fmt, *args):
        try:
            with (DATA_ROOT/'hearth.log').open('a') as f: f.write('%s %s\n'%(self.log_date_time_string(),fmt%args))
        except OSError: pass
    def send_json(self, obj, status=200):
        raw=json.dumps(obj,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def body(self):
        n=int(self.headers.get('Content-Length','0'))
        if n > 20_000_000: raise ValueError('Request is too large.')
        return self.rfile.read(n)
    def do_GET(self):
        p=urlparse(self.path).path
        if p=='/api/data':
            try:self.send_json(read_db())
            except Exception as e:self.send_json({'error':str(e)},500)
        elif p.startswith('/media/items/'):
            name=Path(unquote(p)).name; target=DATA_ROOT/'media'/'items'/name
            if not target.is_file(): return self.send_error(404)
            raw=target.read_bytes(); self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(name)[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
        elif p=='/api/export':
            try:self.send_json(read_db())
            except Exception as e:self.send_json({'error':str(e)},500)
        elif p=='/api/backup':
            try:
                out=io.BytesIO()
                with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
                    z.write(DB,'data/inventory.json')
                    for f in (DATA_ROOT/'media').rglob('*'):
                        if f.is_file():z.write(f,Path('media')/'items'/f.name)
                raw=out.getvalue(); self.send_response(200); self.send_header('Content-Type','application/zip'); self.send_header('Content-Disposition','attachment; filename="hearth-backup.zip"'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
            except Exception as e:self.send_json({'error':str(e)},500)
        else: super().do_GET()
    def do_PUT(self):
        if urlparse(self.path).path!='/api/data':return self.send_error(404)
        try:
            data=json.loads(self.body()); write_db(data); self.send_json({'ok':True})
        except Exception as e:self.send_json({'error':str(e)},400)
    def do_POST(self):
        p=urlparse(self.path).path
        if p=='/api/shutdown':
            try: flush_files()
            except Exception as e: return self.send_json({'error':'Flush failed; server remains running. '+str(e)},500)
            self.send_json({'ok':True,'message':'Hearth is shutting down.'})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        elif p.startswith('/api/media/'):
            item=unquote(p.rsplit('/',1)[-1]); typ=self.headers.get('Content-Type','').split(';')[0]
            if not typ.startswith('image/'):return self.send_json({'error':'Choose an image file.'},400)
            ext=mimetypes.guess_extension(typ) or '.img'; name=f'{item}-{uuid.uuid4().hex}{ext}'; dest=DATA_ROOT/'media'/'items'/name; dest.parent.mkdir(parents=True,exist_ok=True)
            raw=self.body()
            if not raw:return self.send_json({'error':'Empty image.'},400)
            dest.write_bytes(raw); self.send_json({'path':'/media/items/'+name})
        else:self.send_error(404)
    def do_DELETE(self):
        p=urlparse(self.path).path
        if p.startswith('/api/media/') or p.startswith('/media/items/'):
            rel=p[len('/api/media/'):] if p.startswith('/api/media/') else p[len('/media/items/'):]
            name=Path(unquote(rel)).name
            try:(DATA_ROOT/'media'/'items'/name).unlink(missing_ok=True); self.send_json({'ok':True})
            except Exception as e:self.send_json({'error':str(e)},500)
        else:self.send_error(404)

if __name__=='__main__':
    try: read_db()
    except Exception as e: print(e); raise SystemExit(1)
    parser=argparse.ArgumentParser(); parser.add_argument('--open',action='store_true'); args=parser.parse_args()
    server=LocalServer(('localhost',8765),Handler); url='http://localhost:8765/'
    print(f'Hearth running at {url} · Use the power button or Ctrl+C to stop.')
    if args.open: webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: print('\nHearth stopped.')
    finally: server.server_close()
