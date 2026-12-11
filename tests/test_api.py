import json, uuid, time, sys
from pathlib import Path
import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from cryptography.fernet import Fernet
from app import create_app, now
import models as m

@pytest.fixture(scope='module',params=['sqlite','access'] if sys.platform=='win32' else ['sqlite'])
def app(request,tmp_path_factory):
    root=tmp_path_factory.mktemp('db-'+request.param)
    config={'TESTING':True,'SECRET_KEY':'test-secret-only','TOKEN_ENCRYPTION_KEY':Fernet.generate_key().decode(),
        'DATABASE_URL':'sqlite:///'+(root/'db.sqlite3').as_posix(),'APP_MODE':'backend'}
    if request.param=='access':
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
        from migrate_access import create_access
        config['ACCESS_DATABASE_PATH']=str(root/'db.accdb')
        create_access(config['ACCESS_DATABASE_PATH']).dispose()
    app=create_app(config);yield app;app.engine.dispose()

def user(app):
    c=app.test_client();token=c.get('/api/session').json['csrf'];email=uuid.uuid4().hex+'@example.test'
    r=c.post('/api/auth/register',json={'email':email,'password':'test-password-1234','name':'測試使用者'},headers={'X-CSRF-Token':token})
    assert r.status_code==201,r.json
    return c,{'X-CSRF-Token':r.json['csrf']},email

def enrolled(app):
    c,h,email=user(app)
    courses=c.get('/api/courses').json['rows'];assert courses
    r=c.post('/api/enrollments',json={'CourseCode':courses[0]['CourseCode']},headers=h);assert r.status_code==200,r.json
    return c,h,email,r.json['rows'][0]['EnrollID']

def task(c,h,eid,**kw):
    return c.post('/api/tasks',json={'EnrollID_FK':eid,'TaskTitle':'期末作業','ExpirationDate':'2026-12-31T23:59:00',**kw},headers=h)

def test_auth_csrf_and_password(app):
    c=app.test_client();assert c.get('/api/me').status_code==401
    assert c.post('/api/auth/register',json={}).status_code==403
    c,h,email=user(app);assert c.get('/api/me').json['Email']==email
    assert c.patch('/api/me',json={'ReadingGoals':8}).status_code==403
    assert c.patch('/api/me',json={'ReadingGoals':8},headers={**h,'Origin':'https://attacker.example'}).status_code==403
    assert c.patch('/api/me',json={'ReadingGoals':8},headers=h).status_code==200
    old_cookie=c.get_cookie('studytrack_sid').value
    r=c.post('/api/auth/logout',json={},headers=h);assert r.status_code==200
    assert c.get('/api/me').status_code==401
    r=c.post('/api/auth/login',json={'email':email,'password':'wrong-password'},headers={'X-CSRF-Token':r.json['csrf']});assert r.status_code==401
    csrf=c.get('/api/session').json['csrf']
    r=c.post('/api/auth/login',json={'email':email,'password':'test-password-1234'},headers={'X-CSRF-Token':csrf});assert r.status_code==200
    assert c.get_cookie('studytrack_sid').value!=old_cookie
    with app.engine.connect() as db:
        stored=db.execute(select(m.account.c.PasswordHash).where(m.account.c.Email==email)).scalar()
        assert 'test-password' not in stored

def test_task_log_crud_and_persistence(app):
    c,h,email,eid=enrolled(app);r=task(c,h,eid);assert r.status_code==201,r.json;t=r.json
    assert c.get('/api/tasks/'+str(t['TaskID'])).json['TaskTitle']=='期末作業'
    r=c.patch('/api/tasks/'+str(t['TaskID']),json={'CompletionStatus':'已完成','TaskTitle':'已修改'},headers=h)
    assert r.status_code==200,r.json;assert r.json['DoneDate']
    r=c.post('/api/logs',json={'EnrollID_FK':eid,'TaskID_FK':t['TaskID'],'StudyDate':now(),'Minutes':30,'FocusScore':5},headers=h)
    assert r.status_code==201,r.json;l=r.json
    r=c.patch('/api/tasks/'+str(t['TaskID']),json={'TaskTitle':'有讀書紀錄後仍可修改'},headers=h)
    assert r.status_code==200,r.json
    assert c.patch('/api/tasks/'+str(t['TaskID']),json={'TaskTitle':'有讀書紀錄後仍可修改'},headers=h).status_code==200
    assert c.patch('/api/logs/'+str(l['LogID']),json={'Minutes':60,'Reflections':'有收穫'},headers=h).json['Minutes']==60
    # Fresh engine and fresh device authenticate against the same persistent database.
    second=create_app(dict(app.config));other=second.test_client();csrf=other.get('/api/session').json['csrf']
    assert other.post('/api/auth/login',json={'email':email,'password':'test-password-1234'},headers={'X-CSRF-Token':csrf}).status_code==200
    assert any(x['TaskID']==t['TaskID'] for x in other.get('/api/tasks').json['rows'])
    second.engine.dispose()
    assert c.delete('/api/tasks/'+str(t['TaskID']),headers=h).status_code==200
    assert c.get('/api/logs/'+str(l['LogID'])).json['TaskID_FK'] is None
    assert c.delete('/api/logs/'+str(l['LogID']),headers=h).status_code==200
    assert c.get('/api/logs/'+str(l['LogID'])).status_code==404

