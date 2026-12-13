import os, json, time, secrets, hashlib, hmac, re
from pathlib import Path
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Flask, request, jsonify, g, redirect, session as oauth_session
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.exceptions import HTTPException
from sqlalchemy import select, func, or_
from sqlalchemy.exc import IntegrityError, DBAPIError
from authlib.integrations.flask_client import OAuth
from authlib.integrations.base_client.errors import OAuthError
from cryptography.fernet import Fernet
import requests
import models as m
from calendar_sync import enqueue, CalendarWorker
from admin_history import can_view_history, register_history

ROOT=Path(__file__).resolve().parent
TZ=timezone(timedelta(hours=8))
def now(): return datetime.now(TZ).replace(tzinfo=None).isoformat(timespec='seconds')
def fail(message, status=400):
    from flask import abort
    abort(status,description=message)
def digest(value): return hashlib.sha256(value.encode()).hexdigest()
def rows(c,q): return [dict(r) for r in c.execute(q).mappings()]
def one(c,q):
    r=c.execute(q).mappings().first()
    return dict(r) if r else None
def textvalue(value, name, maximum=255, required=False):
    if not isinstance(value,str) or len(value)>maximum or (required and not value.strip()):
        fail(name+' 格式不符')
    return value.strip()
def number(value,name,lo,hi,integer=False):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not lo<=value<=hi or (integer and int(value)!=value):
        fail(name+' 超出範圍')
    return int(value) if integer else value
def datevalue(value):
    try:
        d=datetime.fromisoformat(value)
        if d.tzinfo: d=d.astimezone(TZ).replace(tzinfo=None)
        if not 1900<=d.year<=2100: raise ValueError()
        return d.isoformat(timespec='seconds')
    except (TypeError,ValueError): fail('請輸入有效日期與時間')

