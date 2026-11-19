"""Group membership -> CRM warm audience evidence; not verified purchases.

Only processes updates observed by an authorized bot in a configured group.
No member enumeration, outbound, marketing consent or private message ingestion.
"""
import os
from pathlib import Path
from crm_core_v1 import connect, ingest_lead
from crm_context_memory_v1 import add_fact

def process_group_update(update):
    group_id=os.getenv("CRM_WARM_GROUP_CHAT_ID","").strip()
    if not group_id:
        return {"handled":False,"reason":"group_not_configured"}
    message=update.get("message") or {}
    cm=update.get("chat_member") or {}
    chat=(message.get("chat") or cm.get("chat") or {})
    if str(chat.get("id",""))!=group_id or chat.get("type") not in ("group","supergroup"):
        return {"handled":False,"reason":"other_chat"}
    members=[]
    for user in message.get("new_chat_members",[]):
        members.append(user)
    if cm:
        old=(cm.get("old_chat_member") or {}).get("status")
        new=(cm.get("new_chat_member") or {}).get("status")
        if old not in ("member","administrator","creator") and new in ("member","administrator","creator"):
            user=(cm.get("new_chat_member") or {}).get("user")
            if user: members.append(user)
    if not members:
        return {"handled":bool(cm),"created":0}
    db=connect(os.getenv("CRM_DB_PATH",str(Path(__file__).resolve().parent/"data"/"crm_v1.sqlite")))
    count=0
    try:
        for user in members:
            if user.get("is_bot") or not user.get("id"):
                continue
            uid=str(user["id"])
            name=(" ".join(filter(None,[user.get("first_name"),user.get("last_name")]))
                  or user.get("username") or "")
            contact=ingest_lead(db,platform="telegram_user",external_id=uid,
                                event_id="warm-group:"+group_id+":"+uid,
                                display_name=name,event_type="warm_group_member")
            add_fact(db,contact_id=contact,kind="interest",
                     value="warm_group_member",source="telegram_group_membership",
                     evidence_ref="group:"+group_id+":user:"+uid)
            count+=1
        return {"handled":True,"observed_members":count,"outbound_sent":0}
    finally:
        db.close()
