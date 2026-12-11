"""Compare all original domain rows after canonical type/date normalization; prints no private rows."""
import sys,argparse,json,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from migrate_legacy import read_source,normalize
import models as m

def read_target(path):
    p=Path(path)
    if p.suffix.lower()=='.accdb':return read_source(p)
    c=sqlite3.connect('file:'+p.resolve().as_posix()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row
    try:
        return {t.name:[dict(r) for r in c.execute('SELECT '+','.join('"'+col.name+'"' for col in t.columns if col.name!='TaskEnrollID_FK')+' FROM "'+t.name+'"')] for t in (m.course,m.student,m.enroll,m.task,m.log)}
    finally:c.close()

def verify(source,target):
    expected=read_source(Path(source));actual=read_target(target);counts={}
    for name in expected:
        key=next(iter(m.meta.tables[name].primary_key)).name
        a={r[key]:r for r in (normalize(name,r) for r in expected[name])}
        b={r[key]:r for r in (normalize(name,r) for r in actual[name])}
        if a!=b:raise RuntimeError('Domain records differ in '+name)
        counts[name]=len(a)
    return counts

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('target');args=p.parse_args()
    print(json.dumps(verify(args.source,args.target),ensure_ascii=False));print('All original domain records match.')
