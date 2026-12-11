from unittest.mock import patch
from types import SimpleNamespace
from app import create_app

def gateway(**kw):
    return create_app({'TESTING':True,'APP_MODE':'gateway','APP_ENV':'production',
        'SECRET_KEY':'test-gateway-secret','BACKEND_TOKEN':'test-gateway-token',
        'PUBLIC_URL':'https://studytrack.example.test',**kw})

def test_unconfigured_gateway_fails_closed():
    c=gateway(BACKEND_URL='').test_client()
    assert c.get('/').status_code==200
    assert c.get('/api/health').json['storage_configured'] is False
    assert c.get('/api/session').status_code==503
    assert c.get('/static/reference.html').status_code==404

def test_gateway_forwards_csrf_origin_and_cookie_without_redirecting_credentials():
    c=gateway(BACKEND_URL='https://backend.example.test').test_client()
    c.set_cookie('studytrack_sid','test-session')
    response=SimpleNamespace(content=b'{"ok":true}',status_code=200,headers={'Content-Type':'application/json'},
        raw=SimpleNamespace(headers=SimpleNamespace(getlist=lambda key:['studytrack_sid=rotated; HttpOnly; Secure; SameSite=Lax'])))
    with patch('app.requests.request',return_value=response) as req:
        r=c.post('/api/tasks',json={'TaskTitle':'test'},headers={'Origin':'https://studytrack.example.test','X-CSRF-Token':'csrf','X-StudyTrack-Student':'23'})
    assert r.status_code==200;assert r.json=={'ok':True}
    headers=req.call_args.kwargs['headers']
    assert headers['Origin']=='https://studytrack.example.test'
    assert headers['X-Backend-Token']=='test-gateway-token'
    assert headers['X-Csrf-Token']=='csrf'
    assert headers['X-Studytrack-Student']=='23'
    assert req.call_args.kwargs['allow_redirects'] is False
    assert 'HttpOnly' in r.headers['Set-Cookie']
