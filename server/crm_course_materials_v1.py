"""Explicit course-specific material configuration and staging."""
from crm_course_delivery_v1 import delivery_transaction
from crm_course_outbox_v1 import stage_message

def init_materials(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_materials_v1 (
        course_key TEXT NOT NULL, step TEXT NOT NULL,
        message_text TEXT NOT NULL, PRIMARY KEY(course_key,step))""")

def configure_material(db, course_key, step, message_text):
    if step not in ('WELCOME_GIFT','LESSON_1') or not message_text.strip() or len(message_text)>4096:
        raise ValueError('invalid material')
    with delivery_transaction(db):
        init_materials(db)
        if not db.execute('SELECT 1 FROM crm_course_catalog_v1 WHERE course_key=?',(course_key,)).fetchone():
            raise ValueError('unknown course')
        db.execute("""INSERT INTO crm_course_materials_v1 VALUES(?,?,?)
            ON CONFLICT(course_key,step) DO UPDATE SET message_text=excluded.message_text""",
            (course_key,step,message_text))

def stage_material(db, *, order_id, step, operator_id, now=None):
    with delivery_transaction(db):
        init_materials(db)
        row=db.execute("""SELECT m.message_text FROM crm_course_enrollments_v1 e
            JOIN crm_course_materials_v1 m ON m.course_key=e.course_key
            WHERE e.order_id=? AND m.step=?""",(order_id,step)).fetchone()
        if not row:
            raise ValueError('course material not configured')
        return stage_message(db,order_id=order_id,step=step,message_text=row[0],
                             operator_id=operator_id,now=now)
