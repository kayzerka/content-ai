"""Operator-only Planner Bot approval transport for CRM Growth.

Explicit dispatch only. Never sends to CRM contacts.
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import urllib.request
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from crm_growth_v2 import init_v2, request_review, transition


def utcnow():
    return datetime.now(timezone.utc).isoformat()


def init_v3(db):
    init_v2(db)
    db.execute('''CREATE TABLE IF NOT EXISTS crm_growth_planner_tokens_v3 (
      token_hash TEXT PRIMARY KEY, plan_id TEXT NOT NULL,
      operator_chat_id TEXT NOT NULL, created_at TEXT NOT NULL,
      consumed_at TEXT, decision TEXT)''')
    db.execute('''CREATE TABLE IF NOT EXISTS crm_growth_planner_delivery_v3 (
      id INTEGER PRIMARY KEY AUTOINCREMENT, plan_id TEXT NOT NULL,
      operator_chat_id TEXT NOT NULL, telegram_message_id TEXT,
      sent_at TEXT NOT NULL)''')


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_token(db, plan_id, operator_chat_id):
    if not str(operator_chat_id).strip():
        raise ValueError('operator_chat_required')
    token=secrets.token_urlsafe(32)
    db.execute('INSERT INTO crm_growth_planner_tokens_v3 VALUES (?,?,?,?,NULL,NULL)',
               (_digest(token),plan_id,str(operator_chat_id),utcnow()))
    return token


def consume(db, token, decision, chat_id):
    if decision not in ('APPROVE','REJECT'):
        raise ValueError('invalid_decision')
    if not token or len(token)>256:
        raise ValueError('invalid_token')
    row=db.execute('SELECT * FROM crm_growth_planner_tokens_v3 WHERE token_hash=?',(_digest(token),)).fetchone()
    if row is None or not hmac.compare_digest(str(row['operator_chat_id']),str(chat_id)):
        raise ValueError('unauthorized_operator')
    if row['consumed_at']:
        raise ValueError('already_consumed')
    result=transition(db,row['plan_id'],decision,'planner_bot:'+str(chat_id),'Planner Bot callback')
    db.execute('UPDATE crm_growth_planner_tokens_v3 SET consumed_at=?,decision=? WHERE token_hash=? AND consumed_at IS NULL',
               (utcnow(),decision,_digest(token)))
    return result


def telegram_post(bot_token, method, payload, *, opener=None):
    if not bot_token:
        raise ValueError('bot_token_missing')
    url='https://api.telegram.org/bot'+bot_token+'/'+method
    req=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'},method='POST')
    response=(opener or urllib.request.urlopen)(req,timeout=10)
    with response as r:
        result=json.loads(r.read().decode())
    if not result.get('ok'):
        raise RuntimeError('telegram_api_failed')
    return result.get('result',{})


def prepare_delivery(db,plan_id,operator_chat_id):
    init_v3(db)
    result=request_review(db,plan_id)
    token=create_token(db,plan_id,operator_chat_id)
    return result,token


def send_review(db,plan_id,operator_chat_id,bot_token,*,opener=None):
    """Send only to configured operator chat; call under DB transaction.

    Network delivery and DB commit cannot be atomic. A failed delivery rolls back token.
    """
    result,token=prepare_delivery(db,plan_id,operator_chat_id)
    callback_approve='gr3:A:'+token
    callback_reject='gr3:R:'+token
    if len(callback_approve.encode())>64:
        raise ValueError('callback_too_long')
    message=telegram_post(bot_token,'sendMessage',{
      'chat_id':str(operator_chat_id),
      'text':'CRM Growth plan awaiting operator review\nPlan ID: '+plan_id+'\nNo customer message will be sent.',
      'reply_markup':{'inline_keyboard':[[
        {'text':'Approve plan','callback_data':callback_approve},
        {'text':'Reject plan','callback_data':callback_reject}]]}
    },opener=opener)
    db.execute('INSERT INTO crm_growth_planner_delivery_v3(plan_id,operator_chat_id,telegram_message_id,sent_at) VALUES(?,?,?,?)',
               (plan_id,str(operator_chat_id),str(message.get('message_id','')),utcnow()))
    return {'plan_id':plan_id,'status':result['status'],'planner_bot_delivery':'SENT','customer_sends':0}


def process_callback(db, callback, expected_chat_id):
    """Call from existing Telegram callback polling loop, after chat authentication.

    Return None for callbacks not owned by Growth V3.
    """
    data=callback.get('data','')
    if not isinstance(data,str) or not data.startswith('gr3:'):
        return None
    pieces=data.split(':',2)
    if len(pieces)!=3 or pieces[1] not in ('A','R'):
        raise ValueError('invalid_callback')
    chat=str((callback.get('message') or {}).get('chat',{}).get('id',''))
    actor=str((callback.get('from') or {}).get('id',''))
    if not chat or chat!=str(expected_chat_id) or not actor:
        raise ValueError('unauthorized_operator')
    return consume(db,pieces[2],'APPROVE' if pieces[1]=='A' else 'REJECT',chat)


class CallbackPayload(BaseModel):
    callback:dict


def make_router(admin_auth,db_connect):
    router=APIRouter()
    @router.post('/growth/plans/{plan_id}/planner/send-review',dependencies=[Depends(admin_auth)])
    def dispatch(plan_id:str):
        chat=os.getenv('CRM_GROWTH_PLANNER_CHAT_ID','')
        bot=os.getenv('CRM_GROWTH_PLANNER_BOT_TOKEN','')
        if os.getenv('CRM_GROWTH_PLANNER_ENABLED','0')!='1' or not chat or not bot:
            raise HTTPException(503,'planner_bot_disabled_or_unconfigured')
        db=db_connect()
        try:
            try:
                with db: return send_review(db,plan_id,chat,bot)
            except (ValueError,RuntimeError) as exc: raise HTTPException(409,str(exc))
            except Exception: raise HTTPException(502,'planner_bot_delivery_failed')
        finally: db.close()
    @router.post('/growth/planner/callback',dependencies=[Depends(admin_auth)])
    def callback(body:CallbackPayload):
        """Authenticated bridge for existing polling adapter; not a public Telegram webhook."""
        chat=os.getenv('CRM_GROWTH_PLANNER_CHAT_ID','')
        if os.getenv('CRM_GROWTH_PLANNER_ENABLED','0')!='1' or not chat:
            raise HTTPException(503,'planner_bot_disabled_or_unconfigured')
        db=db_connect()
        try:
            init_v3(db)
            try:
                with db: result=process_callback(db,body.callback,chat)
                if result is None: raise HTTPException(404,'not_growth_callback')
                return result
            except ValueError as exc: raise HTTPException(409,str(exc))
        finally: db.close()
    return router
