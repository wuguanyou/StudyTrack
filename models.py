"""The original five domain tables, plus account/session and durable Calendar outbox."""
from sqlalchemy import (MetaData, Table, Column as C, Integer as I, String as S,
                        Text, Float, ForeignKey as FK, ForeignKeyConstraint, CheckConstraint as Check,
                        UniqueConstraint, create_engine, event, text, DDL)
from pathlib import Path
import json
import re

meta = MetaData()
course = Table('CourseTable', meta,
    C('CourseCode', I, primary_key=True), C('CourseNumber', S(100)),
    C('CourseName', S(255), nullable=False), C('Teacher', S(255)),
    C('Semester', S(32)), C('Weekday', I))
student = Table('StudentTable', meta,
    C('RecStd', I, primary_key=True), C('StudentName', S(100), nullable=False),
    C('StudentID', S(100), unique=True), C('StudentDepartment', S(100)),
    C('ReadingGoals', Float, nullable=False, default=10),
    Check('ReadingGoals > 0 AND ReadingGoals <= 168'))
enroll = Table('EnrollTable', meta,
    C('EnrollID', I, primary_key=True), C('RecStd_FK', I, FK('StudentTable.RecStd'), nullable=False),
    C('CourseCode_FK', I, FK('CourseTable.CourseCode'), nullable=False),
    C('TargetScore', Float), C('EnrollStatus', S(20), nullable=False, default='修課中'),
    UniqueConstraint('RecStd_FK', 'CourseCode_FK'),
    Check("EnrollStatus IN ('修課中','已退選','已完成','已停修','已修畢')"),
    Check('TargetScore IS NULL OR (TargetScore >= 0 AND TargetScore <= 100)'))
task = Table('TaskTable', meta,
    C('TaskID', I, primary_key=True), C('EnrollID_FK', I, FK('EnrollTable.EnrollID'), nullable=False),
    C('TaskTitle', S(255), nullable=False), C('Content', Text), C('TaskType', S(20), nullable=False),
    C('ExpirationDate', S(32), nullable=False), C('CompletionStatus', S(20), nullable=False),
    C('Priority', I, nullable=False), C('EstHours', Float), C('DoneDate', S(32)),
    UniqueConstraint('TaskID', 'EnrollID_FK'),
    Check("TaskType IN ('作業','考試','報告','閱讀','其他')"),
    Check("CompletionStatus IN ('未完成','進行中','已完成')"),
    Check('Priority BETWEEN 1 AND 3'), Check('EstHours IS NULL OR EstHours >= 0'),
    Check("(CompletionStatus = '已完成' AND DoneDate IS NOT NULL) OR (CompletionStatus <> '已完成' AND DoneDate IS NULL)"))
log = Table('StudyLogTable', meta,
    C('LogID', I, primary_key=True), C('EnrollID_FK', I, FK('EnrollTable.EnrollID'), nullable=False),
    C('TaskID_FK', I), C('TaskEnrollID_FK', I), C('StudyDate', S(32), nullable=False), C('Minutes', I, nullable=False),
    C('ReadingContent', Text), C('Reflections', Text), C('StudyMethod', S(20), nullable=False),
    C('FocusScore', I),
    ForeignKeyConstraint(['TaskID_FK','TaskEnrollID_FK'], ['TaskTable.TaskID','TaskTable.EnrollID_FK']),
    Check('(TaskID_FK IS NULL AND TaskEnrollID_FK IS NULL) OR (TaskID_FK IS NOT NULL AND TaskEnrollID_FK IS NOT NULL AND TaskEnrollID_FK = EnrollID_FK)'),
    Check('Minutes BETWEEN 1 AND 1440'), Check('FocusScore IS NULL OR FocusScore BETWEEN 1 AND 5'),
    Check("StudyMethod IN ('自習','讀書會','線上課程','刷題','上課複習')"))
account = Table('AccountTable', meta,
    C('AccountID', I, primary_key=True), C('RecStd_FK', I, FK('StudentTable.RecStd'), nullable=False, unique=True),
    C('Email', S(254), nullable=False, unique=True), C('PasswordHash', Text),
    C('GoogleSub', S(255), unique=True), C('LeaderboardOptIn', I, nullable=False, default=0),
    C('Alias', S(40), nullable=False, default='學習者'), C('CreatedAt', S(32), nullable=False))
