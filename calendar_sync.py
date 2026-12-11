"""Durable, retryable Google Calendar synchronization; domain writes never depend on Google."""
import json, time, uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
import requests
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select, update
import models as m

TZ = timezone(timedelta(hours=8))
API = 'https://www.googleapis.com/calendar/v3'

def event_payload(kind, row):
    if kind == 'task':
        start = datetime.fromisoformat(row['ExpirationDate']).replace(tzinfo=TZ)
        return {'summary': ('✓ ' if row['CompletionStatus']=='已完成' else '')+row['TaskTitle'],
            'description': row.get('Content') or '',
            'start': {'dateTime': start.isoformat(), 'timeZone':'Asia/Taipei'},
            'end': {'dateTime':(start+timedelta(minutes=15)).isoformat(), 'timeZone':'Asia/Taipei'},
            'reminders': {'useDefault':False, 'overrides':[{'method':'popup','minutes':1440}]}}
    start = datetime.fromisoformat(row['StudyDate']).replace(tzinfo=TZ)
    return {'summary':'讀書 · '+row['StudyMethod'], 'description':row.get('ReadingContent') or '',
        'start':{'dateTime':start.isoformat(), 'timeZone':'Asia/Taipei'},
        'end':{'dateTime':(start+timedelta(minutes=row['Minutes'])).isoformat(), 'timeZone':'Asia/Taipei'},
        'reminders':{'useDefault':False}}

def enqueue(c, aid, kind, eid, row=None):
    old = c.execute(select(m.sync).where(m.sync.c.AccountID_FK==aid,
        m.sync.c.EntityType==kind,m.sync.c.EntityID==eid)).mappings().first()
    values = dict(Action='upsert' if row else 'delete',
        Payload=json.dumps(event_payload(kind,row),ensure_ascii=False) if row else None,
        State='pending', Attempts=0, NextAttempt=0, LastError=None)
    if old:
        values['Revision'] = old['Revision']+1
        if row and old['Action']=='delete': values['EventID']=uuid.uuid4().hex
        c.execute(m.sync.update().where(m.sync.c.SyncID==old['SyncID']).values(**values))
    else:
        c.execute(m.sync.insert().values(AccountID_FK=aid,EntityType=kind,EntityID=eid,
            EventID=uuid.uuid4().hex,Revision=1,**values))

class CalendarWorker:
    def __init__(self, app): self.app=app
    def cipher(self): return Fernet(self.app.config['TOKEN_ENCRYPTION_KEY'].encode())
    def save_token(self, c, aid, token):
        c.execute(m.google.update().where(m.google.c.AccountID_FK==aid).values(
            TokenCiphertext=self.cipher().encrypt(json.dumps(token).encode()).decode(),Status='connected',LastError=None))
    def token(self, conn):
        token=json.loads(self.cipher().decrypt(conn['TokenCiphertext'].encode()))
        if token.get('expires_at',0) <= time.time()+60:
            if not token.get('refresh_token'): raise PermissionError('reauthorize')
            r=requests.post('https://oauth2.googleapis.com/token',data={
                'grant_type':'refresh_token','refresh_token':token['refresh_token'],
                'client_id':self.app.config['GOOGLE_CLIENT_ID'],
                'client_secret':self.app.config['GOOGLE_CLIENT_SECRET']},timeout=15)
            if r.status_code in (400,401): raise PermissionError('reauthorize')
            r.raise_for_status(); new=r.json(); token.update(new)
            token['expires_at']=time.time()+new['expires_in']
            with self.app.engine.begin() as c: self.save_token(c,conn['AccountID_FK'],token)
        return token['access_token']
    def request(self, method, path, token, **kwargs):
        r=requests.request(method, API+path,headers={'Authorization':'Bearer '+token},timeout=15,**kwargs)
        if r.status_code==401: raise PermissionError('reauthorize')
        return r
    def run(self, aid=None):
        with self.app.engine.connect() as c:
            q=select(m.google).where(m.google.c.Status=='connected')
            if aid: q=q.where(m.google.c.AccountID_FK==aid)
            connections=[dict(x) for x in c.execute(q).mappings()]
        for conn in connections:
            aid=conn['AccountID_FK']
            try:
                token=self.token(conn); cal=conn['CalendarID']
                if not cal:
                    # Recover a previously created calendar after a crash before persisting its ID.
                    calendars=self.request('GET','/users/me/calendarList',token,params={'maxResults':250})
                    calendars.raise_for_status()
                    marker='StudyTrack account '+str(aid)
                    found=next((x for x in calendars.json().get('items',[]) if x.get('description')==marker),None)
                    if found: cal=found['id']
                    else:
                        r=self.request('POST','/calendars',token,json={'summary':'StudyTrack 學習日曆',
                            'description':marker,'timeZone':'Asia/Taipei'})
                        r.raise_for_status(); cal=r.json()['id']
                    with self.app.engine.begin() as c:
                        c.execute(m.google.update().where(m.google.c.AccountID_FK==aid).values(CalendarID=cal))
                with self.app.engine.connect() as c:
                    jobs=[dict(x) for x in c.execute(select(m.sync).where(m.sync.c.AccountID_FK==aid,
                        m.sync.c.State=='pending',m.sync.c.NextAttempt<=time.time()).limit(50)).mappings()]
                for job in jobs:
                    try:
                        path='/calendars/'+quote(cal,safe='')+'/events'
                        event_path=path+'/'+job['EventID']
                        if job['Action']=='delete':
                            r=self.request('DELETE',event_path,token)
                            if r.status_code not in (200,204,404,410): r.raise_for_status()
                        else:
                            body=json.loads(job['Payload'])
                            r=self.request('PUT',event_path,token,json=body)
                            if r.status_code in (404,410):
                                r=self.request('POST',path,token,json={**body,'id':job['EventID']})
                                if r.status_code==409:
                                    r=self.request('PUT',event_path,token,json=body)
                            r.raise_for_status()
                        with self.app.engine.begin() as c:
                            c.execute(m.sync.update().where(m.sync.c.SyncID==job['SyncID'],
                                m.sync.c.Revision==job['Revision']).values(State='synced',LastError=None))
                    except PermissionError: raise
                    except requests.RequestException as exc:
                        status=getattr(getattr(exc,'response',None),'status_code',None)
                        with self.app.engine.begin() as c:
                            c.execute(m.sync.update().where(m.sync.c.SyncID==job['SyncID'],
                                m.sync.c.Revision==job['Revision']).values(Attempts=job['Attempts']+1,
                                NextAttempt=time.time()+min(3600,30*2**min(job['Attempts'],7)),
                                LastError='Google Calendar HTTP '+str(status or 'network')))
            except (PermissionError, InvalidToken):
                with self.app.engine.begin() as c:
                    c.execute(m.google.update().where(m.google.c.AccountID_FK==aid).values(
                        Status='reauthorize',LastError='請重新授權 Google Calendar'))
            except requests.RequestException:
                with self.app.engine.begin() as c:
                    c.execute(m.google.update().where(m.google.c.AccountID_FK==aid).values(
                        LastError='日曆暫時無法連線；稍後自動重試'))

def loop(app, stop):
    while not stop.wait(30):
        try: CalendarWorker(app).run()
        except Exception: app.logger.error('Calendar worker cycle failed; queued jobs retained')
