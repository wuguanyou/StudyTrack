"""Password-protected relay. Business data stays on the owner's Windows PC."""
import hashlib
import hmac
import os
import re
import threading
import time
from urllib.parse import urlsplit

import requests
from flask import Flask, Response, abort, jsonify, request


def browser_password(token):
    return hmac.new(token.encode(), b'studytrack-backup-browser-v1', hashlib.sha256).hexdigest()[:24]


def create_gateway(config=None):
    app = Flask(__name__)
    app.config.update(APP_MODE='host_backup_gateway', MAX_CONTENT_LENGTH=65536,
                      BACKEND_TOKEN=os.getenv('BACKEND_TOKEN', ''),
                      PUBLIC_URL=os.getenv('PUBLIC_URL', '').rstrip('/'))
    if config:
        app.config.update(config)
    token = app.config['BACKEND_TOKEN']
    public = app.config['PUBLIC_URL']
    if len(token) < 32 or not public.startswith('https://'):
        raise RuntimeError('Backup gateway requires BACKEND_TOKEN and HTTPS PUBLIC_URL')
    state = {'url': None, 'expires': 0}
    lock = threading.Lock()

    @app.after_request
    def security(response):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        return response

    @app.get('/__host/health')
    def health():
        return jsonify(service='StudyTrack backup gateway', ok=True)

    @app.post('/__host/register')
    def register():
        if not hmac.compare_digest(request.headers.get('X-Backend-Token', ''), token):
            abort(403)
        data = request.get_json(silent=True) or {}
        url = data.get('url', '')
        if not isinstance(url, str) or not re.fullmatch(r'https://[a-z0-9]+(?:-[a-z0-9]+)*\.trycloudflare\.com', url):
            abort(400)
        try:
            result = requests.get(url + '/_bridge/backend-health',
                                  headers={'X-Backend-Token': token}, timeout=12, allow_redirects=False)
            if result.status_code != 200 or result.json() != {'service': 'StudyTrack Access bridge', 'public_url': public}:
                abort(502)
        except (requests.RequestException, ValueError):
            return jsonify(error='家中主機尚未連線，啟動程式會自動重試。'), 503
        with lock:
            state.update(url=url, expires=time.monotonic() + 150)
        return jsonify(ok=True)

    @app.route('/', defaults={'path': ''}, methods=['GET', 'HEAD', 'POST', 'PATCH', 'DELETE', 'PUT', 'OPTIONS'])
    @app.route('/<path:path>', methods=['GET', 'HEAD', 'POST', 'PATCH', 'DELETE', 'PUT', 'OPTIONS'])
    def proxy(path):
        auth = request.authorization
        if not (auth and hmac.compare_digest((auth.username or '').encode(), b'studytrack')
                and hmac.compare_digest((auth.password or '').encode(), browser_password(token).encode())):
            return Response('請輸入備援入口帳號與密碼。', 401,
                            {'WWW-Authenticate': 'Basic realm="StudyTrack", charset="UTF-8"'},
                            content_type='text/plain; charset=utf-8')
        # Reserve control paths; never expose backend health or private files.
        if path.startswith(('__host/', '_bridge/', '.private')):
            abort(404)
        with lock:
            backend = state['url'] if state['expires'] > time.monotonic() else None
        if not backend:
            return Response('家中主機尚未連線。請在主機執行「啟動遠端備援.cmd」，稍後重新整理。',
                            503, content_type='text/plain; charset=utf-8')
        # Preserve the original escaped path, but prevent URL authority replacement.
        raw_path = request.environ.get('RAW_URI', request.full_path).split('?', 1)[0]
        if not raw_path.startswith('/') or raw_path.startswith('//'):
            abort(400)
        url = backend + raw_path
        if request.query_string:
            url += '?' + request.query_string.decode('ascii')
        names = ('Cookie', 'Content-Type', 'X-CSRF-Token', 'If-Match', 'Origin',
                 'Sec-Fetch-Site', 'Sec-Fetch-Mode', 'Sec-Fetch-Dest', 'Accept')
        headers = {name: request.headers[name] for name in names if name in request.headers}
        headers['X-Backend-Token'] = token
        try:
            upstream = requests.request(request.method, url, headers=headers, data=request.get_data(),
                                        timeout=(8, 60), allow_redirects=False)
        except requests.RequestException:
            return Response('暫時無法連到家中主機。請確認電腦、網路及備援程式仍在運作，再重新載入資料。',
                            503, content_type='text/plain; charset=utf-8')
        response = Response(upstream.content, status=upstream.status_code)
        for key, value in upstream.headers.items():
            if key.lower() not in ('content-encoding', 'content-length', 'transfer-encoding',
                                   'connection', 'set-cookie', 'server', 'date'):
                if key.lower() == 'location' and value.startswith(backend + '/'):
                    value = public + value[len(backend):]
                response.headers[key] = value
        for cookie in upstream.raw.headers.getlist('Set-Cookie'):
            response.headers.add('Set-Cookie', cookie)
        return response

    return app
