"""Resolve verified private bot senders without name-based merging."""
from crm_core_v1 import ingest_lead
from crm_telegram_bindings_v1 import bind_chat

def ensure_identity(db,sender,event_id):
    uid=str(sender['id'])
    if not uid.isdigit() or int(uid)<=0: return False
    if db.execute("SELECT 1 FROM crm_deleted_identity_blocks WHERE platform IN ('telegram','telegram_bot') AND external_id=?",(uid,)).fetchone(): return False
    bound=db.execute("SELECT contact_id FROM crm_telegram_bindings WHERE destination_kind='bot' AND business_connection_id='' AND chat_id=?",(uid,)).fetchone()
    identities={r[0] for r in db.execute("SELECT contact_id FROM crm_identities WHERE platform IN ('telegram','telegram_bot') AND external_id=?",(uid,))}
    if bound: return not identities or identities=={bound[0]}
    if len(identities)>1: return False
    if identities:
        contact=next(iter(identities))
    else:
        name=' '.join(str(sender.get(k) or '') for k in ('first_name','last_name')).strip()[:200]
        contact=ingest_lead(db,platform='telegram_bot',external_id=uid,event_id=str(event_id),display_name=name,event_type='launch_inquiry')
    if db.execute("SELECT 1 FROM crm_telegram_bindings WHERE contact_id=? AND destination_kind='bot' AND business_connection_id='' AND chat_id<>?",(contact,uid)).fetchone(): return False
    bind_chat(db,contact_id=contact,destination_kind='bot',chat_id=uid,confirmed_by='verified-private-bot-update',evidence='telegram update '+str(event_id))
    return True
