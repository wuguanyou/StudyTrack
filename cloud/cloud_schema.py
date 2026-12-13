"""PostgreSQL schema matching the original Access application contracts."""
from pathlib import Path
import sys
from sqlalchemy import (MetaData, Table, Column, Integer, String, Text, Float,
                        DateTime, ForeignKey, UniqueConstraint, CheckConstraint, Index, text)

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import models

meta=MetaData()
for source in (models.course,models.student,models.enroll,models.task,models.log):
    source.to_metadata(meta)
for table in meta.tables.values():
    for constraint in list(table.constraints):
        if isinstance(constraint,CheckConstraint):
            expression=str(constraint.sqltext)
            if ' GLOB ' in expression or 'typeof(' in expression:
                table.constraints.remove(constraint)
meta.tables['StudentTable'].append_constraint(CheckConstraint('"StudentID" IS NULL OR "StudentID" ~ \'^[A-Za-z0-9]+$\''))
meta.tables['CourseTable'].append_column(Column('Remark',Text))
for name in ('TaskTable','StudyLogTable'):
    meta.tables[name].append_column(Column('RowVersion',Integer,nullable=False,server_default=text('1')))
    meta.tables[name].append_constraint(CheckConstraint('"RowVersion">=1'))
for table,column in [('TaskTable','ExpirationDate'),('TaskTable','DoneDate'),('StudyLogTable','StudyDate')]:
    meta.tables[table].c[column].type=DateTime()
# Defaults must also apply to SQL written by the original forms, not only ORM inserts.
meta.tables['StudentTable'].c.ReadingGoals.server_default=__import__('sqlalchemy').DefaultClause('10')
meta.tables['EnrollTable'].c.EnrollStatus.server_default=__import__('sqlalchemy').DefaultClause('修課中')

account=Table('AccountTable',meta,
    Column('AccountID',Integer,primary_key=True),
    Column('RecStd_FK',Integer,ForeignKey('StudentTable.RecStd'),nullable=False,unique=True),
    Column('Email',String(254),nullable=False,unique=True),
    Column('PasswordHash',String(255),nullable=False),Column('GoogleSub',String(255),unique=True),
    Column('CreatedAt',Float,nullable=False),
    CheckConstraint('length(trim("Email"))>3 AND position(\'@\' in "Email")>1'),
    CheckConstraint('"PasswordHash" LIKE \'scrypt:%\' AND "CreatedAt">0'))
session=Table('SessionTable',meta,
    Column('SessionHash',String(64),primary_key=True),Column('AccountID_FK',Integer,ForeignKey('AccountTable.AccountID')),
    Column('CsrfToken',String(64),nullable=False),Column('ExpiresAt',Float,nullable=False),
    CheckConstraint('length("SessionHash")=64 AND length("CsrfToken")>=32 AND "ExpiresAt">0'))
google=Table('GoogleConnection',meta,
    Column('AccountID_FK',Integer,ForeignKey('AccountTable.AccountID'),primary_key=True,autoincrement=False),
    Column('TokenCiphertext',Text),Column('CalendarID',String(255)),Column('CalendarTag',String(64),nullable=False),
    Column('Status',String(30),nullable=False),Column('LastError',String(255)),
    CheckConstraint('"Status" IN (\'pending\',\'connected\',\'reauthorize\',\'disconnected\')'),
    CheckConstraint('length("CalendarTag")=32 AND ("Status"<>\'connected\' OR "TokenCiphertext" IS NOT NULL)'))
sync=Table('CalendarSync',meta,
    Column('SyncID',Integer,primary_key=True),Column('AccountID_FK',Integer,ForeignKey('AccountTable.AccountID'),nullable=False),
    Column('EntityType',String(10),nullable=False),Column('EntityID',Integer,nullable=False),
    Column('EventID',String(64),nullable=False),Column('Action',String(10),nullable=False),Column('Payload',Text),
    Column('State',String(16),nullable=False),Column('Revision',Integer,nullable=False),
    Column('Attempts',Integer,nullable=False),Column('NextAttempt',Float,nullable=False),Column('LastError',String(255)),
    UniqueConstraint('AccountID_FK','EntityType','EntityID'),
    CheckConstraint('"EntityType" IN (\'task\',\'log\') AND "Action" IN (\'upsert\',\'delete\') AND "State" IN (\'pending\',\'synced\')'),
    CheckConstraint('"EntityID">0 AND length("EventID")=32 AND "Revision">=1 AND "Attempts">=0 AND "NextAttempt">=0'),
    CheckConstraint('"Action"=\'delete\' OR "Payload" IS NOT NULL'))
Index('IX_Session_Expires',session.c.ExpiresAt)
Index('IX_Sync_Pending',sync.c.AccountID_FK,sync.c.State,sync.c.NextAttempt)
Index('IX_Log_EnrollDate',meta.tables['StudyLogTable'].c.EnrollID_FK,meta.tables['StudyLogTable'].c.StudyDate)


def install_schema():
    from cloud_database import engine
    meta.create_all(engine())