session = Table('SessionTable', meta,
    C('SessionHash', S(64), primary_key=True), C('AccountID_FK', I, FK('AccountTable.AccountID')),
    C('CsrfToken', S(100), nullable=False), C('ExpiresAt', Float, nullable=False),
    C('OAuthData', Text), C('CreatedAt', Float, nullable=False))
google = Table('CalendarConnection', meta,
    C('AccountID_FK', I, FK('AccountTable.AccountID'), primary_key=True),
    C('CalendarID', S(255)), C('TokenCiphertext', Text, nullable=False),
    C('Status', S(40), nullable=False), C('LastError', S(255)))
sync = Table('CalendarSync', meta,
    C('SyncID', I, primary_key=True), C('AccountID_FK', I, FK('AccountTable.AccountID'), nullable=False),
    C('EntityType', S(20), nullable=False), C('EntityID', I, nullable=False),
    C('EventID', S(128), nullable=False), C('Payload', Text),
    C('Action', S(20), nullable=False), C('Revision', I, nullable=False, default=1),
    C('State', S(20), nullable=False), C('Attempts', I, nullable=False, default=0),
    C('NextAttempt', Float, nullable=False, default=0), C('LastError', S(255)),
    UniqueConstraint('AccountID_FK','EntityType','EntityID'))
rate = Table('RateLimit', meta, C('Key', S(100), primary_key=True),
    C('Count', I, nullable=False), C('ResetAt', Float, nullable=False))

# Access uses DAO table validation rules instead of unsupported SQL CHECK DDL.
for table in meta.tables.values():
    for constraint in table.constraints:
        if isinstance(constraint, Check):
            # Mixed-case legacy identifiers must remain quoted on PostgreSQL too.
            expression=str(constraint.sqltext)
            for name in sorted(table.c.keys(),key=len,reverse=True):
                expression=re.sub(r'\b'+name+r'\b','"'+name+'"',expression)
            constraint.sqltext=text(expression)
            constraint.ddl_if(dialect=('sqlite','postgresql'))
log.append_constraint(Check('typeof("Minutes") = \'integer\' AND ("FocusScore" IS NULL OR typeof("FocusScore") = \'integer\')').ddl_if(dialect=('sqlite',)))
task.append_constraint(Check('length(trim("TaskTitle")) > 0').ddl_if(dialect=('sqlite','postgresql')))
student.append_constraint(Check('"StudentID" IS NULL OR (length("StudentID") > 0 AND "StudentID" NOT GLOB \'*[^A-Za-z0-9]*\')').ddl_if(dialect=('sqlite',)))

def sqlite_date_rules(engine):
    with engine.begin() as c:
        for op in ('INSERT','UPDATE'):
            c.exec_driver_sql('CREATE TRIGGER IF NOT EXISTS validate_log_date_'+op.lower()+
                ' BEFORE '+op+' ON "StudyLogTable" WHEN NEW."StudyDate" > strftime(\'%Y-%m-%dT%H:%M:%S\',\'now\',\'+8 hours\') '
                'OR julianday(NEW."StudyDate") IS NULL BEGIN SELECT RAISE(ABORT,\'Invalid study date\'); END')

def database(config):
    if config.get('ACCESS_DATABASE_PATH'):
        from sqlalchemy.engine import URL
        path = Path(config['ACCESS_DATABASE_PATH']).resolve()
        if not path.is_file():
            raise RuntimeError('Access file must be created and migrated before startup')
        url = URL.create('access+pyodbc', query={'odbc_connect':
            'DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ='+str(path)+';'})
    else:
        url = config['DATABASE_URL']
        if str(url).startswith('sqlite:///'):
            Path(str(url)[10:]).resolve().parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == 'sqlite':
        @event.listens_for(engine, 'connect')
        def pragmas(conn, _):
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('PRAGMA busy_timeout=15000')
            conn.execute('PRAGMA journal_mode=WAL')
    if engine.dialect.name != 'access':
        meta.create_all(engine)
        if engine.dialect.name=='sqlite':sqlite_date_rules(engine)
    # Access schema and table validation rules are installed by migrate_access.py.
    return engine

def seed_courses(engine, path):
    from sqlalchemy import select, func
    with engine.begin() as c:
        if c.scalar(select(func.count()).select_from(course)) == 0:
            data = json.loads(Path(path).read_text(encoding='utf-8'))
            for row in data:
                row={k:(None if v=='' else int(v) if k in ('CourseCode','Weekday') else v) for k,v in row.items()}
                c.execute(course.insert().values(**row))
