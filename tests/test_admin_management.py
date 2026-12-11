import uuid
from sqlalchemy import select,func
from test_api import app,enrolled,task
import models as m


def test_admin_student_context_crud_isolation_and_calendar_routing(app):
    admin,ha,email,ea=enrolled(app)
    student,hs,student_email,es=enrolled(app)
    other,ho,_,eo=enrolled(app)
    subject='admin-'+uuid.uuid4().hex
    with app.engine.begin() as db:
        actor=dict(db.execute(select(m.account).where(m.account.c.Email==email)).mappings().one())
        target=dict(db.execute(select(m.account).where(m.account.c.Email==student_email)).mappings().one())
        db.execute(m.account.update().where(m.account.c.AccountID==actor['AccountID']).values(GoogleSub=subject))
        unclaimed=db.execute(m.student.insert().values(StudentName='未綁定歷史學生',StudentID=uuid.uuid4().hex,ReadingGoals=10)).inserted_primary_key[0]
    original=app.config.get('ADMIN_GOOGLE_SUBS','');app.config['ADMIN_GOOGLE_SUBS']=subject
    headers={**ha,'X-StudyTrack-Student':str(target['RecStd_FK'])}
    try:
        assert admin.get('/api/admin/students').status_code==200
        assert student.get('/api/admin/students').status_code==403
        assert student.get('/api/tasks',headers={'X-StudyTrack-Student':str(actor['RecStd_FK'])}).status_code==403
        assert admin.get('/api/tasks',headers={'X-StudyTrack-Student':'bad'}).status_code==400
        assert admin.get('/api/me',headers={'X-StudyTrack-Student':'2147483647'}).status_code==404
        selected=admin.get('/api/me',headers=headers).json
        assert selected['RecStd']==target['RecStd_FK'] and selected['ManagedStudent'] is True
        assert selected['ActorRecStd']==actor['RecStd_FK']
        assert admin.get('/api/me').json['RecStd']==actor['RecStd_FK']
        assert admin.patch('/api/me',json={'ReadingGoals':12},headers=headers).json['ReadingGoals']==12
        assert student.get('/api/me').json['ReadingGoals']==12
        assert admin.patch('/api/me',json={'Alias':'cannot change account'},headers=headers).status_code==403
        assert admin.post('/api/tasks',json={'EnrollID_FK':es,'TaskTitle':'missing csrf','ExpirationDate':'2026-12-31T18:00'},headers={'X-StudyTrack-Student':str(target['RecStd_FK'])}).status_code==403
        t=task(admin,headers,es,TaskTitle='管理員建立').json
        assert t['TaskTitle']=='管理員建立'
        assert admin.patch('/api/tasks/'+str(t['TaskID']),json={'TaskTitle':'管理員修改'},headers=headers).status_code==200
        assert admin.get('/api/tasks/'+str(t['TaskID'])).status_code==404
        assert other.get('/api/tasks/'+str(t['TaskID'])).status_code==404
        assert student.get('/api/tasks/'+str(t['TaskID'])).json['TaskTitle']=='管理員修改'
        assert admin.get('/api/reports/due',headers=headers).json['rows']
        l=admin.post('/api/logs',json={'EnrollID_FK':es,'TaskID_FK':t['TaskID'],'Minutes':10},headers=headers).json
        assert admin.patch('/api/logs/'+str(l['LogID']),json={'Minutes':20},headers=headers).json['Minutes']==20
        assert admin.patch('/api/tasks/'+str(t['TaskID']),json={'EnrollID_FK':eo},headers=headers).status_code in (400,404)
        assert admin.get('/api/calendar/status',headers=headers).json['managed_student'] is True
        assert admin.delete('/api/calendar/connection',headers=headers).status_code==403
        assert admin.post('/api/calendar/retry',json={},headers=headers).status_code==403
        assert admin.delete('/api/tasks/'+str(t['TaskID']),headers=headers).status_code==200
        assert admin.get('/api/logs/'+str(l['LogID']),headers=headers).json['TaskID_FK'] is None
        assert admin.delete('/api/logs/'+str(l['LogID']),headers=headers).status_code==200
        with app.engine.connect() as db:
            jobs=[dict(r) for r in db.execute(select(m.sync).where(m.sync.c.EntityID.in_([t['TaskID'],l['LogID']]))).mappings()]
            assert any(j['AccountID_FK']==target['AccountID'] and j['EntityType']=='task' and j['EntityID']==t['TaskID'] for j in jobs)
            assert not any(j['AccountID_FK']==actor['AccountID'] for j in jobs)
        # Legacy students without accounts can be managed without creating an
        # account, changing the actor mapping, or using the actor's Calendar.
        legacy_headers={**ha,'X-StudyTrack-Student':str(unclaimed)}
        with app.engine.connect() as db:
            before_jobs=[dict(r) for r in db.execute(select(m.sync).order_by(m.sync.c.SyncID)).mappings()]
        code=admin.get('/api/courses').json['rows'][0]['CourseCode']
        e=admin.post('/api/enrollments',json={'CourseCode':code},headers=legacy_headers).json['rows'][0]['EnrollID']
        legacy_task=task(admin,legacy_headers,e).json
        assert admin.delete('/api/tasks/'+str(legacy_task['TaskID']),headers=legacy_headers).status_code==200
        assert admin.delete('/api/enrollments/'+str(e),headers=legacy_headers).status_code==200
        assert admin.post('/api/enrollments',json={'CourseCode':code},headers=legacy_headers).json['rows'][0]['EnrollStatus']=='修課中'
        with app.engine.connect() as db:
            assert db.scalar(select(func.count()).select_from(m.account).where(m.account.c.RecStd_FK==unclaimed))==0
            assert [dict(r) for r in db.execute(select(m.sync).order_by(m.sync.c.SyncID)).mappings()]==before_jobs
            assert db.scalar(select(m.account.c.RecStd_FK).where(m.account.c.AccountID==actor['AccountID']))==actor['RecStd_FK']
    finally:app.config['ADMIN_GOOGLE_SUBS']=original
