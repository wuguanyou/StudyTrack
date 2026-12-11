"""Create fresh private settings for an extracted Access delivery package."""
from pathlib import Path
import secrets
from cryptography.fernet import Fernet

root=Path(__file__).resolve().parents[1]
database=root/'data'/'StudyTrack.accdb'
settings=root/'.env'
if settings.exists():raise SystemExit('Private .env exists; refusing to overwrite.')
if not database.is_file():raise SystemExit('Extract the complete ZIP first; data/StudyTrack.accdb is missing.')
settings.write_text('APP_ENV=development\nAPP_MODE=backend\nPUBLIC_URL=http://127.0.0.1:8000\nREQUIRE_BACKEND_TOKEN=0\n'
    'ACCESS_DATABASE_PATH='+str(database)+'\nDATABASE_URL=sqlite:///'+(root/'data'/'development.sqlite3').as_posix()+'\n'
    'SECRET_KEY='+secrets.token_urlsafe(48)+'\nTOKEN_ENCRYPTION_KEY='+Fernet.generate_key().decode()+'\n'
    'BACKEND_TOKEN='+secrets.token_urlsafe(48)+'\nGOOGLE_CLIENT_ID=\nGOOGLE_CLIENT_SECRET=\n'
    'ADMIN_GOOGLE_SUBS=\nADMIN_ACCOUNT_IDS=\n',encoding='utf-8')
print('Fresh private settings created. Access is the active database; no Google credentials are included.')
