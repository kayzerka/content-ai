"""Explicitly enabled, launch-scoped authorization for verified inbound bot leads."""
import os

def permitted(db,launch,contact,chat):
    if os.getenv('CRM_LAUNCH_INBOUND_SEND_ENABLED')!='1': return False
    if not str(chat).isdigit() or int(chat)<=0: return False
    for table in ('crm_launch_lead_v1','crm_launch_trigger_v1','crm_telegram_bindings','crm_deleted_identity_blocks','crm_memory_facts'):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone(): return False
    return bool(db.execute("""SELECT 1 FROM crm_launch_lead_v1 l
        JOIN crm_launch_trigger_v1 t ON t.launch_id=l.launch_id AND t.revision=l.revision
        JOIN crm_telegram_bindings b ON b.contact_id=l.contact_id
        WHERE l.launch_id=? AND l.contact_id=? AND l.channel='telegram' AND t.channel='telegram'
        AND b.chat_id=? AND b.destination_kind='bot' AND b.business_connection_id=''
        AND b.confirmed_by='verified-private-bot-update' AND b.evidence LIKE 'telegram update %'
        AND NOT EXISTS(SELECT 1 FROM crm_deleted_identity_blocks d WHERE d.platform IN ('telegram','telegram_bot') AND d.external_id=b.chat_id)
        AND NOT EXISTS(SELECT 1 FROM crm_memory_facts f WHERE f.contact_id=l.contact_id AND f.kind='opt_out')""",(launch,contact,str(chat))).fetchone())
