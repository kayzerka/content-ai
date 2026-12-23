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
    result=api('approveChatJoinRequest',{'chat_id':request['chat']['id'],'user_id':request['from']['id']})
    if result is not True:
        raise RuntimeError('join approval not confirmed')
    return True
