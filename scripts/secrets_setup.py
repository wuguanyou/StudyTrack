"""Create private local environment configuration without printing any secrets."""
from pathlib import Path
import secrets
from cryptography.fernet import Fernet
root=Path(__file__).resolve().parents[1]
p=root/'.env'
if p.exists():raise SystemExit('.env already exists; refusing to overwrite')
p.write_text('APP_ENV=development\nAPP_MODE=backend\nPUBLIC_URL=http://127.0.0.1:8000\n'
    'DATABASE_URL=sqlite:///'+(root/'data/studytrack.sqlite3').as_posix()+'\n'
    'SECRET_KEY='+secrets.token_urlsafe(48)+'\nTOKEN_ENCRYPTION_KEY='+Fernet.generate_key().decode()+'\n'
    'BACKEND_TOKEN='+secrets.token_urlsafe(48)+'\nGOOGLE_CLIENT_ID=\nGOOGLE_CLIENT_SECRET=\n',encoding='utf-8')
print('Private .env created; do not commit or share it.')
