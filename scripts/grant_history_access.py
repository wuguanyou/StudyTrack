"""Privately authorize an existing, verified Google identity for student management."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select
import models as m

ROOT=Path(__file__).resolve().parents[1]


def grant(email,local_account=False):
    path=ROOT/'.env'
    content=path.read_text(encoding='utf-8')
    env=dict(line.split('=',1) for line in content.splitlines() if '=' in line and not line.startswith('#'))
    engine=m.database({'DATABASE_URL':env['DATABASE_URL'],'ACCESS_DATABASE_PATH':env.get('ACCESS_DATABASE_PATH')})
    try:
        with engine.connect() as db:
            account=db.execute(select(m.account).where(m.account.c.Email==email.lower())).mappings().one()
        if local_account:
            if not account['PasswordHash']:raise ValueError('Local password account required')
            key='ADMIN_ACCOUNT_IDS';identity=str(account['AccountID'])
        else:
            if not account['GoogleSub']:raise ValueError('Verified Google account required')
            key='ADMIN_GOOGLE_SUBS';identity=account['GoogleSub']
        subjects={s.strip() for s in env.get(key,'').split(',') if s.strip()}
        subjects.add(identity)
        setting=key+'='+','.join(sorted(subjects))
        if re.search(r'^'+key+r'=.*$',content,re.M):
            content=re.sub(r'^'+key+r'=.*$',lambda _:setting,content,flags=re.M)
        else:content=content.rstrip()+'\n'+setting+'\n'
        private=ROOT/'private';private.mkdir(exist_ok=True)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=private,delete=False) as f:
                temp=f.name;f.write(content)
            os.replace(temp,path)
        finally:
            if temp and Path(temp).exists():Path(temp).unlink()
    finally:engine.dispose()
    return {'student_management_access_configured':True,'restart_backend_required':True,'student_mapping_changed':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--email',required=True);parser.add_argument('--confirm',action='store_true');parser.add_argument('--local-account',action='store_true');args=parser.parse_args()
    if not args.confirm:raise SystemExit('Confirm the owner-authorized Google identity before granting access')
    try:print(json.dumps(grant(args.email,args.local_account)))
    except Exception:raise SystemExit('Authorization failed; check the verified account privately. No identity or credentials were printed.')
