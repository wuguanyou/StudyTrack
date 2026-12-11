import json,time
from pathlib import Path
from unittest.mock import patch
import pytest,requests
from cryptography.fernet import Fernet
from sqlalchemy import select
from app import create_app,now
from calendar_sync import CalendarWorker,enqueue,event_payload
import models as m

@pytest.fixture
def setup(tmp_path):
    app=create_app({'TESTING':True,'SECRET_KEY':'calendar-test-only',
        'TOKEN_ENCRYPTION_KEY':Fernet.generate_key().decode(),
        'DATABASE_URL':'sqlite:///'+(tmp_path/'calendar.sqlite3').as_posix(),
        'GOOGLE_CLIENT_ID':'test-client','GOOGLE_CLIENT_SECRET':'test-secret'})
    worker=CalendarWorker(app)
    with app.engine.begin() as c:
        sid=c.execute(m.student.insert().values(StudentName='Test',ReadingGoals=10)).inserted_primary_key[0]
        aid=c.execute(m.account.insert().values(RecStd_FK=sid,Email='calendar@example.test',Alias='Test',CreatedAt=now(),LeaderboardOptIn=0)).inserted_primary_key[0]
        c.execute(m.google.insert().values(AccountID_FK=aid,CalendarID='private-calendar-id',TokenCiphertext='',Status='connected'))
        worker.save_token(c,aid,{'access_token':'test-access-token','refresh_token':'test-refresh-token','expires_at':time.time()+3600})
        enqueue(c,aid,'task',1,{'TaskTitle':'Deadline','Content':'Notes','ExpirationDate':'2026-12-31T23:59:00','CompletionStatus':'未完成'})
    yield app,worker,aid
    app.engine.dispose()

def response(code,data=None):
    r=requests.Response();r.status_code=code;r._content=json.dumps(data or {}).encode();return r
def job(app):
    with app.engine.connect() as c:return dict(c.execute(select(m.sync)).mappings().first())
def connection(app):
    with app.engine.connect() as c:return dict(c.execute(select(m.google)).mappings().first())

def test_create_update_delete_event_id_and_24hour_reminder(setup):
    app,w,aid=setup
    with patch.object(w,'request',side_effect=[response(404),response(200)]) as req:
        w.run(aid);assert [c.args[0] for c in req.call_args_list]==['PUT','POST']
        body=req.call_args_list[1].kwargs['json'];assert body['id']==job(app)['EventID']
        assert body['reminders']['overrides']==[{'method':'popup','minutes':1440}]
    assert job(app)['State']=='synced';eid=job(app)['EventID']
    with app.engine.begin() as c:enqueue(c,aid,'task',1,{'TaskTitle':'Updated','ExpirationDate':'2026-12-30T23:59:00','CompletionStatus':'未完成'})
    with patch.object(w,'request',return_value=response(200)) as req:
        w.run(aid);assert req.call_args.args[0]=='PUT';assert req.call_args.kwargs['json']['summary']=='Updated'
    with app.engine.begin() as c:enqueue(c,aid,'task',1)
    with patch.object(w,'request',return_value=response(404)) as req:w.run(aid);assert req.call_args.args[0]=='DELETE'
    assert job(app)['State']=='synced';assert job(app)['EventID']==eid

def test_network_failure_keeps_job_and_retries(setup):
    app,w,aid=setup
    with patch.object(w,'request',side_effect=requests.Timeout()):w.run(aid)
    j=job(app);assert j['State']=='pending';assert j['Attempts']==1;assert j['NextAttempt']>time.time()
    with app.engine.begin() as c:c.execute(m.sync.update().values(NextAttempt=0))
    with patch.object(w,'request',return_value=response(200)):w.run(aid)
    assert job(app)['State']=='synced';assert job(app)['LastError'] is None

def test_refresh_and_invalid_grant(setup):
    app,w,aid=setup
    with app.engine.begin() as c:w.save_token(c,aid,{'refresh_token':'test-refresh-token','access_token':'expired','expires_at':0})
    with patch('calendar_sync.requests.post',return_value=response(200,{'access_token':'renewed','expires_in':3600})),patch.object(w,'request',return_value=response(200)):
        w.run(aid)
    decrypted=json.loads(w.cipher().decrypt(connection(app)['TokenCiphertext'].encode()))
    assert decrypted['access_token']=='renewed';assert decrypted['refresh_token']=='test-refresh-token'
    assert 'renewed' not in connection(app)['TokenCiphertext']
    with app.engine.begin() as c:w.save_token(c,aid,{'refresh_token':'revoked','access_token':'expired','expires_at':0})
    with patch('calendar_sync.requests.post',return_value=response(400,{'error':'invalid_grant'})):w.run(aid)
    assert connection(app)['Status']=='reauthorize'

def test_stale_worker_does_not_drop_newer_revision(setup):
    app,w,aid=setup
    def concurrent_write(*args,**kw):
        with app.engine.begin() as c:enqueue(c,aid,'task',1,{'TaskTitle':'Newer edit','ExpirationDate':'2026-12-31T23:59:00','CompletionStatus':'未完成'})
        return response(200)
    with patch.object(w,'request',side_effect=concurrent_write):w.run(aid)
    assert job(app)['State']=='pending';assert job(app)['Revision']==2

def test_reading_period_is_actual_start_and_duration():
    p=event_payload('log',{'StudyDate':'2026-12-01T10:00:00','Minutes':45,'StudyMethod':'自習'})
    assert p['start']['dateTime']=='2026-12-01T10:00:00+08:00'
    assert p['end']['dateTime']=='2026-12-01T10:45:00+08:00'
