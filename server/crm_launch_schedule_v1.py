"""Immutable individual launch schedule, using local calendar days."""
from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo

def pin(db,order,config):
    days=int(config.get('days',10))
    if not 1<=days<=365: raise ValueError('invalid course duration')
    lesson=time.fromisoformat(config.get('lesson_time','09:00'))
    reminder=time.fromisoformat(config.get('reminder_time','18:00'))
    if lesson.tzinfo or reminder.tzinfo or reminder<=lesson: raise ValueError('invalid local schedule')
    zone=ZoneInfo(config.get('timezone','Europe/Kyiv'))
    db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_schedule_v1(
        order_id TEXT PRIMARY KEY,days INTEGER,lesson_time TEXT,reminder_time TEXT,timezone TEXT)""")
    db.execute("INSERT INTO crm_launch_schedule_v1 VALUES(?,?,?,?,?)",(order,days,lesson.isoformat(),reminder.isoformat(),zone.key))

def settings(db,order):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_launch_schedule_v1'").fetchone(): return None
    return db.execute("SELECT days,lesson_time,reminder_time,timezone FROM crm_launch_schedule_v1 WHERE order_id=?",(order,)).fetchone()

def next_lesson(db,order,now):
    row=settings(db,order)
    if not row: return now+timedelta(days=1)
    zone=ZoneInfo(row[3])
    return datetime.combine(now.astimezone(zone).date()+timedelta(days=1),time.fromisoformat(row[1]),zone)
