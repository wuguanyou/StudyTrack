"""Read-only deployment checks; do not print session cookies or OAuth state."""
import argparse
import json
from urllib.parse import urlparse, parse_qs
import requests


def verify(public, tunnel):
    public = public.rstrip('/')
    tunnel = tunnel.rstrip('/')
    result = {}
    denied = requests.get(tunnel+'/api/session', timeout=30)
    assert denied.status_code == 403, 'Tunnel must require Backend Token'
    result['direct_tunnel_private_api_denied'] = True
    client = requests.Session()
    health = client.get(public+'/api/health', timeout=60)
    health.raise_for_status()
    assert health.json().get('mode') == 'gateway', 'Expected Render gateway'
    assert health.json().get('storage_configured') is True, 'Backend URL not active'
    result['render_backend_configured'] = True
    config = client.get(public+'/api/config', timeout=45)
    config.raise_for_status()
    assert config.json().get('google_login') is True, 'Google login unavailable'
    session = client.get(public+'/api/session', timeout=45)
    session.raise_for_status()
    result['render_reaches_local_api'] = True
    response = client.get(public+'/auth/google', timeout=45, allow_redirects=False)
    assert response.status_code == 302, 'Google authorization redirect missing'
    location = urlparse(response.headers.get('Location', ''))
    query = parse_qs(location.query)
    assert location.hostname == 'accounts.google.com', 'Unexpected authorization host'
    assert query.get('redirect_uri') == [public+'/auth/google/callback'], 'Callback must stay on Render'
    assert 'https://www.googleapis.com/auth/calendar.app.created' not in ' '.join(query.get('scope', [])), 'Login must remain separate from Calendar consent'
    assert all(c.secure for c in client.cookies), 'HTTPS cookies must be Secure'
    result['google_callback_uses_render'] = True
    result['verified'] = True
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--public', required=True)
    parser.add_argument('--tunnel', required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.public, args.tunnel)))
    except Exception as error:
        print(json.dumps({'verified': False, 'error_type': type(error).__name__,
                          'reason': str(error) if isinstance(error, AssertionError) else 'Connection check failed; no credentials printed'}))
        raise SystemExit(1)
