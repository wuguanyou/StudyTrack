"""Create a NEW Access v2 database; never alter the original .accdb."""
import sys, argparse, json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import models as m
from migrate_legacy import migrate
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

RULES={
 'StudentTable':'[ReadingGoals]>0 And [ReadingGoals]<=168',
 'EnrollTable':"[EnrollStatus] In ('修課中','已退選','已完成','已停修','已修畢') And ([TargetScore] Is Null Or ([TargetScore]>=0 And [TargetScore]<=100))",
 'TaskTable':"[TaskType] In ('作業','考試','報告','閱讀','其他') And [CompletionStatus] In ('未完成','進行中','已完成') And [Priority]>=1 And [Priority]<=3 And ([EstHours] Is Null Or [EstHours]>=0) And (([CompletionStatus]='已完成' And [DoneDate] Is Not Null) Or ([CompletionStatus]<>'已完成' And [DoneDate] Is Null))",
 'StudyLogTable':"[Minutes]>=1 And [Minutes]<=1440 And [Minutes]=Int([Minutes]) And ([FocusScore] Is Null Or ([FocusScore]>=1 And [FocusScore]<=5 And [FocusScore]=Int([FocusScore]))) And [StudyMethod] In ('自習','讀書會','線上課程','刷題','上課複習') And (([TaskID_FK] Is Null And [TaskEnrollID_FK] Is Null) Or ([TaskID_FK] Is Not Null And [TaskEnrollID_FK] Is Not Null And [TaskEnrollID_FK]=[EnrollID_FK])) And [StudyDate]<=Format(Now(),\"yyyy-mm-dd\\Thh:nn:ss\")"
}

def create_access(target, source=None):
    import win32com.client
    target=Path(target).resolve()
    if target.exists():raise RuntimeError('Target exists; refusing to overwrite')
    target.parent.mkdir(parents=True,exist_ok=True)
    dao=win32com.client.Dispatch('DAO.DBEngine.120')
    db=dao.CreateDatabase(str(target),';LANGID=0x0409;CP=1252;COUNTRY=0',128)
    db.Close()
    engine=create_engine(URL.create('access+pyodbc',query={'odbc_connect':
        'DRIVER={Microsoft Access Driver (*.mdb, *.accdb)};DBQ='+str(target)+';'}))
    m.meta.create_all(engine,checkfirst=False)
    engine.dispose()
    db=dao.OpenDatabase(str(target))
    try:
        for name,rule in RULES.items():
            table=db.TableDefs(name);table.ValidationRule=rule;table.ValidationText='StudyTrack 資料完整性驗證失敗'
        # Nonblank titles and alphanumeric legacy student IDs.
        db.TableDefs('TaskTable').Fields('TaskTitle').AllowZeroLength=False
        f=db.TableDefs('StudentTable').Fields('StudentID')
        f.ValidationRule='Is Null Or Not Like "*[!A-Za-z0-9]*"'
    finally:db.Close()
    if source:print(json.dumps(migrate(source,engine),ensure_ascii=False))
    return engine

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('target');p.add_argument('--source');args=p.parse_args()
    create_access(args.target,args.source).dispose();print('New Access database created with relationships and validation rules.')
