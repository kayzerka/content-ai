"""Pinned opt-in reporting policy for each launch order."""
def policy(config):
    mode=config.get('homework_mode') or 'none'
    feedback=config.get('feedback_mode') or 'none'
    reminders=config.get('homework_reminders') or 'off'
    if mode not in ('none','self','form','review') or feedback not in ('none','form') or reminders not in ('off','on'):
        raise ValueError('invalid reporting policy')
    if mode=='none' and reminders=='on': raise ValueError('reminders require homework reporting')
    return mode,feedback,reminders

def pin(db,order,config):
    mode,feedback,reminders=policy(config)
    db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_reporting_v1(
        order_id TEXT PRIMARY KEY,homework_mode TEXT NOT NULL,feedback_mode TEXT NOT NULL,homework_reminders TEXT NOT NULL)""")
    db.execute("INSERT INTO crm_launch_reporting_v1 VALUES(?,?,?,?)",(order,mode,feedback,reminders))
