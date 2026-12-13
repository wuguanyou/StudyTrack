from datetime import timedelta
import os
import time
from urllib.parse import urlsplit
from flask import abort,request

# Keep original dates, timer calculations and SQL NOW() in Taipei time on Linux.
os.environ['TZ']='Asia/Taipei'
if hasattr(time,'tzset'):time.tzset()


def settings(app,root):
    public=os.environ.get('PUBLIC_URL','').rstrip('/')
    secret=os.environ.get('SECRET_KEY','');key=os.environ.get('TOKEN_ENCRYPTION_KEY','')
    if not public.startswith('https://') or len(secret)<32 or not key:
        raise RuntimeError('Cloud secrets and HTTPS PUBLIC_URL must be configured')
    app.config.update(SECRET_KEY=secret,TOKEN_ENCRYPTION_KEY=key,
        SESSION_COOKIE_NAME='studytrack_oauth',SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=True,SESSION_COOKIE_SAMESITE='Lax',
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=10),REMOTE_PUBLIC_URL=public,
        GOOGLE_CLIENT_ID=os.environ.get('GOOGLE_CLIENT_ID',''),
        GOOGLE_CLIENT_SECRET=os.environ.get('GOOGLE_CLIENT_SECRET',''))


def guard(app):
    public=app.config['REMOTE_PUBLIC_URL']
    if request.host.split(':')[0] != urlsplit(public).hostname:abort(403)
    if request.path=='/health' and request.method=='GET':
        return {'service':'StudyTrack cloud','storage':'PostgreSQL','ok':True}