def create_app(overrides=None):
    mode=(overrides or {}).get('APP_MODE',os.getenv('APP_MODE','backend'))
    if mode=='host_backup_gateway':
        from host_backup_gateway import create_gateway
        return create_gateway(overrides)
    app=Flask(__name__,static_folder=None)
    app.config.update(APP_MODE=os.getenv('APP_MODE','backend'),APP_ENV=os.getenv('APP_ENV','development'),
        PUBLIC_URL=os.getenv('PUBLIC_URL','http://127.0.0.1:8000').rstrip('/'),
        DATABASE_URL=os.getenv('DATABASE_URL','sqlite:///'+str(ROOT/'data'/'studytrack.sqlite3').replace('\\','/')),
        ACCESS_DATABASE_PATH=os.getenv('ACCESS_DATABASE_PATH'),
        BACKEND_URL=os.getenv('BACKEND_URL','').rstrip('/'),BACKEND_TOKEN=os.getenv('BACKEND_TOKEN',''),
        REQUIRE_BACKEND_TOKEN=os.getenv('REQUIRE_BACKEND_TOKEN')=='1',
        SECRET_KEY=os.getenv('SECRET_KEY'),TOKEN_ENCRYPTION_KEY=os.getenv('TOKEN_ENCRYPTION_KEY'),
        GOOGLE_CLIENT_ID=os.getenv('GOOGLE_CLIENT_ID',''),GOOGLE_CLIENT_SECRET=os.getenv('GOOGLE_CLIENT_SECRET',''),
        ADMIN_GOOGLE_SUBS=os.getenv('ADMIN_GOOGLE_SUBS',''),
        ADMIN_ACCOUNT_IDS=os.getenv('ADMIN_ACCOUNT_IDS',''),
        MAX_CONTENT_LENGTH=65536,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=10))
    if overrides: app.config.update(overrides)
    production=app.config['APP_ENV']=='production'
    app.config['SESSION_COOKIE_SECURE']=app.config['PUBLIC_URL'].startswith('https://')
    if not app.config['SECRET_KEY']:
        if production: raise RuntimeError('SECRET_KEY is required')
        path=ROOT/'data'/'session.key'; path.parent.mkdir(exist_ok=True)
        if not path.exists(): path.write_text(secrets.token_hex(32))
        app.config['SECRET_KEY']=path.read_text().strip()
    if app.config['APP_MODE']=='backend':
        if os.getenv('RENDER') and str(app.config['DATABASE_URL']).startswith('sqlite'):
            raise RuntimeError('Render ephemeral SQLite is forbidden; use gateway or durable DATABASE_URL')
        if not app.config['TOKEN_ENCRYPTION_KEY']:
            if production: raise RuntimeError('TOKEN_ENCRYPTION_KEY is required')
            path=ROOT/'data'/'token.key'; path.parent.mkdir(exist_ok=True)
            if not path.exists(): path.write_bytes(Fernet.generate_key())
            app.config['TOKEN_ENCRYPTION_KEY']=path.read_text().strip()
        Fernet(app.config['TOKEN_ENCRYPTION_KEY'].encode())
        app.engine=m.database(app.config)
        if (ROOT/'courses.json').exists(): m.seed_courses(app.engine,ROOT/'courses.json')

    @app.errorhandler(HTTPException)
    def http_error(e): return jsonify(error=e.description),e.code
    @app.errorhandler(IntegrityError)
    def integrity_error(e): return jsonify(error='資料重複或違反資料完整性限制'),409
    @app.errorhandler(DBAPIError)
    def database_error(e):
        if '-3703' in str(e.orig):return jsonify(error='違反資料完整性驗證規則'),409
        return jsonify(error='資料庫暫時無法使用；請稍後重試'),503
    @app.errorhandler(OAuthError)
    def oauth_error(e): return redirect('/?auth_error=oauth_failed')
    @app.after_request
    def headers(response):
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Referrer-Policy']='same-origin'
        response.headers['X-Frame-Options']='DENY'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        if production: response.headers['Strict-Transport-Security']='max-age=31536000'
        return response

    @app.get('/')
    def index(): return app.send_static_file('index.html')
    # Static assets are explicitly enumerated; no private files can be served.
    app.static_folder=str(ROOT/'static')
    @app.get('/static/<name>')
    def static_asset(name):
        if name not in ('app.js','style.css','admin-history.js'): fail('Not found',404)
        return app.send_static_file(name)
    @app.get('/api/health')
    def health():
        return jsonify(status='ok',mode=app.config['APP_MODE'],version='2.0',
            storage_configured=bool(app.config['BACKEND_URL'] and app.config['BACKEND_TOKEN']) if app.config['APP_MODE']=='gateway' else True)

    if app.config['APP_MODE']=='gateway':
        @app.route('/api/<path:path>',methods=['GET','POST','PATCH','DELETE'])
        @app.route('/auth/<path:path>',methods=['GET','POST'])
        def proxy(path):
            base=app.config['BACKEND_URL']
            if not base or not app.config['BACKEND_TOKEN']:
                return jsonify(error='持久資料庫連線尚未設定；請管理員完成本機 API 與 Cloudflare Tunnel。',setup_required=True),503
            if not base.startswith('https://'): fail('Backend requires HTTPS',503)
            headers={k:v for k,v in request.headers if k.lower() in ('cookie','content-type','x-csrf-token','origin','x-studytrack-student')}
            headers['X-Backend-Token']=app.config['BACKEND_TOKEN']
            # Use Render's trusted client IP field only; never forward arbitrary X-Forwarded-For.
            headers['X-StudyTrack-IP']=request.remote_addr or 'unknown'
            try:
                r=requests.request(request.method,base+request.full_path.rstrip('?'),
                    headers=headers,data=request.get_data(),timeout=25,allow_redirects=False)
            except requests.RequestException: return jsonify(error='本機資料庫 API 暫時離線，請稍後重試。'),503
            response=app.response_class(r.content,status=r.status_code)
            for k in ('Content-Type','Location'):
                if k in r.headers: response.headers[k]=r.headers[k]
            for cookie in r.raw.headers.getlist('Set-Cookie'): response.headers.add('Set-Cookie',cookie)
            return response
        return app

    def open_session(aid=None):
        token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(32)
        with app.engine.begin() as c:
            c.execute(m.session.delete().where(m.session.c.ExpiresAt<time.time()))
            if getattr(g,'sid',None): c.execute(m.session.delete().where(m.session.c.SessionHash==g.sid))
            c.execute(m.session.insert().values(SessionHash=digest(token),AccountID_FK=aid,
                CsrfToken=csrf,ExpiresAt=time.time()+(604800 if aid else 3600),CreatedAt=time.time()))
        g.new_sid=token
        return csrf
    @app.before_request
    def authenticate():
        if request.path=='/api/health' or request.path=='/' or request.path.startswith('/static/'): return
        if app.config['REQUIRE_BACKEND_TOKEN']:
            expected=app.config['BACKEND_TOKEN']
            if not expected or not hmac.compare_digest(request.headers.get('X-Backend-Token',''),expected): fail('Forbidden',403)
        token=request.cookies.get('studytrack_sid','')
        g.sid=digest(token) if token else None; g.user=None; g.session=None
        with app.engine.connect() as c:
            if g.sid: g.session=one(c,select(m.session).where(m.session.c.SessionHash==g.sid,m.session.c.ExpiresAt>time.time()))
            if g.session and g.session['AccountID_FK']:
                g.user=one(c,select(m.account).where(m.account.c.AccountID==g.session['AccountID_FK']))
        if request.path in ('/api/config','/api/session','/api/auth/login','/api/auth/register') or request.path.startswith('/auth/'):
            pass
        elif not g.user: fail('請先登入',401)
        if request.method in ('POST','PATCH','DELETE'):
            if not g.session or not hmac.compare_digest(request.headers.get('X-CSRF-Token',''),g.session['CsrfToken']): fail('CSRF 驗證失敗，請重新載入',403)
            origin=request.headers.get('Origin')
            if origin and origin!=app.config['PUBLIC_URL']: fail('Origin 驗證失敗',403)
        g.student_id=g.user['RecStd_FK'] if g.user else None
        selected=request.headers.get('X-StudyTrack-Student')
        if selected is not None:
            if not can_view_history(app,g.user):fail('僅管理員可切換學生',403)
            if not re.fullmatch(r'[1-9][0-9]{0,9}',selected) or int(selected)>2147483647:fail('學生編號格式錯誤')
            with app.engine.connect() as c:
                if not one(c,select(m.student.c.RecStd).where(m.student.c.RecStd==int(selected))):fail('找不到學生',404)
            g.student_id=int(selected)
            if request.path.startswith('/auth/') or request.path.startswith('/api/auth/'):
                fail('登入與授權只能由本人操作',403)

    @app.after_request
    def session_cookie(response):
        if getattr(g,'new_sid',None):
            response.set_cookie('studytrack_sid',g.new_sid,max_age=604800,httponly=True,
                secure=app.config['SESSION_COOKIE_SECURE'],samesite='Lax',path='/')
        return response
    def logged(fn):
        @wraps(fn)
        def wrapped(*a,**kw):
            if not g.user: fail('請先登入',401)
            return fn(*a,**kw)
        return wrapped
    def data():
        d=request.get_json(silent=True)
        if not isinstance(d,dict): fail('需要 JSON 物件')
        return d
    def throttle(email):
        ip=request.headers.get('X-StudyTrack-IP','') if app.config['REQUIRE_BACKEND_TOKEN'] else request.remote_addr
        key=digest(str(ip)+':'+email)
        with app.engine.begin() as c:
            c.execute(m.rate.delete().where(m.rate.c.ResetAt<time.time()))
            r=one(c,select(m.rate).where(m.rate.c.Key==key))
            if r and r['Count']>=10: fail('嘗試次數過多，請 15 分鐘後再試',429)
            if r: c.execute(m.rate.update().where(m.rate.c.Key==key).values(Count=m.rate.c.Count+1))
            else: c.execute(m.rate.insert().values(Key=key,Count=1,ResetAt=time.time()+900))
    def new_account(c,email,name,password=None,sub=None):
        sid=c.execute(m.student.insert().values(StudentName=name,StudentID=None,StudentDepartment='',ReadingGoals=10)).inserted_primary_key[0]
        return c.execute(m.account.insert().values(RecStd_FK=sid,Email=email,PasswordHash=password,
            GoogleSub=sub,Alias='學習者 '+secrets.token_hex(2),LeaderboardOptIn=0,CreatedAt=now())).inserted_primary_key[0]
    @app.get('/api/config')
    def config(): return jsonify(google_login=bool(app.config['GOOGLE_CLIENT_ID'] and app.config['GOOGLE_CLIENT_SECRET']),version='2.0')
    @app.get('/api/session')
    def current_session():
        csrf=g.session['CsrfToken'] if g.session else open_session()
        return jsonify(csrf=csrf,authenticated=bool(g.user))
    @app.post('/api/auth/register')
    def register():
        d=data(); email=textvalue(d.get('email'),'Email',254,True).lower(); throttle(email)
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): fail('Email 格式錯誤')
        password=textvalue(d.get('password'),'密碼',128,True)
        if len(password)<12: fail('密碼至少 12 個字元')
        name=textvalue(d.get('name'),'姓名',100,True)
        with app.engine.begin() as c: aid=new_account(c,email,name,generate_password_hash(password))
        return jsonify(csrf=open_session(aid)),201
    @app.post('/api/auth/login')
    def login():
        d=data(); email=textvalue(d.get('email'),'Email',254,True).lower(); throttle(email)
        password=textvalue(d.get('password'),'密碼',128,True)
        with app.engine.connect() as c: user=one(c,select(m.account).where(m.account.c.Email==email))
        stored=user['PasswordHash'] if user and user['PasswordHash'] else app.dummy_hash
        valid=check_password_hash(stored,password)
        if not valid or not user or not user['PasswordHash']: fail('帳號或密碼錯誤',401)
        return jsonify(csrf=open_session(user['AccountID']))
    app.dummy_hash=generate_password_hash(secrets.token_urlsafe(24))
    @app.post('/api/auth/logout')
    def logout():
        with app.engine.begin() as c: c.execute(m.session.delete().where(m.session.c.SessionHash==g.sid))
        return jsonify(csrf=open_session())
    @app.route('/api/me',methods=['GET','PATCH'])
    @logged
    def me():
        with app.engine.begin() as c:
            if request.method=='PATCH':
                d=data(); sv={}; av={}
                if g.student_id!=g.user['RecStd_FK'] and set(d)&{'Alias','LeaderboardOptIn'}:fail('管理學生時只能修改學生設定',403)
                for key,limit in [('StudentName',100),('StudentDepartment',100)]:
                    if key in d: sv[key]=textvalue(d[key],key,limit,key=='StudentName')
                if 'ReadingGoals' in d: sv['ReadingGoals']=number(d['ReadingGoals'],'每週目標',0.1,168)
                if 'Alias' in d: av['Alias']=textvalue(d['Alias'],'排行榜暱稱',40,True)
                if 'LeaderboardOptIn' in d: av['LeaderboardOptIn']=number(d['LeaderboardOptIn'],'排行榜設定',0,1,True)
                if sv:c.execute(m.student.update().where(m.student.c.RecStd==g.student_id).values(**sv))
                if av:c.execute(m.account.update().where(m.account.c.AccountID==g.user['AccountID']).values(**av))
            s=one(c,select(m.student).where(m.student.c.RecStd==g.student_id))
            a=one(c,select(m.account).where(m.account.c.AccountID==g.user['AccountID']))
        return jsonify(**s,Email=a['Email'],Alias=a['Alias'],LeaderboardOptIn=a['LeaderboardOptIn'],CanViewHistory=can_view_history(app,a),CanManageStudents=can_view_history(app,a),ActorRecStd=a['RecStd_FK'],ManagedStudent=g.student_id!=a['RecStd_FK'])
    @app.get('/api/courses')
    def courses():
        keyword=request.args.get('q','')[:100]; page=max(1,min(1000,request.args.get('page',1,type=int) or 1))
        q=select(m.course)
        if keyword:q=q.where(or_(m.course.c.CourseName.contains(keyword,autoescape=True),m.course.c.CourseNumber.contains(keyword,autoescape=True),m.course.c.Teacher.contains(keyword,autoescape=True)))
        with app.engine.connect() as c:
            q=q.order_by(m.course.c.CourseCode)
            if app.engine.dialect.name=='access':result=rows(c,q)[(page-1)*30:page*30]
            else:result=rows(c,q.offset((page-1)*30).limit(30))
        return jsonify(rows=result,page=page)
    def own_enrollment(c,eid,active=False):
        e=one(c,select(m.enroll).where(m.enroll.c.EnrollID==eid,m.enroll.c.RecStd_FK==g.student_id))
        if not e: fail('找不到資料',404)
        if active and e['EnrollStatus']!='修課中': fail('此課程已退選')
        return e
    @app.route('/api/enrollments',methods=['GET','POST'])
    def enrollments():
        with app.engine.begin() as c:
            if request.method=='POST':
                d=data(); code=number(d.get('CourseCode'),'課程編號',1,2147483647,True)
                if not one(c,select(m.course).where(m.course.c.CourseCode==code)):fail('找不到課程',404)
                old=one(c,select(m.enroll).where(m.enroll.c.RecStd_FK==g.student_id,m.enroll.c.CourseCode_FK==code))
                if old:c.execute(m.enroll.update().where(m.enroll.c.EnrollID==old['EnrollID']).values(EnrollStatus='修課中'))
                else:c.execute(m.enroll.insert().values(RecStd_FK=g.student_id,CourseCode_FK=code,EnrollStatus='修課中'))
            return jsonify(rows=rows(c,select(m.enroll,m.course.c.CourseName,m.course.c.Teacher).join(m.course,m.enroll.c.CourseCode_FK==m.course.c.CourseCode).where(m.enroll.c.RecStd_FK==g.student_id)))
    @app.delete('/api/enrollments/<int:eid>')
    def withdraw(eid):
        with app.engine.begin() as c:
            own_enrollment(c,eid)
            c.execute(m.enroll.update().where(m.enroll.c.EnrollID==eid).values(EnrollStatus='已退選'))
        return jsonify(ok=True)
    def owned(c,table,pk,eid):
        r=one(c,select(table).where(table.c[pk]==eid))
        if not r:fail('找不到資料',404)
        own_enrollment(c,r['EnrollID_FK'])
        return r
    def validate(kind,d,old=None):
        allowed=({'EnrollID_FK','TaskTitle','Content','TaskType','ExpirationDate','CompletionStatus','Priority','EstHours'} if kind=='task'
            else {'EnrollID_FK','TaskID_FK','StudyDate','Minutes','ReadingContent','Reflections','StudyMethod','FocusScore'})
        if set(d)-allowed:fail('包含不允許修改的欄位')
        v={**(old or {}),**d}
        v['EnrollID_FK']=number(v.get('EnrollID_FK'),'修課編號',1,2147483647,True)
        if kind=='task':
            v['TaskTitle']=textvalue(v.get('TaskTitle'),'待辦名稱',255,True)
            v['Content']=textvalue(v.get('Content') or '','內容',10000)
            v['ExpirationDate']=datevalue(v.get('ExpirationDate'))
            v.setdefault('TaskType','作業');v.setdefault('CompletionStatus','未完成');v.setdefault('Priority',2);v.setdefault('EstHours',1)
            if v['TaskType'] not in ('作業','考試','報告','閱讀','其他') or v['CompletionStatus'] not in ('未完成','進行中','已完成'):fail('待辦類型或狀態不符')
            v['Priority']=number(v['Priority'],'優先序',1,3,True)
            if v['EstHours'] is not None:v['EstHours']=number(v['EstHours'],'預估時數',0,10000)
            v['DoneDate']=(old.get('DoneDate') if old else None) or now() if v['CompletionStatus']=='已完成' else None
            allowed=allowed|{'DoneDate'}
        else:
            v['StudyDate']=datevalue(v.get('StudyDate',now()));v['Minutes']=number(v.get('Minutes'),'分鐘',1,1440,True)
            if v['StudyDate']>now():fail('讀書開始時間不能晚於現在')
            v.setdefault('StudyMethod','自習');v.setdefault('FocusScore',None);v.setdefault('TaskID_FK',None)
            if v['StudyMethod'] not in ('自習','讀書會','線上課程','刷題','上課複習'):fail('讀書方式不符')
            if v['FocusScore'] is not None:v['FocusScore']=number(v['FocusScore'],'專注度',1,5,True)
            if v['TaskID_FK'] is not None:v['TaskID_FK']=number(v['TaskID_FK'],'待辦編號',1,2147483647,True)
            for key in ('ReadingContent','Reflections'):v[key]=textvalue(v.get(key) or '',key,10000)
            v['TaskEnrollID_FK']=v['EnrollID_FK'] if v['TaskID_FK'] is not None else None
            allowed=allowed|{'TaskEnrollID_FK'}
        return {k:v[k] for k in allowed if k in v}
    def selected_account(c):
        return one(c,select(m.account.c.AccountID).where(m.account.c.RecStd_FK==g.student_id))
    def enqueue_for_student(c,kind,eid,row=None):
        target=selected_account(c)
        if target:enqueue(c,target['AccountID'],kind,eid,row)
    def crud(kind,table,pk,eid=None):
        with app.engine.begin() as c:
            old=owned(c,table,pk,eid) if eid else None
            if request.method=='GET':
                if old:return jsonify(old)
                ids=select(m.enroll.c.EnrollID).where(m.enroll.c.RecStd_FK==g.student_id)
                return jsonify(rows=rows(c,select(table).where(table.c.EnrollID_FK.in_(ids)).order_by(table.c[pk].desc())))
            if request.method=='DELETE':
                if kind=='task': c.execute(m.log.update().where(m.log.c.TaskID_FK==eid).values(TaskID_FK=None,TaskEnrollID_FK=None))
                c.execute(table.delete().where(table.c[pk]==eid));enqueue_for_student(c,kind,eid)
                return jsonify(ok=True)
            v=validate(kind,data(),old)
            own_enrollment(c,v['EnrollID_FK'],active=not old or v['EnrollID_FK']!=old['EnrollID_FK'])
            if kind=='log' and v.get('TaskID_FK'):
                t=owned(c,m.task,'TaskID',v['TaskID_FK'])
                if t['EnrollID_FK']!=v['EnrollID_FK']:fail('讀書紀錄與待辦必須屬於同一門課')
            if kind=='task' and old and old['EnrollID_FK']!=v['EnrollID_FK']:
                if one(c,select(m.log.c.LogID).where(m.log.c.TaskID_FK==eid)):fail('已有讀書紀錄的待辦不能移到其他課程')
            if old:
                changed={k:value for k,value in v.items() if value!=old.get(k)}
                # ACE can reject even unchanged FK assignments once child records exist.
                if changed:c.execute(table.update().where(table.c[pk]==eid).values(**changed))
            else:eid=c.execute(table.insert().values(**v)).inserted_primary_key[0]
            result=one(c,select(table).where(table.c[pk]==eid));enqueue_for_student(c,kind,eid,result)
        return jsonify(result),200 if old else 201
    for endpoint,kind,table,pk in [('tasks','task',m.task,'TaskID'),('logs','log',m.log,'LogID')]:
        app.add_url_rule('/api/'+endpoint,endpoint+'_list',lambda kind=kind,table=table,pk=pk:crud(kind,table,pk),methods=['GET','POST'])
        app.add_url_rule('/api/'+endpoint+'/<int:eid>',endpoint+'_item',lambda eid,kind=kind,table=table,pk=pk:crud(kind,table,pk,eid),methods=['GET','PATCH','DELETE'])
    @app.get('/api/leaderboard')
    def leaderboard():
        with app.engine.connect() as c:
            if can_view_history(app,g.user):
                students=rows(c,select(m.student.c.RecStd,m.student.c.StudentName))
                points={s['RecStd']:0 for s in students}
                for r in rows(c,select(m.task.c.DoneDate,m.task.c.ExpirationDate,m.enroll.c.RecStd_FK).join(m.enroll,m.task.c.EnrollID_FK==m.enroll.c.EnrollID).where(m.task.c.CompletionStatus=='已完成')):
                    points[r['RecStd_FK']]+=10 if r['DoneDate'] and r['DoneDate']<=r['ExpirationDate'] else 3
                for r in rows(c,select(m.log.c.Minutes,m.log.c.FocusScore,m.enroll.c.RecStd_FK).join(m.enroll,m.log.c.EnrollID_FK==m.enroll.c.EnrollID)):
                    points[r['RecStd_FK']]+=r['Minutes']//30+(2 if r['FocusScore']==5 else 0)
                scores=[{'alias':s['StudentName'],'points':points[s['RecStd']],'self':s['RecStd']==g.student_id} for s in students]
                return jsonify(rows=sorted(scores,key=lambda x:x['points'],reverse=True))
            users=rows(c,select(m.account.c.RecStd_FK,m.account.c.Alias).where(m.account.c.LeaderboardOptIn==1))
            scores=[]
            for u in users:
                ids=select(m.enroll.c.EnrollID).where(m.enroll.c.RecStd_FK==u['RecStd_FK'])
                minutes=c.scalar(select(func.sum(m.log.c.Minutes)).where(m.log.c.EnrollID_FK.in_(ids))) or 0
                done=c.scalar(select(func.count()).select_from(m.task).where(m.task.c.EnrollID_FK.in_(ids),m.task.c.CompletionStatus=='已完成'))
                scores.append({'alias':u['Alias'],'points':minutes//10+done*10,'self':u['RecStd_FK']==g.student_id})
        return jsonify(rows=sorted(scores,key=lambda x:x['points'],reverse=True)[:10])
    @app.get('/api/reports/<name>')
    def reports(name):
        # SQL laboratory uses named, server-defined queries with mandatory account ownership.
        with app.engine.connect() as c:
            ids=select(m.enroll.c.EnrollID).where(m.enroll.c.RecStd_FK==g.student_id)
            if name=='due':q=select(m.task).where(m.task.c.EnrollID_FK.in_(ids),m.task.c.CompletionStatus!='已完成').order_by(m.task.c.ExpirationDate)
            elif name=='hours':q=select(m.log.c.EnrollID_FK,func.sum(m.log.c.Minutes).label('Minutes')).where(m.log.c.EnrollID_FK.in_(ids)).group_by(m.log.c.EnrollID_FK)
            elif name=='focus':q=select(m.log.c.StudyMethod,func.count().label('Count'),func.avg(m.log.c.FocusScore).label('Focus')).where(m.log.c.EnrollID_FK.in_(ids)).group_by(m.log.c.StudyMethod)
            else:fail('找不到查詢',404)
            return jsonify(rows=rows(c,q),sql=str(q.compile(compile_kwargs={'literal_binds':True})))
    register_history(app)
    oauth=OAuth(app)
    if app.config['GOOGLE_CLIENT_ID'] and app.config['GOOGLE_CLIENT_SECRET']:
        for name,scope in [('google','openid email profile'),('calendar','openid email https://www.googleapis.com/auth/calendar.app.created https://www.googleapis.com/auth/calendar.calendarlist.readonly')]:
            oauth.register(name,client_id=app.config['GOOGLE_CLIENT_ID'],client_secret=app.config['GOOGLE_CLIENT_SECRET'],
                server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
                client_kwargs={'scope':scope,'code_challenge_method':'S256'})
    def oauth_client(name):
        if not app.config['GOOGLE_CLIENT_ID'] or not app.config['GOOGLE_CLIENT_SECRET']:fail('Google OAuth 尚未設定',503)
        return oauth.create_client(name)
    @app.get('/auth/google')
    def google_login():
        oauth_session['flow']='login'
        return oauth_client('google').authorize_redirect(app.config['PUBLIC_URL']+'/auth/google/callback')
    @app.get('/auth/google/callback')
    def google_callback():
        if oauth_session.pop('flow',None)!='login':fail('登入流程已失效',400)
        token=oauth_client('google').authorize_access_token(); info=token.get('userinfo')
        if not info or not info.get('email_verified') or not info.get('sub'):fail('Google 身分驗證失敗',401)
        with app.engine.begin() as c:
            a=one(c,select(m.account).where(m.account.c.GoogleSub==info['sub']))
            if a: aid=a['AccountID']
            else:
                if one(c,select(m.account.c.AccountID).where(m.account.c.Email==info['email'].lower())):
                    fail('此 Email 已有帳號，請使用原有密碼登入；不會自動合併帳號',409)
                aid=new_account(c,info['email'].lower(),info.get('name','Google 使用者')[:100],sub=info['sub'])
        open_session(aid);return redirect('/#home')
    @app.get('/auth/calendar')
    @logged
    def calendar_auth():
        oauth_session['calendar_aid']=g.user['AccountID'];oauth_session['flow']='calendar'
        return oauth_client('calendar').authorize_redirect(app.config['PUBLIC_URL']+'/auth/calendar/callback',
            access_type='offline',prompt='consent')
    @app.get('/auth/calendar/callback')
    @logged
    def calendar_callback():
        if oauth_session.pop('flow',None)!='calendar' or oauth_session.pop('calendar_aid',None)!=g.user['AccountID']:fail('授權流程已失效',400)
        token=oauth_client('calendar').authorize_access_token();info=token.get('userinfo')
        if not info or not info.get('sub'):fail('Calendar 身分驗證失敗',401)
        if g.user['GoogleSub'] and info['sub']!=g.user['GoogleSub']:fail('請使用登入時的 Google 帳號授權日曆',409)
        required='https://www.googleapis.com/auth/calendar.app.created'
        if required not in token.get('scope','').split() or not token.get('refresh_token'):fail('需要離線存取與 StudyTrack 日曆權限，請重新授權')
        with app.engine.begin() as c:
            aid=g.user['AccountID'];old=one(c,select(m.google).where(m.google.c.AccountID_FK==aid))
            if not old:c.execute(m.google.insert().values(AccountID_FK=aid,TokenCiphertext='',Status='connected'))
            CalendarWorker(app).save_token(c,aid,dict(token))
            ids=select(m.enroll.c.EnrollID).where(m.enroll.c.RecStd_FK==g.user['RecStd_FK'])
            for kind,t,pk in [('task',m.task,'TaskID'),('log',m.log,'LogID')]:
                for row in rows(c,select(t).where(t.c.EnrollID_FK.in_(ids))):enqueue(c,aid,kind,row[pk],row)
        return redirect('/#calendar')
    @app.get('/api/calendar/status')
    def calendar_status():
        with app.engine.connect() as c:
            target=selected_account(c);aid=target['AccountID'] if target else -1
            conn=one(c,select(m.google.c.Status,m.google.c.LastError).where(m.google.c.AccountID_FK==aid))
            jobs=rows(c,select(m.sync.c.State,m.sync.c.LastError).where(m.sync.c.AccountID_FK==aid))
        return jsonify(connection=conn,pending=sum(x['State']=='pending' for x in jobs),errors=sum(bool(x['LastError']) for x in jobs),managed_student=g.student_id!=g.user['RecStd_FK'])
    @app.post('/api/calendar/retry')
    def retry_calendar():
        if g.student_id!=g.user['RecStd_FK']:fail('日曆授權與重試須由學生本人操作',403)
        with app.engine.begin() as c:c.execute(m.sync.update().where(m.sync.c.AccountID_FK==g.user['AccountID'],m.sync.c.State=='pending').values(NextAttempt=0))
        return jsonify(ok=True)
    @app.delete('/api/calendar/connection')
    def disconnect_calendar():
        if g.student_id!=g.user['RecStd_FK']:fail('日曆授權須由學生本人管理',403)
        with app.engine.begin() as c:
            c.execute(m.google.delete().where(m.google.c.AccountID_FK==g.user['AccountID']))
        return jsonify(ok=True)
    return app

if __name__=='__main__':
    import threading
    from waitress import serve
    from calendar_sync import loop
    app=create_app()
    if app.config['APP_MODE']=='backend':
        threading.Thread(target=loop,args=(app,threading.Event()),daemon=True).start()
    serve(app,host=os.getenv('HOST','127.0.0.1'),port=int(os.getenv('PORT','8000')),threads=8)
