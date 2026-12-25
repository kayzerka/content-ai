"""Opt-in launch trigger registry. No outbound transport."""
import json
from crm_launch_builder_v1 import validate, validate_catalog

def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_trigger_v1(
        launch_id TEXT PRIMARY KEY, revision INTEGER NOT NULL,
        channel TEXT NOT NULL, keyword TEXT NOT NULL, graph_json TEXT NOT NULL,
        UNIQUE(channel,keyword))""")
    db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_lead_v1(
        launch_id TEXT NOT NULL, revision INTEGER NOT NULL, contact_id TEXT NOT NULL,
        channel TEXT NOT NULL, event_id TEXT NOT NULL, status TEXT NOT NULL,
        PRIMARY KEY(launch_id,contact_id), UNIQUE(channel,event_id))""")

def intake_schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS crm_launch_intake_pause_v1(launch_id TEXT PRIMARY KEY)")

def set_intake(db, launch_id, revision, *, paused, confirm=False):
    if confirm is not True: raise PermissionError('explicit confirmation required')
    with db:
        schema(db)
        intake_schema(db)
        if not db.execute("SELECT 1 FROM crm_launch_trigger_v1 WHERE launch_id=? AND revision=?",(launch_id,revision)).fetchone():
            raise ValueError('registered revision conflict')
        if paused:
            db.execute("INSERT OR IGNORE INTO crm_launch_intake_pause_v1 VALUES(?)",(launch_id,))
        else:
            db.execute("DELETE FROM crm_launch_intake_pause_v1 WHERE launch_id=?",(launch_id,))
    return {'status':'PAUSED' if paused else 'REGISTERED','registered_revision':revision,'outbound':False}

def prepare(db, launch_id, revision):
    """Pin a validated revision for explicit later activation; never send."""
    row=db.execute("SELECT graph_json FROM crm_launch_drafts_v1 WHERE id=? AND revision=?",(launch_id,revision)).fetchone()
    if not row: raise ValueError('revision conflict')
    graph=json.loads(row[0])
    validate(graph)
    validate_catalog(db,graph)
    triggers=[n for n in graph['nodes'] if n['kind']=='trigger']
    if len(triggers)!=1: raise ValueError('exactly one trigger required')
    c=triggers[0]['config']
    channel=c.get('channel')
    keyword=c.get('keyword','')
    if channel not in ('telegram','instagram') or not isinstance(keyword,str) or not keyword.strip() or len(keyword)>100:
        raise ValueError('invalid trigger')
    return {'launch_id':launch_id,'revision':revision,'channel':channel,'keyword':keyword.strip().casefold(),'graph_json':row[0]}

def register_trigger(db, launch_id, revision, *, confirm=False):
    if confirm is not True: raise PermissionError('explicit confirmation required')
    with db:
        schema(db)
        p=prepare(db,launch_id,revision)
        db.execute("INSERT INTO crm_launch_trigger_v1 VALUES(?,?,?,?,?)",(launch_id,revision,p['channel'],p['keyword'],p['graph_json']))
    return {'status':'REGISTERED','outbound':False}

def accept(db, *, channel, sender_id, event_id, text, verified=False):
    if verified is not True: raise PermissionError('verified adapter required')
    if channel not in ('telegram','instagram') or not isinstance(text,str) or not str(sender_id or '').strip() or not str(event_id or '').strip():
        raise ValueError('invalid event')
    with db:
        schema(db)
        row=db.execute("SELECT launch_id,revision FROM crm_launch_trigger_v1 WHERE channel=? AND keyword=?",(channel,text.strip().casefold())).fetchone()
        if not row: return {'status':'NO_MATCH'}
        intake_schema(db)
        if db.execute('SELECT 1 FROM crm_launch_intake_pause_v1 WHERE launch_id=?',(row[0],)).fetchone(): return {'status':'PAUSED'}
        sql=("SELECT DISTINCT contact_id FROM crm_telegram_bindings WHERE destination_kind='bot' AND business_connection_id='' AND chat_id=?" if channel=='telegram' else "SELECT DISTINCT contact_id FROM crm_identities WHERE lower(platform) LIKE 'instagram%' AND external_id=?")
        contacts=db.execute(sql,(str(sender_id),)).fetchall()
        if len(contacts)!=1: return {'status':'IDENTITY_REQUIRED'}
        changed=db.execute("INSERT OR IGNORE INTO crm_launch_lead_v1 VALUES(?,?,?,?,?,'GIFT_PENDING')",(row[0],row[1],contacts[0][0],channel,str(event_id))).rowcount
        return {'status':'GIFT_PENDING' if changed else 'DUPLICATE','outbound':False}
