import uuid
from sqlalchemy import select
from test_api import app, user, enrolled, task
from app import now
import models as m


def test_history_is_admin_only_readonly_and_does_not_rebind(app):
    owner,h,email,eid=enrolled(app)
    normal,hn,_,other_eid=enrolled(app)
    subject='test-google-sub-'+uuid.uuid4().hex
    with app.engine.begin() as db:
        aid=db.execute(select(m.account.c.AccountID).where(m.account.c.Email==email)).scalar_one()
        db.execute(m.account.update().where(m.account.c.AccountID==aid).values(GoogleSub=subject))
        student=db.execute(m.student.insert().values(StudentName='歷史學生測試',StudentID=str(uuid.uuid4().int%100000000).zfill(8)+'S',ReadingGoals=10)).inserted_primary_key[0]
        course=db.execute(select(m.enroll.c.CourseCode_FK).where(m.enroll.c.EnrollID==eid)).scalar_one()
        legacy_enroll=db.execute(m.enroll.insert().values(RecStd_FK=student,CourseCode_FK=course,EnrollStatus='修課中')).inserted_primary_key[0]
        legacy_task=db.execute(m.task.insert().values(EnrollID_FK=legacy_enroll,TaskTitle='原有歷史待辦',Content='',TaskType='作業',ExpirationDate='2026-12-31T18:00:00',CompletionStatus='未完成',Priority=2,EstHours=1)).inserted_primary_key[0]
        db.execute(m.log.insert().values(EnrollID_FK=legacy_enroll,TaskID_FK=legacy_task,TaskEnrollID_FK=legacy_enroll,StudyDate=now(),Minutes=30,ReadingContent='歷史讀書紀錄',Reflections='',StudyMethod='自習',FocusScore=5))
    original=app.config.get('ADMIN_GOOGLE_SUBS','')
    app.config['ADMIN_GOOGLE_SUBS']=subject
    try:
        assert app.test_client().get('/api/admin/history').status_code==401
        assert normal.get('/api/admin/history').status_code==403
        assert normal.get('/api/me').json['CanViewHistory'] is False
        before=owner.get('/api/me').json['RecStd']
        response=owner.get('/api/admin/history');assert response.status_code==200,response.json
        data=response.json
        assert owner.get('/api/me').json['CanViewHistory'] is True
        assert data['readonly'] is True
        assert any(s['RecStd']==student for s in data['students'])
        assert any(t['TaskID']==legacy_task for t in data['tasks'])
        assert any(l['ReadingContent']=='歷史讀書紀錄' for l in data['logs'])
        assert all(s['StudentID'] for s in data['students'])
        assert 'GoogleSub' not in str(data) and 'TokenCiphertext' not in str(data) and 'PasswordHash' not in str(data)
        assert owner.get('/api/me').json['RecStd']==before
        assert not any(t['TaskID']==legacy_task for t in owner.get('/api/tasks').json['rows'])
        assert owner.patch('/api/tasks/'+str(legacy_task),json={'TaskTitle':'不得修改'},headers=h).status_code==404
        assert owner.post('/api/admin/history',json={},headers=h).status_code==405
        assert normal.patch('/api/me',json={'CanViewHistory':True,'GoogleSub':subject},headers=hn).status_code==200
        assert normal.get('/api/admin/history').status_code==403
    finally:
        app.config['ADMIN_GOOGLE_SUBS']=original
