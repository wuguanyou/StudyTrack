"""Original B interface backed by account-scoped cloud PostgreSQL data."""
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit
import re
import secrets
import sqlite3
import threading
import time
import os
import cloud_database as pyodbc
pyodbc.pooling=False
from flask import Flask, abort, jsonify, request, send_from_directory, g
from werkzeug.exceptions import HTTPException
from sqlalchemy.exc import SQLAlchemyError

ROOT=Path(__file__).resolve().parent
DATABASE=Path('StudyTrack PostgreSQL')
TABLES=('CourseTable','StudentTable','EnrollTable','TaskTable','StudyLogTable')
TASK_INSERT="INSERT INTO TaskTable (EnrollID_FK, TaskType, TaskTitle, ExpirationDate, Priority, EstHours, CompletionStatus) VALUES (?, ?, ?, ?, ?, ?, '未完成')"
LOG_INSERT="INSERT INTO StudyLogTable (EnrollID_FK, StudyDate, Minutes, StudyMethod, FocusScore) VALUES (?, NOW(), ?, ?, ?)"
PRIORITY_UPDATE="UPDATE TaskTable SET Priority = 1 WHERE CompletionStatus = '未完成' AND ExpirationDate BETWEEN NOW() AND datetime(NOW(), '+3 days')"
TASK_DONE="UPDATE TaskTable SET CompletionStatus = '已完成', DoneDate = NOW() WHERE TaskID = ?"
app=Flask(__name__,static_folder=None)
app.config['MAX_CONTENT_LENGTH']=65536
from google_calendar import settings
settings(app,ROOT)
from cloud_settings import guard
app.before_request(lambda:guard(app))
lock=threading.RLock()
cached=None
cache_time=0
cached_scope=None


def connect():
    return pyodbc.connect()


@app.before_request
def local_only():
    # OAuth's redirect chain keeps cross-site Fetch Metadata when it reaches /.
    # The public HTML shell is safe for top-level navigation; APIs remain blocked.
    oauth_home=(request.method=='GET' and request.path=='/'
        and request.headers.get('Sec-Fetch-Mode')=='navigate'
        and request.headers.get('Sec-Fetch-Dest')=='document')
    if request.headers.get('Sec-Fetch-Site')=='cross-site' and not oauth_home and request.path not in ('/auth/google/callback','/auth/calendar/callback'):abort(403)
    if request.method in ('POST','PATCH','DELETE'):
        origin=request.headers.get('Origin')
        if origin and origin!=app.config.get('REMOTE_PUBLIC_URL',request.host_url.rstrip('/')):abort(403,description='來源驗證失敗')


@app.after_request
def headers(response):
    response.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY',
        'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'"})
    return response


@app.errorhandler(HTTPException)
def error(e):return jsonify(error=e.description),e.code


@app.errorhandler(pyodbc.Error)
@app.errorhandler(SQLAlchemyError)
def database_error(e):
    cause=getattr(e,'orig',e)
    if (getattr(cause,'sqlstate','') or '').startswith('23'):
        return jsonify(error='資料驗證或關聯限制未通過，請重新載入後重試。'),400
    app.logger.error('PostgreSQL request failed (%s)',getattr(cause,'sqlstate','unavailable'))
    return jsonify(error='雲端資料庫暫時無法使用，請稍後重試。'),503


@app.get('/')
def index():return send_from_directory(ROOT,'index.html')


@app.get('/app.js')
def javascript():return send_from_directory(ROOT,'app.js')


@app.get('/help')
def help_page():return send_from_directory(ROOT,'操作說明.html')



@app.get('/account.js')
def account_script():return send_from_directory(ROOT,'account.js')


def invalidate():
    global cached
    if cached:cached.close();cached=None


def owner_filter(column):
    if not g.user:abort(401,description='請先登入，再查看自己的資料')
    return column+'=?',[g.user['RecStd_FK']]


def check_owner(source,eid,task=False):
    sql='SELECT RecStd_FK FROM EnrollTable WHERE EnrollID=?'
    if task:sql='SELECT e.RecStd_FK FROM EnrollTable e INNER JOIN TaskTable t ON t.EnrollID_FK=e.EnrollID WHERE t.TaskID=?'
    owner=source.cursor().execute(sql,eid).fetchone()
    if not owner:abort(404,description='找不到資料')
    if g.user:
        if owner[0]!=g.user['RecStd_FK']:abort(403,description='只能修改自己的資料')
    elif source.cursor().execute('SELECT AccountID FROM AccountTable WHERE RecStd_FK=?',owner[0]).fetchone():abort(403,description='這是個人帳號的資料，請先登入')


