"""Bridge authenticated provider updates into the launch registry."""
from crm_launch_trigger_v1 import accept

def telegram_update(connect, update, *, verified=False):
    if verified is not True:
        raise PermissionError("authenticated polling required")
    msg=update.get("message")
    if not isinstance(msg,dict):
        return {"status":"IGNORED"}
    chat=msg.get("chat") or {}
    sender=msg.get("from") or {}
    if (chat.get("type")!="private" or sender.get("is_bot") is not False
            or not sender.get("id") or chat.get("id")!=sender.get("id")
            or not isinstance(msg.get("text"),str)
            or not isinstance(update.get("update_id"),int)):
        return {"status":"IGNORED"}
    db=connect()
    try:
        if msg["text"].startswith("/start crm_"):
            from crm_launch_handoff_v1 import redeem
            return {"status":redeem(db,msg["text"][7:].strip(),chat["id"],update["update_id"],verified=True)}
        from crm_launch_homework_v1 import record
        if msg["text"].strip().startswith("/done "):
            return record(db,chat["id"],msg["text"],update["update_id"]) or {"status":"HOMEWORK_INVALID"}
        from crm_launch_trigger_v1 import schema, intake_schema
        from crm_launch_identity_v1 import ensure_identity
        with db:
            schema(db)
            intake_schema(db)
        if db.execute("SELECT 1 FROM crm_launch_trigger_v1 WHERE channel='telegram' AND keyword=? AND launch_id NOT IN (SELECT launch_id FROM crm_launch_intake_pause_v1)",(msg["text"].strip().casefold(),)).fetchone():
            if not ensure_identity(db,sender,update["update_id"]):
                return {"status":"IDENTITY_REQUIRED"}
        return accept(db,channel="telegram",sender_id=sender["id"],
                      event_id=update["update_id"],text=msg["text"],verified=True)
    finally:
        db.close()

def instagram_message(connect, *, sender_id, event_id, text, verified=False):
    if verified is not True:
        raise PermissionError("authenticated Instagram adapter required")
    db=connect()
    try:
        return accept(db,channel="instagram",sender_id=sender_id,
                      event_id=event_id,text=text,verified=True)
    finally:
        db.close()
