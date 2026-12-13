"""Small parameterized DB-API bridge for the existing Access query contracts.

Only trusted backend SQL reaches this bridge. Browser SQL is restricted to the
five-table read-only in-memory adapter in server.py.
"""
from datetime import datetime
from decimal import Decimal
import os
import re
import threading
import psycopg
from sqlalchemy import create_engine

Error=psycopg.Error
pooling=False
_engine=None
_lock=threading.Lock()


def engine():
    global _engine
    with _lock:
        if _engine is None:
            url=os.environ.get('DATABASE_URL','')
            if not url.startswith(('postgresql://','postgresql+psycopg://')):
                raise RuntimeError('A durable PostgreSQL DATABASE_URL is required')
            url=url.replace('postgresql://','postgresql+psycopg://',1)
            _engine=create_engine(url,pool_pre_ping=True,pool_size=4,max_overflow=4,hide_parameters=True,
                                  connect_args={'connect_timeout':15,'options':'-c timezone=Asia/Taipei'})
        return _engine


def translate(sql):
    from cloud_schema import meta
    names={t.name.lower():t.name for t in meta.tables.values()}
    for table in meta.tables.values():
        names.update({c.name.lower():c.name for c in table.columns})
    if sql.strip().upper()=='SELECT @@IDENTITY':return 'SELECT LASTVAL()'
    top=re.match(r'^SELECT TOP (\d+) ',sql,re.I)
    if top:sql='SELECT '+sql[top.end():]
    sql=re.sub(r"DateAdd\('d',3,Now\(\)\)","(NOW() + INTERVAL '3 days')",sql,flags=re.I)
    sql=re.sub(r'InStr\(1,(\w+),\?,1\)',r'POSITION(lower(?) IN lower(\1))',sql,flags=re.I)
    parts=re.split(r"('(?:''|[^'])*')",sql)
    for i in range(0,len(parts),2):
        part=re.sub(r'\[([A-Za-z_][A-Za-z0-9_]*)\]',r'\1',parts[i])
        part=re.sub(r'\b[A-Za-z_][A-Za-z0-9_]*\b',lambda m:'"'+names[m[0].lower()]+'"' if m[0].lower() in names else m[0],part)
        parts[i]=part.replace('?','%s')
    sql=''.join(parts)
    if top:sql+=' LIMIT '+top[1]
    return sql


class Cursor:
    def __init__(self,raw):self.raw=raw
    def execute(self,sql,*params):
        if len(params)==1 and isinstance(params[0],(list,tuple)):params=tuple(params[0])
        self.raw.execute(translate(sql),params)
        return self
    @property
    def description(self):
        if self.raw.description is None:return None
        types={16:bool,20:int,21:int,23:int,700:float,701:float,1700:Decimal,1114:datetime,1184:datetime}
        return [(c.name,types.get(c.type_code,str),None,None,None,None,None) for c in self.raw.description]
    @property
    def rowcount(self):return self.raw.rowcount
    def fetchone(self):return self.raw.fetchone()
    def fetchall(self):return self.raw.fetchall()


class Connection:
    def __init__(self):self.raw=engine().raw_connection()
    def cursor(self):return Cursor(self.raw.cursor())
    def commit(self):self.raw.commit()
    def rollback(self):self.raw.rollback()
    def close(self):self.raw.close()


def connect(*args,**kwargs):return Connection()