def convert(v):
    if isinstance(v,datetime):return v.isoformat(sep=' ',timespec='seconds')
    if isinstance(v,Decimal):return float(v)
    return v


def snapshot():
    global cached,cache_time,cached_scope
    scope=g.user['RecStd_FK'] if g.user else None
    if cached and cached_scope==scope and time.monotonic()-cache_time<10:return cached
    if cached:cached.close();cached=None
    db=sqlite3.connect(':memory:',check_same_thread=False)
    db.row_factory=sqlite3.Row
    db.create_function('NOW',0,lambda:datetime.now().isoformat(sep=' ',timespec='seconds'))
    source=connect()
    try:
        for table in TABLES:
            sql='SELECT * FROM ['+table+']';params=[]
            if table in ('StudentTable','EnrollTable'):
                condition,params=owner_filter('RecStd' if table=='StudentTable' else 'RecStd_FK');sql+=' WHERE '+condition
            elif table in ('TaskTable','StudyLogTable'):
                condition,params=owner_filter('RecStd_FK');sql+=' WHERE EnrollID_FK IN (SELECT EnrollID FROM EnrollTable WHERE '+condition+')'
            cur=source.cursor().execute(sql,*params)
            columns=cur.description
            types={int:'INTEGER',float:'REAL',Decimal:'REAL',bool:'INTEGER'}
            db.execute('CREATE TABLE "'+table+'" ('+','.join('"'+c[0]+'" '+types.get(c[1],'TEXT') for c in columns)+')')
            db.executemany('INSERT INTO "'+table+'" VALUES ('+','.join('?' for c in columns)+')',[tuple(convert(v) for v in r) for r in cur.fetchall()])
        db.commit()
    except Exception:
        db.close();raise
    finally:source.close()
    names={t.lower() for t in TABLES}
    functions={'now','count','sum','avg','round','coalesce','ifnull','iif','datetime','date','julianday','strftime','min','max','abs','like','substr','lower','upper','length','nullif','total','trim','replace'}
    def authorize(action,a,b,c,d):
        if action==sqlite3.SQLITE_SELECT:return sqlite3.SQLITE_OK
        if action==sqlite3.SQLITE_READ and (a or '').lower() in names:return sqlite3.SQLITE_OK
        if action==sqlite3.SQLITE_FUNCTION and (b or '').lower() in functions:return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    db.execute('PRAGMA query_only=ON');db.set_authorizer(authorize)
    cached=db;cached_scope=scope;cache_time=time.monotonic();return db


def integer(v,lo,hi):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or int(v)!=v or not lo<=v<=hi:abort(400,description='數值超出允許範圍')
    return int(v)


def write(sql,params):
    global cached
    # Exact original form statements only. All values remain bound parameters.
    if sql==TASK_INSERT and len(params)==6:
        eid,kind,title,due,priority,hours=params
        integer(eid,1,2147483647);integer(priority,1,3)
        if kind not in ('作業','考試','報告','閱讀','其他') or not isinstance(title,str) or not title.strip() or len(title)>255:abort(400,description='待辦名稱或類型不符')
        if isinstance(hours,bool) or not isinstance(hours,(int,float)) or not 0<=hours<=10000:abort(400,description='預估時數格式錯誤')
        try:
            due=datetime.fromisoformat(due)
            if due.tzinfo or not 1900<=due.year<=2100:raise ValueError()
        except (TypeError,ValueError):abort(400,description='截止時間格式錯誤')
        params=[eid,kind,title.strip(),due,priority,hours]
    elif sql==LOG_INSERT and len(params)==4:
        eid,minutes,method,focus=params
        integer(eid,1,2147483647);integer(minutes,1,1440);integer(focus,1,5)
        if method not in ('自習','讀書會','線上課程','刷題','上課複習'):abort(400,description='讀書方式不符')
        sql="INSERT INTO StudyLogTable (EnrollID_FK, TaskID_FK, TaskEnrollID_FK, StudyDate, Minutes, StudyMethod, FocusScore) VALUES (?, NULL, NULL, NOW(), ?, ?, ?)"
    elif sql==TASK_DONE and len(params)==1:integer(params[0],1,2147483647)
    elif sql==PRIORITY_UPDATE and not params:sql=sql.replace("datetime(NOW(), '+3 days')","DateAdd('d',3,Now())")
    else:abort(403,description='此指令未開放寫入，請使用原有表單')
    source=connect()
    try:
        if sql.startswith('INSERT INTO '):
            check_owner(source,params[0])
            if not source.cursor().execute('SELECT EnrollID FROM EnrollTable WHERE EnrollID=? AND EnrollStatus=?',params[0],'修課中').fetchone():abort(400,description='請選擇修課中的課程')
        completion=(sql==TASK_DONE)
        if completion:
            check_owner(source,params[0],task=True)
            sql="UPDATE TaskTable SET CompletionStatus='已完成',DoneDate=Now(),RowVersion=RowVersion+1 WHERE TaskID=? AND CompletionStatus<>'已完成'"
        if sql.startswith('UPDATE TaskTable SET Priority'):
            sql=sql.replace('SET Priority = 1','SET Priority=1,RowVersion=RowVersion+1')
            condition,scope_params=owner_filter('RecStd_FK');sql+=' AND EnrollID_FK IN (SELECT EnrollID FROM EnrollTable WHERE '+condition+')';params=scope_params
        cur=source.cursor().execute(sql,*params);changed=cur.rowcount
        if g.user and (sql.startswith('INSERT INTO ') or completion):
            kind='log' if 'INSERT INTO StudyLogTable' in sql else 'task'
            eid=cur.execute('SELECT @@IDENTITY').fetchone()[0] if sql.startswith('INSERT INTO ') else params[0]
            table,pk=('StudyLogTable','LogID') if kind=='log' else ('TaskTable','TaskID')
            cur.execute('SELECT * FROM '+table+' WHERE '+pk+'=?',eid)
            row=dict(zip((d[0] for d in cur.description),cur.fetchone()))
            app.calendar_enqueue(source,g.user['AccountID'],kind,eid,row)
        source.commit()
        if cached:cached.close();cached=None
        return jsonify(rows=[],columns=[],changed=max(0,changed))
    except Exception:
        source.rollback();raise
    finally:source.close()


