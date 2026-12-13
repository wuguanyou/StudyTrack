"""Optional local accounts and revocable, hashed Access sessions."""
from datetime import datetime
from pathlib import Path
import hashlib
import re
import secrets
import shutil
import time
from flask import abort, g, jsonify, request
from werkzeug.security import generate_password_hash, check_password_hash


def install(app,connect,database,lock,invalidate):
    initialized=set();attempts={};session_cache={}
    dummy=generate_password_hash(secrets.token_urlsafe(24),method='scrypt')

    def ensure_schema():
        key=str(database())
        if key in initialized:return
        with lock:
            if key in initialized:return
            c=connect()
            try:
                try:c.cursor().execute('SELECT TOP 1 AccountID FROM AccountTable')
                except Exception as exc:
                    if '42S02' not in str(exc):raise
                    folder=Path(key).parent/'備份';folder.mkdir(exist_ok=True)
                    target=folder/('登入前-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.accdb')
                    if not target.exists():shutil.copy2(key,target)
                    c.cursor().execute('CREATE TABLE AccountTable (AccountID COUNTER CONSTRAINT PK_Account PRIMARY KEY, RecStd_FK LONG NOT NULL, Email TEXT(254) NOT NULL, PasswordHash TEXT(255) NOT NULL, GoogleSub TEXT(255), CreatedAt DOUBLE NOT NULL)')
                    c.cursor().execute('CREATE UNIQUE INDEX UX_Account_Email ON AccountTable (Email)')
                    c.cursor().execute('CREATE UNIQUE INDEX UX_Account_Student ON AccountTable (RecStd_FK)')
                    c.cursor().execute('CREATE UNIQUE INDEX UX_Account_GoogleSub ON AccountTable (GoogleSub)')
                    c.cursor().execute('ALTER TABLE AccountTable ADD CONSTRAINT FK_Account_Student FOREIGN KEY (RecStd_FK) REFERENCES StudentTable (RecStd)')
                    c.cursor().execute('CREATE TABLE SessionTable (SessionHash TEXT(64) CONSTRAINT PK_Session PRIMARY KEY, AccountID_FK LONG, CsrfToken TEXT(64) NOT NULL, ExpiresAt DOUBLE NOT NULL)')
                    c.cursor().execute('ALTER TABLE SessionTable ADD CONSTRAINT FK_Session_Account FOREIGN KEY (AccountID_FK) REFERENCES AccountTable (AccountID)')
                    c.commit()
                initialized.add(key)
            except Exception:c.rollback();raise
            finally:c.close()

    def session_open(account=None):
        with lock:
            token=secrets.token_urlsafe(32);csrf=secrets.token_urlsafe(32)
            if getattr(g,'session_hash',None):session_cache.pop((str(database()),g.session_hash),None)
            c=connect()
            try:
                cur=c.cursor();cur.execute('DELETE FROM SessionTable WHERE ExpiresAt<?',time.time())
                if getattr(g,'session_hash',None):cur.execute('DELETE FROM SessionTable WHERE SessionHash=?',g.session_hash)
                cur.execute('INSERT INTO SessionTable (SessionHash,AccountID_FK,CsrfToken,ExpiresAt) VALUES (?,?,?,?)',hashlib.sha256(token.encode()).hexdigest(),account,csrf,time.time()+(604800 if account else 3600))
                c.commit()
            except Exception:c.rollback();raise
            finally:c.close()
            g.new_cookie=token;g.csrf=csrf;return csrf
    @app.before_request
    def authenticate():
        if not (request.path.startswith('/api/') or request.path.startswith('/auth/')):return
        ensure_schema()
        if hasattr(app,'ensure_google_schema'):app.ensure_google_schema()
        if hasattr(app,'ensure_database_design'):app.ensure_database_design()
        g.user=None;g.csrf=None
        token=request.cookies.get('studytrack_session','')
        g.session_hash=hashlib.sha256(token.encode()).hexdigest() if token else None
        with lock:
            if g.session_hash:
                key=(str(database()),g.session_hash);cached=session_cache.get(key)
                if cached and cached[0]>time.time():g.csrf,g.user=cached[1:]
                else:
                    c=connect()
                    try:
                        row=c.cursor().execute('SELECT AccountID_FK,CsrfToken,ExpiresAt FROM SessionTable WHERE SessionHash=? AND ExpiresAt>?',g.session_hash,time.time()).fetchone()
                        if row:
                            g.csrf=row[1]
                            if row[0]:
                                cur=c.cursor().execute('SELECT a.AccountID,a.RecStd_FK,a.Email,a.GoogleSub,s.StudentName,s.ReadingGoals FROM AccountTable a INNER JOIN StudentTable s ON a.RecStd_FK=s.RecStd WHERE a.AccountID=?',row[0])
                                r=cur.fetchone()
                                if r:g.user=dict(zip((d[0] for d in cur.description),r))
                            # Avoid reopening ACE for every original UI chart query.
                            # Logout/rotation immediately evicts the cached identity.
                            if len(session_cache)>256:session_cache.clear()
                            session_cache[key]=(min(row[2],time.time()+3),g.csrf,g.user)
                    finally:c.close()
        if request.method in ('POST','PATCH','DELETE') and (not g.csrf or not secrets.compare_digest(g.csrf,request.headers.get('X-CSRF-Token',''))):abort(403,description='登入狀態或安全驗證已失效，請重新整理頁面')

    @app.after_request
    def cookie(response):
        if getattr(g,'new_cookie',None):response.set_cookie('studytrack_session',g.new_cookie,max_age=604800,httponly=True,secure=app.config.get('SESSION_COOKIE_SECURE',False),samesite='Lax',path='/')
        return response

    @app.get('/api/session')
    def current():
        with lock:invalidate()  # A page reload also refreshes an external Access edit.
        return jsonify(csrf=g.csrf or session_open(),authenticated=bool(g.user),user=g.user,storage='PostgreSQL',database=database().name,google_login=bool(app.config.get('GOOGLE_CLIENT_ID')),calendar_enabled=bool(app.config.get('GOOGLE_CLIENT_ID')))

    def data():
        value=request.get_json(silent=True)
        if not isinstance(value,dict):abort(400,description='需要 JSON 資料')
        return value

    def credentials(d):
        email=d.get('email');password=d.get('password')
        if not isinstance(email,str) or len(email)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):abort(400,description='Email 格式錯誤')
        if not isinstance(password,str) or not 1<=len(password)<=128:abort(400,description='密碼格式錯誤')
        return email.strip().lower(),password

    def throttle(email):
        key=hashlib.sha256(email.encode()).hexdigest();now=time.time()
        for k in list(attempts):
            if attempts[k][1]<now:del attempts[k]
        n,expiry=attempts.get(key,(0,now+900))
        if n>=10:abort(429,description='嘗試次數過多，請 15 分鐘後再試')
        attempts[key]=(n+1,expiry)

    @app.post('/api/auth/register')
    def register():
        d=data();email,password=credentials(d);name=d.get('name')
        if len(password)<12:abort(400,description='密碼至少需要 12 個字元')
        if not isinstance(name,str) or not name.strip() or len(name)>100:abort(400,description='請輸入姓名（最多 100 字）')
        hashed=generate_password_hash(password,method='scrypt')
        with lock:
            throttle(email);c=connect()
            try:
                cur=c.cursor()
                if cur.execute('SELECT AccountID FROM AccountTable WHERE Email=?',email).fetchone():abort(409,description='此 Email 已註冊，請直接登入')
                cur.execute('INSERT INTO StudentTable (StudentName,StudentID,StudentDepartment,ReadingGoals) VALUES (?,?,?,?)',name.strip(),'A'+secrets.token_hex(10),'個人帳號',10)
                sid=cur.execute('SELECT @@IDENTITY').fetchone()[0]
                cur.execute('INSERT INTO AccountTable (RecStd_FK,Email,PasswordHash,CreatedAt) VALUES (?,?,?,?)',sid,email,hashed,time.time())
                aid=cur.execute('SELECT @@IDENTITY').fetchone()[0];c.commit()
            except Exception:c.rollback();raise
            finally:c.close()
            invalidate();return jsonify(csrf=session_open(aid)),201

    @app.post('/api/auth/login')
    def login():
        email,password=credentials(data())
        with lock:
            throttle(email);c=connect()
            try:row=c.cursor().execute('SELECT AccountID,PasswordHash FROM AccountTable WHERE Email=?',email).fetchone()
            finally:c.close()
            valid=check_password_hash(row[1] if row else dummy,password)
            if not valid or not row:abort(401,description='Email 或密碼錯誤')
            return jsonify(csrf=session_open(row[0]))

    @app.post('/api/auth/logout')
    def logout():
        with lock:return jsonify(csrf=session_open())

    @app.get('/api/courses')
    def courses():
        if not g.user:abort(401)
        keyword=request.args.get('q','')[:100]
        c=connect()
        try:
            cur=c.cursor().execute('SELECT TOP 30 CourseCode,CourseName,Teacher FROM CourseTable WHERE InStr(1,CourseName,?,1)>0 OR InStr(1,Teacher,?,1)>0 ORDER BY CourseCode',keyword,keyword)
            return jsonify(rows=[dict(zip((d[0] for d in cur.description),r)) for r in cur.fetchall()])
        finally:c.close()

    @app.route('/api/enrollments',methods=['GET','POST'])
    def enrollments():
        if not g.user:abort(401)
        with lock:
            c=connect()
            try:
                cur=c.cursor()
                if request.method=='POST':
                    code=data().get('CourseCode')
                    if type(code) is not int or not 1<=code<=2147483647:abort(400)
                    if not cur.execute('SELECT CourseCode FROM CourseTable WHERE CourseCode=?',code).fetchone():abort(404)
                    old=cur.execute('SELECT EnrollID FROM EnrollTable WHERE RecStd_FK=? AND CourseCode_FK=?',g.user['RecStd_FK'],code).fetchone()
                    if old:cur.execute('UPDATE EnrollTable SET EnrollStatus=? WHERE EnrollID=?','修課中',old[0])
                    else:cur.execute('INSERT INTO EnrollTable (RecStd_FK,CourseCode_FK,EnrollStatus) VALUES (?,?,?)',g.user['RecStd_FK'],code,'修課中')
                    c.commit();invalidate()
                cur.execute('SELECT e.EnrollID,e.EnrollStatus,c.CourseCode,c.CourseName FROM EnrollTable e INNER JOIN CourseTable c ON e.CourseCode_FK=c.CourseCode WHERE e.RecStd_FK=?',g.user['RecStd_FK'])
                return jsonify(rows=[dict(zip((d[0] for d in cur.description),r)) for r in cur.fetchall()])
            except Exception:c.rollback();raise
            finally:c.close()

    app.auth_open_session=session_open
    return ensure_schema
