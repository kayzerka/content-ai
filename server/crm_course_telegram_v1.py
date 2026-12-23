"""Course invite transport on the existing client bot."""
import os
import requests
from crm_course_invites_v1 import authorize_join

def telegram_api(method, payload):
    if os.getenv('CRM_COURSE_INVITES_ENABLED')!='1' or os.getenv('CRM_CLIENT_SEND_ENABLED')!='1':
        raise PermissionError('course Telegram delivery disabled')
    token=os.getenv('CLIENT_TELEGRAM_BOT_TOKEN','').strip()
    if not token:
        raise PermissionError('client bot not configured')
    base=os.getenv('TELEGRAM_LOCAL_API_URL','http://127.0.0.1:8081').rstrip('/')
    try:
        response=requests.post(f'{base}/bot{token}/{method}',json=payload,timeout=15)
        response.raise_for_status()
        result=response.json()
    except Exception:
        raise RuntimeError('Telegram transport failed') from None
    if not result.get('ok'):
        raise RuntimeError('Telegram rejected operation')
    return result['result']

def handle_join(db, request, *, api=telegram_api):
    if os.getenv('CRM_COURSE_INVITES_ENABLED')!='1':
        return False
    if not authorize_join(db,request):
        return False
    from crm_course_delivery_v1 import delivery_transaction
    from datetime import datetime, timezone
    link=request['invite_link']['invite_link']
    order,step=db.execute("SELECT order_id,step FROM crm_course_invites_v1 WHERE invite_link=?",(link,)).fetchone()
    with delivery_transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS crm_course_join_receipts_v1(
            order_id TEXT NOT NULL, step TEXT NOT NULL, chat_id TEXT NOT NULL,
            user_id TEXT NOT NULL, approved_at TEXT NOT NULL, PRIMARY KEY(order_id,step))""")
    result=api('approveChatJoinRequest',{'chat_id':request['chat']['id'],'user_id':request['from']['id']})
    if result is not True:
        raise RuntimeError('join approval not confirmed')
    with delivery_transaction(db):
        db.execute("INSERT OR IGNORE INTO crm_course_join_receipts_v1 VALUES(?,?,?,?,?)",
                   (order,step,str(request['chat']['id']),str(request['from']['id']),datetime.now(timezone.utc).isoformat()))
    return True