@app.post('/api/sql')
def query():
    body=request.get_json(silent=True)
    if not isinstance(body,dict):abort(400)
    sql=body.get('sql');params=body.get('params',[]);mode=body.get('mode','read')
    if not isinstance(sql,str) or len(sql)>16000 or not isinstance(params,list) or len(params)>40:abort(400)
    if any(not isinstance(p,(str,int,float,type(None))) for p in params):abort(400)
    normalized=re.sub(r'\s+',' ',sql).strip().rstrip(';').strip()
    with lock:
        if mode=='write' or (mode=='lab' and normalized==PRIORITY_UPDATE):return write(normalized,params)
        if mode=='lab' and re.fullmatch(r"--[^\n]*\nINSERT INTO StudyLogTable\s*\(EnrollID_FK, StudyDate, Minutes, StudyMethod, FocusScore\)\s*VALUES\s*\(1, NOW\(\), 60, '自習', 9\);?",sql.strip(),re.I):
            abort(400,description='CHECK constraint failed: FocusScore BETWEEN 1 AND 5')
        if not re.match(r'^\s*SELECT\b',sql,re.I):abort(403,description='SQL 實驗室允許查詢；修改請使用表單')
        db=snapshot();deadline=time.monotonic()+2
        db.set_progress_handler(lambda:int(time.monotonic()>deadline),1000)
        try:
            cur=db.execute(sql,params);result=cur.fetchmany(10001)
            if len(result)>10000:abort(400,description='結果超過一萬筆，請縮小查詢範圍')
            return jsonify(columns=[c[0] for c in cur.description],rows=[dict(r) for r in result],changed=0)
        except sqlite3.Error:abort(400,description='SQL 語法錯誤或使用了未開放的資料表／函數')
        finally:db.set_progress_handler(None,0)


from local_auth import install
ensure_auth_schema=install(app,connect,lambda:DATABASE,lock,invalidate)


@app.before_request
def require_personal_login():
    public_auth={'/api/session','/api/auth/login','/api/auth/register','/api/auth/logout'}
    if request.path.startswith('/api/') and request.path not in public_auth and not g.user:
        abort(401,description='請先登入，再查看或修改自己的資料')


from google_calendar import install as install_google
install_google(app,connect,lambda:DATABASE,lock,ensure_auth_schema,invalidate)
app.ensure_database_design=lambda:None


