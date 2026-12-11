"""Owner-authorized, read-only views of the imported student dataset."""
from flask import abort, g, jsonify
from sqlalchemy import select, func
import models as m


def can_view_history(app, user):
    if not user:return False
    accounts={s.strip() for s in app.config.get('ADMIN_ACCOUNT_IDS','').split(',') if s.strip()}
    subjects = {s.strip() for s in app.config.get('ADMIN_GOOGLE_SUBS', '').split(',') if s.strip()}
    return str(user.get('AccountID')) in accounts or bool(user.get('GoogleSub') and user['GoogleSub'] in subjects)


def register_history(app):
    @app.get('/api/admin/students')
    def students():
        if not can_view_history(app,g.user):
            abort(403,description='僅管理員可切換學生')
        with app.engine.connect() as c:
            result=[dict(r) for r in c.execute(select(m.student.c.RecStd,m.student.c.StudentName,m.student.c.StudentID).order_by(m.student.c.RecStd)).mappings()]
        return jsonify(rows=result)

    @app.get('/api/admin/history')
    def history():
        if not can_view_history(app, g.user):
            abort(403, description='僅限已授權的管理員查看歷史資料')
        # New accounts have no legacy StudentID. Never infer an identity binding
        # from names, and never change the caller's personal student mapping.
        legacy = select(m.student.c.RecStd).where(m.student.c.StudentID.is_not(None), m.student.c.StudentID != '')
        queries=[]
        with app.engine.connect() as c:
            students = [dict(r) for r in c.execute(select(m.student).where(m.student.c.RecStd.in_(legacy)).order_by(m.student.c.RecStd)).mappings()]
            enrollments = [dict(r) for r in c.execute(select(m.enroll, m.course.c.CourseName, m.course.c.CourseNumber, m.course.c.Teacher)
                .join(m.course, m.enroll.c.CourseCode_FK == m.course.c.CourseCode)
                .where(m.enroll.c.RecStd_FK.in_(legacy)).order_by(m.enroll.c.EnrollID)).mappings()]
            data = {}
            for name, table, pk in [('tasks', m.task, 'TaskID'), ('logs', m.log, 'LogID')]:
                query = select(table, m.enroll.c.RecStd_FK.label('RecStd'), m.course.c.CourseName).select_from(
                    table.join(m.enroll, table.c.EnrollID_FK == m.enroll.c.EnrollID).join(m.course, m.enroll.c.CourseCode_FK == m.course.c.CourseCode))
                query=query.where(m.enroll.c.RecStd_FK.in_(legacy)).order_by(table.c[pk].desc())
                queries.append(str(query))
                data[name] = [dict(r) for r in c.execute(query).mappings()]
            course_count = c.scalar(select(func.count()).select_from(m.course))
        return jsonify(students=students, enrollments=enrollments, **data,
            totals=dict(students=len(students), courses=course_count, enrollments=len(enrollments), tasks=len(data['tasks']), logs=len(data['logs'])),
            readonly=True,sql=queries)
