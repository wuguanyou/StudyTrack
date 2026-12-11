"""Import the original five tables into a fresh private database, without assigning accounts."""
import sys, json, argparse
from pathlib import Path
from datetime import datetime
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import models as m
from sqlalchemy import select, func

def read_source(path):
    if path.suffix.lower()=='.json':
        data=json.loads(path.read_text(encoding='utf-8'))
        return {name:[dict(zip(table['cols'],row)) for row in table['rows']] for name,table in data.items()}
    import pyodbc
    tables=[m.course,m.student,m.enroll,m.task,m.log]
    c=pyodbc.connect('DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ='+str(path.resolve())+';READONLY=TRUE;')
    try:
        result={}
        for t in tables:
            columns=[col.name for col in t.columns if col.name!='TaskEnrollID_FK']
            cursor=c.execute('SELECT '+','.join('['+x+']' for x in columns)+' FROM ['+t.name+']')
            result[t.name]=[dict(zip(columns,r)) for r in cursor.fetchall()]
        return result
    finally:c.close()

def normalize(table,row):
    r={k:None if v=='' else v for k,v in row.items()}
    for col in m.meta.tables[table].columns:
        if isinstance(col.type,m.I) and r.get(col.name) is not None:r[col.name]=int(r[col.name])
        if isinstance(col.type,m.Float) and r.get(col.name) is not None:r[col.name]=float(r[col.name])
    for k in ('StudyDate','ExpirationDate','DoneDate'):
        if r.get(k):r[k]=r[k].isoformat(timespec='seconds') if isinstance(r[k],datetime) else str(r[k]).replace(' ','T')
    if table=='StudyLogTable':r['TaskEnrollID_FK']=r['EnrollID_FK'] if r.get('TaskID_FK') is not None else None
    return r

def migrate(source,engine):
    data=read_source(Path(source))
    with engine.begin() as c:
        if any(c.scalar(select(func.count()).select_from(t)) for t in (m.student,m.enroll,m.task,m.log)):
            raise RuntimeError('Target must contain no private data; original files are never overwritten')
        # Catalog may already be seeded; require exact equality rather than silently dropping records.
        if c.scalar(select(func.count()).select_from(m.course)):
            existing={r.CourseCode:dict(r._mapping) for r in c.execute(select(m.course))}
            expected={r['CourseCode']:normalize('CourseTable',r) for r in data['CourseTable']}
            if existing!=expected:raise RuntimeError('Course catalog differs; import into a fresh target')
        else:
            for row in data['CourseTable']:c.execute(m.course.insert().values(**normalize('CourseTable',row)))
        for t in (m.student,m.enroll,m.task,m.log):
            for row in data[t.name]:c.execute(t.insert().values(**normalize(t.name,row)))
    return {name:len(r) for name,r in data.items()}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('--sqlite',default='data/legacy.sqlite3');args=p.parse_args()
    target=Path(args.sqlite).resolve()
    if target.exists():raise SystemExit('Target exists; choose a new target')
    engine=m.database({'DATABASE_URL':'sqlite:///'+target.as_posix()})
    print(json.dumps(migrate(args.source,engine),ensure_ascii=False))
    print('Imported privately. No Google account is assigned to an existing student automatically.')
