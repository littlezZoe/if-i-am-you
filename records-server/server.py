#!/usr/bin/env python3
"""《如果我是你》用户记录云端存储 —— 极简 JSON API（纯标准库，无依赖）

GET  /api/records        -> {"records":[...]}
POST /api/records        -> 合并记录（按 name 去重，_ts 新者胜），body 为单条或数组
所有响应带 CORS 头，允许任意网页跨域调用。
数据落盘在本文件旁的 records.json。
"""
import json, os, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOCK = threading.Lock()
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'records.json')

def load():
    try:
        with open(DATA, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except Exception:
        return []

def save(users):
    tmp = DATA + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(users, f, ensure_ascii=False)
    os.replace(tmp, DATA)

def ts_of(u):
    try:
        return float(u.get('_ts', 0))
    except Exception:
        return 0.0

def merge(users, incoming, now):
    by = {}
    for u in users:
        if isinstance(u, dict) and u.get('name'):
            by[u['name']] = u
    for u in incoming:
        if not (isinstance(u, dict) and u.get('name')):
            continue
        u = dict(u)
        if not u.get('_ts'):
            u['_ts'] = now
        old = by.get(u['name'])
        if old is None or ts_of(u) >= ts_of(old):
            by[u['name']] = u
    return sorted(by.values(), key=ts_of)

class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def _hdrs(self, code, length, ctype='application/json; charset=utf-8'):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET,POST,PUT,DELETE,OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Content-Length', str(length))
        self.end_headers()

    def do_OPTIONS(self):
        self._hdrs(204, 0)

    def _404(self):
        self._hdrs(404, 0)
        self.wfile.write(b'')

    def do_GET(self):
        if not self.path.startswith('/api/records'):
            return self._404()
        with LOCK:
            users = load()
        body = json.dumps({'records': users}, ensure_ascii=False).encode('utf-8')
        self._hdrs(200, len(body))
        self.wfile.write(body)

    def do_POST(self):
        if not self.path.startswith('/api/records'):
            return self._404()
        try:
            n = int(self.headers.get('Content-Length') or 0)
            data = json.loads(self.rfile.read(n) or b'null')
        except Exception:
            data = None
        incoming = []
        if isinstance(data, list):
            incoming = data
        elif isinstance(data, dict):
            incoming = [data]
        now = json.loads('0') if False else __import__('time').time() * 1000
        with LOCK:
            users = merge(load(), incoming, now)
            save(users)
        body = json.dumps({'ok': True, 'count': len(users)}, ensure_ascii=False).encode('utf-8')
        self._hdrs(200, len(body))
        self.wfile.write(body)

    def do_PUT(self):
        """整体覆盖记录列表（管理端删除记录后同步用）"""
        if not self.path.startswith('/api/records'):
            return self._404()
        try:
            n = int(self.headers.get('Content-Length') or 0)
            data = json.loads(self.rfile.read(n) or b'null')
        except Exception:
            data = None
        if not isinstance(data, list):
            data = []
        with LOCK:
            save([u for u in data if isinstance(u, dict) and u.get('name')])
        body = json.dumps({'ok': True}, ensure_ascii=False).encode('utf-8')
        self._hdrs(200, len(body))
        self.wfile.write(body)

    def log_message(self, *a):
        pass

if __name__ == '__main__':
    port = int(os.environ.get('PORT', '8080'))
    print(f'records server on :{port}', flush=True)
    ThreadingHTTPServer(('0.0.0.0', port), H).serve_forever()
