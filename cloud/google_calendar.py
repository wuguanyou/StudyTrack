"""Local Google OIDC plus a durable Access Calendar outbox."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote
import json
import secrets
import threading
import time
import uuid
import requests
from cryptography.fernet import Fernet, InvalidToken
from authlib.integrations.flask_client import OAuth
from authlib.integrations.base_client.errors import OAuthError
from flask import abort, g, jsonify, redirect, request, session
from werkzeug.security import generate_password_hash

API='https://www.googleapis.com/calendar/v3'
SCOPE='https://www.googleapis.com/auth/calendar.app.created'
TZ=timezone(timedelta(hours=8))


from cloud_settings import settings


def dictionary(cur):return [dict(zip((d[0] for d in cur.description),r)) for r in cur.fetchall()]


def payload(kind,row):
    if kind=='task':
        start=row['ExpirationDate']
        if isinstance(start,str):start=datetime.fromisoformat(start)
        start=start.replace(tzinfo=TZ);end=start+timedelta(minutes=15)
        title=('✓ ' if row['CompletionStatus']=='已完成' else '')+row['TaskTitle']
        description=row.get('Content') or ''
    else:
        # The original form records NOW() when a reading period finishes.
        end=row['StudyDate']
        if isinstance(end,str):end=datetime.fromisoformat(end)
        end=end.replace(tzinfo=TZ);start=end-timedelta(minutes=int(row['Minutes']))
        title='讀書 · '+row['StudyMethod'];description=row.get('ReadingContent') or ''
    return {'summary':title,'description':description,'start':{'dateTime':start.isoformat(),'timeZone':'Asia/Taipei'},
        'end':{'dateTime':end.isoformat(),'timeZone':'Asia/Taipei'},'reminders':{'useDefault':False,**({'overrides':[{'method':'popup','minutes':1440}]} if kind=='task' else {})}}


def install(app,connect,database,lock,ensure_auth,invalidate):
    initialized=set();worker_lock=threading.Lock()
    def schema():
        key=str(database())
        if key in initialized:return
        with lock:
            if key in initialized:return
            ensure_auth();c=connect()
            try:
                cur=c.cursor()
                try:cur.execute('SELECT TOP 1 GoogleSub FROM AccountTable')
                except Exception as e:
                    if '42S22' not in str(e) and '07002' not in str(e):raise
                    cur.execute('ALTER TABLE AccountTable ADD COLUMN GoogleSub TEXT(255)')
                    cur.execute('CREATE UNIQUE INDEX UX_Account_GoogleSub ON AccountTable (GoogleSub)')
                try:cur.execute('SELECT TOP 1 AccountID_FK FROM GoogleConnection')
                except Exception as e:
                    if '42S02' not in str(e):raise
                    cur.execute('CREATE TABLE GoogleConnection (AccountID_FK LONG CONSTRAINT PK_Google PRIMARY KEY, TokenCiphertext MEMO, CalendarID TEXT(255), CalendarTag TEXT(64), Status TEXT(30), LastError TEXT(255))')
                    cur.execute('ALTER TABLE GoogleConnection ADD CONSTRAINT FK_Google_Account FOREIGN KEY (AccountID_FK) REFERENCES AccountTable (AccountID)')
                    cur.execute('CREATE TABLE CalendarSync (SyncID COUNTER CONSTRAINT PK_Sync PRIMARY KEY, AccountID_FK LONG NOT NULL, EntityType TEXT(10) NOT NULL, EntityID LONG NOT NULL, EventID TEXT(64) NOT NULL, Action TEXT(10), Payload MEMO, State TEXT(16), Revision LONG, Attempts LONG, NextAttempt DOUBLE, LastError TEXT(255))')
                    cur.execute('CREATE UNIQUE INDEX UX_Sync_Entity ON CalendarSync (AccountID_FK,EntityType,EntityID)')
                    cur.execute('ALTER TABLE CalendarSync ADD CONSTRAINT FK_Sync_Account FOREIGN KEY (AccountID_FK) REFERENCES AccountTable (AccountID)')
                c.commit();initialized.add(key)
            except Exception:c.rollback();raise
            finally:c.close()
    app.ensure_google_schema=schema
    cipher=lambda:Fernet(app.config['TOKEN_ENCRYPTION_KEY'].encode())

    def enqueue(c,aid,kind,eid,row=None):
        cur=c.cursor()
        if not cur.execute('SELECT AccountID_FK FROM GoogleConnection WHERE AccountID_FK=?',aid).fetchone():return
        old=cur.execute('SELECT SyncID,Revision,Action FROM CalendarSync WHERE AccountID_FK=? AND EntityType=? AND EntityID=?',aid,kind,eid).fetchone()
        body=json.dumps(payload(kind,row),ensure_ascii=False) if row else None
        action='upsert' if row else 'delete'
        if old:
            cur.execute('UPDATE CalendarSync SET Action=?,Payload=?,State=?,Revision=?,Attempts=0,NextAttempt=0,LastError=NULL WHERE SyncID=?',action,body,'pending',old[1]+1,old[0])
            if row and old[2]=='delete':cur.execute('UPDATE CalendarSync SET EventID=? WHERE SyncID=?',uuid.uuid4().hex,old[0])
        else:cur.execute('INSERT INTO CalendarSync (AccountID_FK,EntityType,EntityID,EventID,Action,Payload,State,Revision,Attempts,NextAttempt) VALUES (?,?,?,?,?,?,?,?,?,?)',aid,kind,eid,uuid.uuid4().hex,action,body,'pending',1,0,0)
    app.calendar_enqueue=enqueue

    def save_token(c,aid,token):
        encrypted=cipher().encrypt(json.dumps(token).encode()).decode()
        c.cursor().execute('UPDATE GoogleConnection SET TokenCiphertext=?,Status=?,LastError=NULL WHERE AccountID_FK=?',encrypted,'connected',aid)

    def get_token(connection):
        token=json.loads(cipher().decrypt(connection['TokenCiphertext'].encode()))
        if token.get('expires_at',0)<=time.time()+60:
            if not token.get('refresh_token'):raise PermissionError()
            r=requests.post('https://oauth2.googleapis.com/token',data={'grant_type':'refresh_token','refresh_token':token['refresh_token'],
                'client_id':app.config['GOOGLE_CLIENT_ID'],'client_secret':app.config['GOOGLE_CLIENT_SECRET']},timeout=15)
            if r.status_code in (400,401):raise PermissionError()
            r.raise_for_status();new=r.json();token.update(new);token['expires_at']=time.time()+new['expires_in']
            with lock:
                c=connect()
                try:save_token(c,connection['AccountID_FK'],token);c.commit()
                finally:c.close()
        return token['access_token']

    def google_request(method,path,token,**kw):
        r=requests.request(method,API+path,headers={'Authorization':'Bearer '+token},timeout=15,**kw)
        if r.status_code==401:raise PermissionError()
        return r

    def worker(aid=None):
        schema()
        if not worker_lock.acquire(blocking=False):return
        try:
            with lock:
                c=connect()
                try:
                    query="SELECT * FROM GoogleConnection WHERE Status='connected'";params=[]
                    if aid:query+=' AND AccountID_FK=?';params=[aid]
                    connections=dictionary(c.cursor().execute(query,*params))
                finally:c.close()
            for connection in connections:
                account=connection['AccountID_FK']
                try:
                    token=get_token(connection);cal=connection['CalendarID']
                    if not cal:
                        marker='StudyTrack '+connection['CalendarTag'];page=None;found=None
                        while True:
                            params={'maxResults':250}
                            if page:params['pageToken']=page
                            r=google_request('GET','/users/me/calendarList',token,params=params);r.raise_for_status();data=r.json()
                            found=next((x for x in data.get('items',[]) if x.get('description')==marker),None)
                            page=data.get('nextPageToken')
                            if found or not page:break
                        if found:cal=found['id']
                        else:
                            r=google_request('POST','/calendars',token,json={'summary':'StudyTrack 學習日曆','description':marker,'timeZone':'Asia/Taipei'});r.raise_for_status();cal=r.json()['id']
                        with lock:
                            c=connect()
                            try:c.cursor().execute('UPDATE GoogleConnection SET CalendarID=? WHERE AccountID_FK=?',cal,account);c.commit()
                            finally:c.close()
                    with lock:
                        c=connect()
                        try:jobs=dictionary(c.cursor().execute("SELECT TOP 50 * FROM CalendarSync WHERE AccountID_FK=? AND State='pending' AND NextAttempt<=? ORDER BY SyncID",account,time.time()))
                        finally:c.close()
                    for job in jobs:
                        try:
                            path='/calendars/'+quote(cal,safe='')+'/events';event=path+'/'+job['EventID']
                            if job['Action']=='delete':
                                r=google_request('DELETE',event,token)
                                if r.status_code not in (200,204,404,410):r.raise_for_status()
                            else:
                                body=json.loads(job['Payload']);r=google_request('PUT',event,token,json=body)
                                if r.status_code in (404,410):
                                    r=google_request('POST',path,token,json={**body,'id':job['EventID']})
                                    if r.status_code==409:r=google_request('PUT',event,token,json=body)
                                r.raise_for_status()
                            with lock:
                                c=connect()
                                try:c.cursor().execute("UPDATE CalendarSync SET State='synced',LastError=NULL WHERE SyncID=? AND Revision=?",job['SyncID'],job['Revision']);c.commit()
                                finally:c.close()
                        except requests.RequestException:
                            with lock:
                                c=connect()
                                try:c.cursor().execute('UPDATE CalendarSync SET Attempts=?,NextAttempt=?,LastError=? WHERE SyncID=? AND Revision=?',job['Attempts']+1,time.time()+min(3600,30*2**min(job['Attempts'],7)),'Google 日曆暫時無法同步，稍後自動重試',job['SyncID'],job['Revision']);c.commit()
                                finally:c.close()
                except (PermissionError,InvalidToken):
                    with lock:
                        c=connect()
                        try:c.cursor().execute('UPDATE GoogleConnection SET Status=?,LastError=? WHERE AccountID_FK=?','reauthorize','請重新授權 Google 日曆',account);c.commit()
                        finally:c.close()
                except requests.RequestException:
                    with lock:
                        c=connect()
                        try:c.cursor().execute('UPDATE GoogleConnection SET LastError=? WHERE AccountID_FK=?','Google 日曆暫時離線，稍後重試',account);c.commit()
                        finally:c.close()
        finally:worker_lock.release()
    app.calendar_worker=worker

    oauth=OAuth(app)
    if app.config.get('GOOGLE_CLIENT_ID'):
        for name,scope in [('google','openid email profile'),('calendar','openid email '+SCOPE+' https://www.googleapis.com/auth/calendar.calendarlist.readonly')]:
            oauth.register(name,client_id=app.config['GOOGLE_CLIENT_ID'],client_secret=app.config['GOOGLE_CLIENT_SECRET'],
                server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',client_kwargs={'scope':scope,'code_challenge_method':'S256'})
    def client(name):
        if not app.config.get('GOOGLE_CLIENT_ID'):abort(503,description='Google 登入尚未設定；本機帳密登入仍可使用')
        return oauth.create_client(name)
    def logged():
        if not g.user:abort(401,description='請先登入自己的帳號')
    @app.errorhandler(OAuthError)
    def oauth_error(e):return redirect('/?auth_error=google_failed#home')

    @app.get('/auth/google')
    def google_login():
        linking=request.args.get('link')=='1'
        if linking:logged()
        session['flow']='google';session['link_account']=g.user['AccountID'] if linking else None
        return client('google').authorize_redirect(app.config.get('REMOTE_PUBLIC_URL','http://127.0.0.1:8010')+'/auth/google/callback')

    @app.get('/auth/google/callback')
    def callback():
        if session.pop('flow',None)!='google':abort(400,description='登入流程失效，請重新開始')
        linking=session.pop('link_account',None);token=client('google').authorize_access_token();info=token.get('userinfo')
        if not info or not info.get('sub') or not info.get('email_verified'):abort(401,description='Google 身分驗證未通過')
        email=info['email'].lower()
        with lock:
            c=connect()
            try:
                cur=c.cursor();old=cur.execute('SELECT AccountID FROM AccountTable WHERE GoogleSub=?',info['sub']).fetchone()
                if linking:
                    if not g.user or g.user['AccountID']!=linking or g.user['Email']!=email:abort(403,description='請使用與登入帳號相同 Email 的 Google 帳號連結')
                    if old and old[0]!=linking:abort(409,description='此 Google 帳號已連結其他帳號')
                    cur.execute('UPDATE AccountTable SET GoogleSub=? WHERE AccountID=?',info['sub'],linking);aid=linking
                elif old:aid=old[0]
                else:
                    if cur.execute('SELECT AccountID FROM AccountTable WHERE Email=?',email).fetchone():return redirect('/?auth_error=email_exists#home')
                    cur.execute('INSERT INTO StudentTable (StudentName,StudentID,StudentDepartment,ReadingGoals) VALUES (?,?,?,?)',(info.get('name') or 'Google 使用者')[:100],'G'+secrets.token_hex(10),'個人帳號',10)
                    sid=cur.execute('SELECT @@IDENTITY').fetchone()[0]
                    cur.execute('INSERT INTO AccountTable (RecStd_FK,Email,PasswordHash,GoogleSub,CreatedAt) VALUES (?,?,?,?,?)',sid,email,generate_password_hash(secrets.token_urlsafe(48),method='scrypt'),info['sub'],time.time())
                    aid=cur.execute('SELECT @@IDENTITY').fetchone()[0]
                c.commit();invalidate()
            except Exception:c.rollback();raise
            finally:c.close()
            app.auth_open_session(aid)
        return redirect('/#home')

    @app.get('/auth/calendar')
    def authorize_calendar():
        logged();session['flow']='calendar';session['calendar_account']=g.user['AccountID']
        return client('calendar').authorize_redirect(app.config.get('REMOTE_PUBLIC_URL','http://127.0.0.1:8010')+'/auth/calendar/callback',access_type='offline',prompt='consent')

    @app.get('/auth/calendar/callback')
    def calendar_callback():
        logged()
        if session.pop('flow',None)!='calendar' or session.pop('calendar_account',None)!=g.user['AccountID']:abort(400,description='日曆授權流程失效')
        token=client('calendar').authorize_access_token();info=token.get('userinfo');aid=g.user['AccountID']
        if not info or not info.get('sub') or not info.get('email_verified') or info['email'].lower()!=g.user['Email']:abort(403,description='請使用目前登入的 Google 帳號授權日曆')
        if g.user['GoogleSub'] and info['sub']!=g.user['GoogleSub']:abort(403)
        if SCOPE not in token.get('scope','').split() or not token.get('refresh_token'):abort(400,description='需要 StudyTrack 日曆權限與離線存取；請重新授權')
        token.pop('userinfo',None)
        with lock:
            c=connect()
            try:
                cur=c.cursor();existing=cur.execute('SELECT AccountID_FK FROM GoogleConnection WHERE AccountID_FK=?',aid).fetchone()
                if not existing:cur.execute('INSERT INTO GoogleConnection (AccountID_FK,CalendarTag,Status) VALUES (?,?,?)',aid,uuid.uuid4().hex,'pending')
                save_token(c,aid,token)
                for kind,table,pk in [('task','TaskTable','TaskID'),('log','StudyLogTable','LogID')]:
                    rows=dictionary(cur.execute('SELECT * FROM '+table+' WHERE EnrollID_FK IN (SELECT EnrollID FROM EnrollTable WHERE RecStd_FK=?)',g.user['RecStd_FK']))
                    for row in rows:enqueue(c,aid,kind,row[pk],row)
                c.commit()
            except Exception:c.rollback();raise
            finally:c.close()
        return redirect('/?calendar=connected#calendar')

    @app.get('/api/calendar/status')
    def status():
        logged();c=connect()
        try:
            cur=c.cursor();rows=dictionary(cur.execute('SELECT Status,LastError,CalendarID FROM GoogleConnection WHERE AccountID_FK=?',g.user['AccountID']))
            jobs=cur.execute('SELECT State,LastError FROM CalendarSync WHERE AccountID_FK=?',g.user['AccountID']).fetchall()
            return jsonify(connection=rows[0] if rows else None,pending=sum(r[0]=='pending' for r in jobs),errors=sum(bool(r[1]) for r in jobs))
        finally:c.close()

    @app.post('/api/calendar/retry')
    def retry():
        logged();c=connect()
        try:c.cursor().execute("UPDATE CalendarSync SET NextAttempt=0 WHERE AccountID_FK=? AND State='pending'",g.user['AccountID']);c.commit()
        finally:c.close()
        return jsonify(ok=True)

    @app.post('/api/calendar/disconnect')
    def disconnect():
        logged()
        with lock:
            c=connect()
            try:c.cursor().execute('UPDATE GoogleConnection SET TokenCiphertext=NULL,Status=?,LastError=NULL WHERE AccountID_FK=?','disconnected',g.user['AccountID']);c.commit()
            finally:c.close()
        return jsonify(ok=True)

    def loop(stop):
        while not stop.wait(10):
            try:worker()
            except Exception:app.logger.error('Calendar synchronization paused; queued jobs retained')
    app.calendar_loop=loop