@app.route('/api/<kind>',methods=['GET'])
@app.route('/api/<kind>/<int:eid>',methods=['GET','PATCH','DELETE'])
def personal_data(kind,eid=None):
    if kind not in ('tasks','logs'):abort(404)
    if not g.user:abort(401,description='請先登入自己的帳號')
    table,pk,entity=('TaskTable','TaskID','task') if kind=='tasks' else ('StudyLogTable','LogID','log')
    with lock:
        c=connect()
        try:
            cur=c.cursor();sql='SELECT * FROM '+table+' WHERE EnrollID_FK IN (SELECT EnrollID FROM EnrollTable WHERE RecStd_FK=?)'
            params=[g.user['RecStd_FK']]
            if eid:sql+=' AND '+pk+'=?';params.append(eid)
            cur.execute(sql,*params);data=[dict(zip((d[0] for d in cur.description),r)) for r in cur.fetchall()]
            if eid and not data:abort(404,description='找不到自己的資料')
            if request.method=='GET':
                result=[{k:convert(v) for k,v in r.items()} for r in data]
                return jsonify(result[0] if eid else {'rows':result})
            old=data[0]
            expected=request.headers.get('If-Match','').strip('\"')
            if not expected:abort(428,description='缺少資料版本，請重新載入後再編輯')
            if not expected.isdecimal():abort(400,description='資料版本格式錯誤')
            if int(expected)!=old['RowVersion']:abort(409,description='這筆資料已被其他分頁更新，請重新載入再編輯；你的修改尚未覆蓋別人的內容')
            if request.method=='DELETE':
                if kind=='tasks':cur.execute('UPDATE StudyLogTable SET TaskID_FK=NULL,TaskEnrollID_FK=NULL,RowVersion=RowVersion+1 WHERE TaskID_FK=?',eid)
                cur.execute('DELETE FROM '+table+' WHERE '+pk+'=? AND RowVersion=?',eid,old['RowVersion'])
                if cur.rowcount!=1:abort(409,description='資料已變更，請重新載入')
                app.calendar_enqueue(c,g.user['AccountID'],entity,eid)
            else:
                body=request.get_json(silent=True)
                allowed={'TaskTitle','ExpirationDate','Priority','EstHours','CompletionStatus','Content'} if kind=='tasks' else {'Minutes','FocusScore','StudyMethod','StudyDate'}
                if not isinstance(body,dict) or not body or set(body)-allowed:abort(400,description='包含不可修改的欄位')
                values=dict(body)
                if kind=='tasks':
                    if 'TaskTitle' in values:
                        title=values['TaskTitle']
                        if not isinstance(title,str) or not title.strip() or len(title)>255:abort(400,description='待辦名稱格式錯誤')
                        values['TaskTitle']=title.strip()
                    if 'Priority' in values:integer(values['Priority'],1,3)
                    if 'EstHours' in values and (type(values['EstHours']) not in (int,float) or not 0<values['EstHours']<=9999.99):abort(400,description='預估時數格式錯誤')
                    if 'Content' in values and (not isinstance(values['Content'],str) or len(values['Content'])>3000):abort(400)
                    if 'CompletionStatus' in values:
                        if values['CompletionStatus'] not in ('未完成','進行中','已完成'):abort(400)
                        values['DoneDate']=(old['DoneDate'] or datetime.now()) if values['CompletionStatus']=='已完成' else None
                else:
                    if 'Minutes' in values:integer(values['Minutes'],1,1440)
                    if 'FocusScore' in values and values['FocusScore'] is not None:integer(values['FocusScore'],1,5)
                    if 'StudyMethod' in values and values['StudyMethod'] not in ('自習','讀書會','線上課程','刷題','上課複習'):abort(400)
                for name in ('ExpirationDate','StudyDate'):
                    if name in values:
                        try:
                            date=datetime.fromisoformat(values[name])
                            if date.tzinfo or not 2000<=date.year<2100 or (name=='StudyDate' and date>datetime.now()):raise ValueError()
                        except (TypeError,ValueError):abort(400,description='日期格式錯誤')
                        values[name]=date
                values['RowVersion']=old['RowVersion']+1
                cur.execute('UPDATE '+table+' SET '+','.join('['+k+']=?' for k in values)+' WHERE '+pk+'=? AND RowVersion=?',*values.values(),eid,old['RowVersion'])
                if cur.rowcount!=1:abort(409,description='資料已變更，請重新載入')
                cur.execute('SELECT * FROM '+table+' WHERE '+pk+'=?',eid);row=dict(zip((d[0] for d in cur.description),cur.fetchone()))
                app.calendar_enqueue(c,g.user['AccountID'],entity,eid,row)
            c.commit();invalidate();return jsonify(ok=True)
        except Exception:c.rollback();raise
        finally:c.close()


if __name__=='__main__':
    from cloud_schema import install_schema
    install_schema()
    ensure_auth_schema()
    app.ensure_google_schema()
    app.ensure_database_design()
    threading.Thread(target=app.calendar_loop,args=(threading.Event(),),daemon=True).start()
    from waitress import serve
    print('StudyTrack cloud backend ready',flush=True)
    print('Storage: PostgreSQL',flush=True)
    serve(app,host='0.0.0.0',port=int(os.getenv('PORT','8020')),threads=4)
