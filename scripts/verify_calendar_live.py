"""Verify only marked test events via the real Calendar API; never print tokens."""
import argparse, json, os, sys, time
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select
from app import create_app
from calendar_sync import CalendarWorker
import models as m

ROOT=Path(__file__).resolve().parents[1]
def verify(email,phase):
    for line in (ROOT/'.env').read_text(encoding='utf-8').splitlines():
        if '=' in line and not line.startswith('#'):
            k,v=line.split('=',1);os.environ[k]=v
    app=create_app();worker=CalendarWorker(app)
    report=ROOT/'private'/'calendar-live-verification.json'
    report.parent.mkdir(exist_ok=True)
    with app.engine.connect() as c:
        account=c.execute(select(m.account).where(m.account.c.Email==email.lower())).mappings().one()
        connection=dict(c.execute(select(m.google).where(m.google.c.AccountID_FK==account['AccountID'])).mappings().one())
        if connection['Status']!='connected' or not connection['CalendarID']:raise RuntimeError('Calendar connection is not ready')
        jobs=[dict(r) for r in c.execute(select(m.sync).where(m.sync.c.AccountID_FK==account['AccountID'])).mappings()]
    if phase=='created':
        selected=[j for j in jobs if '[同步驗收]' in (j['Payload'] or '')]
        if len(selected)!=2 or {j['EntityType'] for j in selected}!={'task','log'}:raise RuntimeError('Expected exactly two marked test jobs')
        plan={'account_id':account['AccountID'],'events':{j['EntityType']:{'entity_id':j['EntityID'],'event_id':j['EventID'],'sync_id':j['SyncID']} for j in selected},'phases':{}}
    else:
        plan=json.loads(report.read_text(encoding='utf-8'))
        if plan['account_id']!=account['AccountID']:raise RuntimeError('Verification account mismatch')
    selected=[j for j in jobs if j['SyncID'] in {e['sync_id'] for e in plan['events'].values()}]
    if len(selected)!=2 or any(j['State']!='synced' for j in selected):raise RuntimeError('Marked jobs are still pending synchronization')
    access_token=worker.token(connection)
    base='/calendars/'+quote(connection['CalendarID'],safe='')+'/events'
    evidence={}
    for kind,item in plan['events'].items():
        job=next(j for j in selected if j['SyncID']==item['sync_id'])
        if job['EventID']!=item['event_id']:raise RuntimeError('Event ID changed unexpectedly')
        response=worker.request('GET',base+'/'+item['event_id'],access_token)
        if phase=='deleted':
            absent=response.status_code in (404,410) or (response.status_code==200 and response.json().get('status')=='cancelled')
            if not absent or job['Action']!='delete':raise RuntimeError('Deleted event is still active')
            table,pk=(m.task,'TaskID') if kind=='task' else (m.log,'LogID')
            with app.engine.connect() as c:
                if c.execute(select(table.c[pk]).where(table.c[pk]==item['entity_id'])).first():raise RuntimeError('Test domain record still exists')
            evidence[kind]={'deleted_from_google':True,'deleted_from_database':True,'http_status':response.status_code}
            continue
        response.raise_for_status();event=response.json()
        expected=json.loads(job['Payload'])
        for key in ('summary','description'):
            if event.get(key,'')!=expected.get(key,''):raise RuntimeError('Google event content does not match saved data')
        for key in ('start','end'):
            if event[key]['dateTime']!=expected[key]['dateTime']:raise RuntimeError('Google event time differs from saved data')
        if kind=='task':
            reminder=event.get('reminders',{})
            if reminder.get('useDefault') is not False or {'method':'popup','minutes':1440} not in reminder.get('overrides',[]):raise RuntimeError('24-hour reminder is missing')
        evidence[kind]={'event_id_preserved':True,'start':event['start']['dateTime'],'end':event['end']['dateTime'],
            'matches_database':True,'reminder_24h':kind=='task'}
    response=worker.request('GET',base,access_token,params={'q':'[同步驗收]','maxResults':100})
    response.raise_for_status()
    active={e['id'] for e in response.json().get('items',[]) if e.get('status')!='cancelled'}
    expected_ids={e['event_id'] for e in plan['events'].values()}
    if phase=='deleted':
        if active & expected_ids:raise RuntimeError('Test events remain in active calendar list')
    elif active!=expected_ids:raise RuntimeError('Unexpected duplicate or missing marked test events')
    plan['phases'][phase]=evidence
    report.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding='utf-8')
    app.engine.dispose()
    return {'phase':phase,'events':evidence,'active_marked_events':len(active),'verified':True}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--email',required=True);parser.add_argument('--phase',choices=['created','updated','deleted'],required=True);args=parser.parse_args()
    try:print(json.dumps(verify(args.email,args.phase),ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'verified':False,'error_type':type(error).__name__,'reason':str(error) if isinstance(error,RuntimeError) else 'Verification failed; inspect status without exposing credentials'}))
        raise SystemExit(1)
