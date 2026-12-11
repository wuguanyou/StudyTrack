"""Build a private ZIP from a consistent Access backup, removing live auth data."""
import argparse,json,shutil,subprocess,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pyodbc
pyodbc.pooling=False
from sqlalchemy import select,func
import win32com.client
import models as m
from verify_data import verify

ROOT=Path(__file__).resolve().parents[1]


def build(source,output):
    source=Path(source).resolve();output=Path(output).resolve()
    if output.exists():raise RuntimeError('Output already exists; choose a new output name')
    if not source.is_file() or source.suffix.lower()!='.accdb':raise RuntimeError('Consistent Access backup required')
    stage=output.parent/(output.stem+'-files')/'StudyTrack'
    if stage.exists():raise RuntimeError('Staging directory already exists')
    stage.mkdir(parents=True)
    names=subprocess.check_output(['git','ls-files'],cwd=ROOT,text=True).splitlines()
    # Explicit source roots; no environment files, databases, backups or binaries.
    for name in names:
        path=Path(name)
        allowed=path.parts[0] in {'static','scripts','docs','tests'} or path.name in {
            'app.py','models.py','calendar_sync.py','admin_history.py','README.md',
            'requirements.txt','requirements-dev.txt','courses.json','.env.example'}
        if not allowed or path.suffix.lower() in {'.accdb','.db','.zip','.exe','.pyc'}:continue
        if path.name.startswith('client_secret') or path.name=='.env':raise RuntimeError('Credential file encountered')
        dest=stage/path;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/path,dest)
    data=stage/'data';data.mkdir()
    temp=data/'delivery-sanitizing.accdb';final=data/'StudyTrack.accdb'
    shutil.copy2(source,temp)
    engine=m.database({'ACCESS_DATABASE_PATH':str(temp)})
    auth_tables=(m.sync,m.google,m.session,m.rate,m.account)
    try:
        with engine.begin() as c:
            for table in auth_tables:c.execute(table.delete())
    finally:engine.dispose()
    # Compact into a new file so deleted credential records are not retained in
    # unused Access pages. The source backup and running database are untouched.
    dao=win32com.client.Dispatch('DAO.DBEngine.120')
    dao.CompactDatabase(str(temp),str(final))
    temp.unlink()
    counts=verify(source,final)
    engine=m.database({'ACCESS_DATABASE_PATH':str(final)})
    try:
        with engine.connect() as c:
            if any(c.scalar(select(func.count()).select_from(t)) for t in auth_tables):raise RuntimeError('Live authentication data remains')
    finally:engine.dispose()
    (stage/'START_HERE.md').write_text('''# StudyTrack 快速開始

請完整解壓縮 ZIP，再在此目錄開啟 PowerShell。需要 Windows、Python 3.12 以上及相符位元的 Access ODBC 驅動。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements-dev.txt
.venv/Scripts/python.exe scripts/setup_access_delivery.py
./scripts/start-local.ps1 -Python .venv/Scripts/python.exe
```

開啟 http://127.0.0.1:8000 ，用自己設定的 Email、姓名與至少 12 字元密碼建立帳號。

要管理原有全班資料：先停止 API（Ctrl+C），由本機擁有者執行下列命令，再重新啟動。Email 填剛才自己建立的帳號，沒有預設共用密碼。

```powershell
.venv/Scripts/python.exe scripts/grant_history_access.py --email YOUR_EMAIL --local-account --confirm
./scripts/start-local.ps1 -Python .venv/Scripts/python.exe
```

登入後，在上方「操作學生」選擇同學，就能在原有九頁新增、修改及刪除學習資料。所有操作實際寫入 data/StudyTrack.accdb。學生個人登入列為新增功能。

此交付副本已清除真實帳號驗證資料、Session、Google Token 與同步工作，保留五張學習資料表。Google 登入及 Calendar 是另外設定的整合功能，未設定 Google 金鑰仍可使用本機密碼登入與原九頁。

正式公開部署另依 docs/OPERATIONS.md 設定 HTTPS 與 Backend Token。不要公開分享這個含學生資料的 ZIP。
''',encoding='utf-8')
    manifest={'domain_counts':counts,'live_authentication_tables_empty':True,'compacted':True,'contains_private_learning_data':True}
    (stage/'DELIVERY_VALIDATION.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(stage.rglob('*')):
            if path.is_file():
                if path.suffix.lower()=='.laccdb' or path.name=='.env':raise RuntimeError('Private runtime file encountered')
                archive.write(path,path.relative_to(stage.parent))
    return {'zip':str(output),'domain_counts':counts,'live_authentication_tables_empty':True,'compacted':True,'bytes':output.stat().st_size}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',required=True);parser.add_argument('--output',required=True);args=parser.parse_args()
    print(json.dumps(build(args.source,args.output),ensure_ascii=False))