def test_isolation_all_operations(app):
    a,ha,_,ea=enrolled(app);b,hb,_,eb=enrolled(app)
    ta=task(a,ha,ea).json
    la=a.post('/api/logs',json={'EnrollID_FK':ea,'Minutes':5},headers=ha).json
    assert not b.get('/api/tasks').json['rows']
    for url in ('tasks/'+str(ta['TaskID']),'logs/'+str(la['LogID'])):
        assert b.get('/api/'+url).status_code==404
        assert b.patch('/api/'+url,json={},headers=hb).status_code==404
        assert b.delete('/api/'+url,headers=hb).status_code==404
    assert task(b,hb,ea).status_code==404
    assert b.post('/api/logs',json={'EnrollID_FK':ea,'Minutes':30},headers=hb).status_code==404
    assert b.delete('/api/enrollments/'+str(ea),headers=hb).status_code==404
    assert not b.get('/api/reports/due').json['rows']
    assert b.post('/api/sql',json={'sql':'SELECT * FROM StudentTable'},headers=hb).status_code==404

def test_validation_and_course_integrity(app):
    c,h,_,eid=enrolled(app)
    for values in ({'Priority':0},{'EstHours':-1},{'TaskType':'錯字'},{'ExpirationDate':'bad'},{'TaskTitle':''},{'EnrollID_FK':999999}):
        assert task(c,h,eid,**values).status_code in (400,404)
    for values in ({'Minutes':0},{'Minutes':1.5},{'Minutes':1441},{'Minutes':30,'FocusScore':9},{'Minutes':30,'StudyDate':'2099-01-01T12:00'}):
        assert c.post('/api/logs',json={'EnrollID_FK':eid,**values},headers=h).status_code==400
    course=c.get('/api/courses?page=2').json['rows'][0]
    r=c.post('/api/enrollments',json={'CourseCode':course['CourseCode']},headers=h)
    eid2=next(x['EnrollID'] for x in r.json['rows'] if x['CourseCode_FK']==course['CourseCode'])
    t=task(c,h,eid).json
    assert c.post('/api/logs',json={'EnrollID_FK':eid2,'TaskID_FK':t['TaskID'],'Minutes':30},headers=h).status_code==400
    assert c.delete('/api/enrollments/'+str(eid),headers=h).status_code==200
    assert task(c,h,eid).status_code==400
    assert c.get('/api/tasks/'+str(t['TaskID'])).status_code==200

def test_database_constraints(app):
    c,h,_,eid=enrolled(app)
    for vals in ({'Minutes':0},{'Minutes':60,'FocusScore':9},{'Minutes':60,'EnrollID_FK':999999},{'Minutes':30,'StudyDate':'2099-01-01T10:00:00'}):
        with pytest.raises(DBAPIError):
            with app.engine.begin() as db:db.execute(m.log.insert().values(**{'EnrollID_FK':eid,'StudyDate':now(),'StudyMethod':'自習',**vals}))

def test_calendar_outbox_no_authorization(app):
    c,h,_,eid=enrolled(app);t=task(c,h,eid).json
    assert c.get('/api/calendar/status').json['connection'] is None
    assert c.get('/api/calendar/status').json['pending']==1
    c.patch('/api/tasks/'+str(t['TaskID']),json={'TaskTitle':'更新待辦'},headers=h)
    with app.engine.connect() as db:
        job=dict(db.execute(select(m.sync).where(m.sync.c.EntityID==t['TaskID'],m.sync.c.EntityType=='task')).mappings().first())
        assert job['Revision']==2;assert json.loads(job['Payload'])['reminders']['overrides'][0]['minutes']==1440
    c.delete('/api/tasks/'+str(t['TaskID']),headers=h)
    with app.engine.connect() as db:
        updated=db.execute(select(m.sync).where(m.sync.c.SyncID==job['SyncID'])).mappings().first()
        assert updated['EventID']==job['EventID'];assert updated['Action']=='delete'

def test_reports_leaderboard_and_static(app):
    c,h,_,eid=enrolled(app)
    assert c.get('/').status_code==200
    assert c.get('/static/reference.html').status_code==404
    assert c.get('/seed.json').status_code==404
    assert c.get('/api/leaderboard').json['rows']==[]
    r=c.patch('/api/me',json={'LeaderboardOptIn':1,'Alias':'我的暱稱'},headers=h);assert r.status_code==200
    assert any(x['alias']=='我的暱稱' for x in c.get('/api/leaderboard').json['rows'])
    assert all(set(x)=={'alias','points','self'} for x in c.get('/api/leaderboard').json['rows'])
    c.patch('/api/me',json={'LeaderboardOptIn':0},headers=h)
    for name in ('due','hours','focus'):assert c.get('/api/reports/'+name).status_code==200
