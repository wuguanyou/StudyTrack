"""Import a downloaded Web OAuth client into private .env without printing credentials."""
import argparse, json, os, re, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CALLBACKS={
    'https://studytrack-v2-wuguanyou.onrender.com/auth/google/callback',
    'https://studytrack-v2-wuguanyou.onrender.com/auth/calendar/callback',
    'http://127.0.0.1:8000/auth/google/callback',
    'http://127.0.0.1:8000/auth/calendar/callback',
}

def import_client(source, expected_project):
    payload=json.loads(Path(source).read_text(encoding='utf-8-sig'))
    web=payload.get('web')
    if not isinstance(web,dict):raise ValueError('Expected a Web application OAuth client')
    if web.get('project_id')!=expected_project:raise ValueError('OAuth project does not match StudyTrack')
    if web.get('token_uri')!='https://oauth2.googleapis.com/token':raise ValueError('Unexpected Google token endpoint')
    if not CALLBACKS.issubset(set(web.get('redirect_uris',[]))):raise ValueError('Required Render/local callback URLs are missing')
    client_id=web.get('client_id','');secret=web.get('client_secret','')
    if not client_id.endswith('.apps.googleusercontent.com') or not secret:raise ValueError('Missing Google OAuth credentials')
    if any(ch in client_id+secret for ch in '\r\n'):raise ValueError('Invalid credential encoding')
    env_path=ROOT/'.env'
    if not env_path.is_file():raise ValueError('Private .env must already exist')
    content=env_path.read_text(encoding='utf-8')
    for key,value in [('GOOGLE_CLIENT_ID',client_id),('GOOGLE_CLIENT_SECRET',secret)]:
        pattern=r'^'+key+r'=.*$'
        if re.search(pattern,content,re.M):content=re.sub(pattern,lambda _:key+'='+value,content,flags=re.M)
        else:content=content.rstrip()+'\n'+key+'='+value+'\n'
    private=ROOT/'private';private.mkdir(exist_ok=True)
    name=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=private,delete=False) as f:
            name=f.name;f.write(content)
        os.replace(name,env_path)
    finally:
        if name and Path(name).exists():Path(name).unlink()
    return {'project':web['project_id'],'credentials_loaded':True,'required_callbacks':len(CALLBACKS)}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source');parser.add_argument('--project',required=True)
    args=parser.parse_args()
    try:print(json.dumps(import_client(args.source,args.project)))
    except (ValueError,OSError,KeyError):raise SystemExit('Import failed: check client type, project, callback URLs and file access. No credentials were printed.')
