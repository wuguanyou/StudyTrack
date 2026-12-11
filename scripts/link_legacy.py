import sys,argparse,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select,func
import models as m

if __name__=='__main__':
    p=argparse.ArgumentParser(description='Administrator-only verified identity mapping; no web endpoint')
    p.add_argument('--email',required=True);p.add_argument('--student',required=True,type=int);p.add_argument('--confirm',action='store_true');a=p.parse_args()
    if not a.confirm:raise SystemExit('Verify identity privately, then provide --confirm')
    root=Path(__file__).resolve().parents[1]
    env={}
    if (root/'.env').exists():env=dict(line.split('=',1) for line in (root/'.env').read_text().splitlines() if '='in line and not line.startswith('#'))
    engine=m.database({'DATABASE_URL':os.getenv('DATABASE_URL',env.get('DATABASE_URL','sqlite:///'+(root/'data/studytrack.sqlite3').as_posix())),
        'ACCESS_DATABASE_PATH':os.getenv('ACCESS_DATABASE_PATH',env.get('ACCESS_DATABASE_PATH'))})
    with engine.begin() as c:
        user=c.execute(select(m.account).where(m.account.c.Email==a.email.lower())).mappings().first()
        if not user:raise SystemExit('Account does not exist')
        if not c.scalar(select(m.student.c.RecStd).where(m.student.c.RecStd==a.student)):raise SystemExit('Legacy student does not exist')
        if c.scalar(select(m.account.c.AccountID).where(m.account.c.RecStd_FK==a.student)):raise SystemExit('Student already linked')
        if c.scalar(select(func.count()).select_from(m.enroll).where(m.enroll.c.RecStd_FK==user['RecStd_FK'])):raise SystemExit('New account already has enrollments; refuse to merge automatically')
        if c.scalar(select(func.count()).select_from(m.google).where(m.google.c.AccountID_FK==user['AccountID'])):raise SystemExit('Disconnect Calendar before changing the identity mapping')
        c.execute(m.account.update().where(m.account.c.AccountID==user['AccountID']).values(RecStd_FK=a.student))
        c.execute(m.session.delete().where(m.session.c.AccountID_FK==user['AccountID']))
    print('Verified mapping saved; existing sessions revoked. Original student row retained.')
