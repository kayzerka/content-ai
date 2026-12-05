"""Official comment private reply transport, separate from recipient-ID messaging.
Meta: https://developers.facebook.com/documentation/instagram-platform/private-replies
Never retries an uncertain upstream outcome. Signed queue evidence is mandatory.
"""
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field
router=APIRouter()

def check_window(event):
    try:
        stamp=datetime.fromisoformat(event['source_event_at'].replace('Z','+00:00'))
        age=(datetime.now(timezone.utc)-stamp).total_seconds()
    except (ValueError,TypeError,KeyError,AttributeError):
        raise ValueError('source_timestamp_unverified_manual_contact_required') from None
    limit=7*86400 if event.get('event_type')=='comment' else 86400
    if not 0<=age<limit: raise ValueError('instagram_window_expired_manual_contact_required')
    if event.get('event_type')=='comment' and not event.get('comment_id'):
        raise ValueError('comment_id_required')

def meta_send(event,text,post=None):
    check_window(event)
    import requests
    account=event['account_id']
    if account!=os.getenv('IG_USER_ID'): raise ValueError('instagram_account_mismatch')
    login=os.getenv('META_INSTAGRAM_LOGIN','facebook')
    if login not in ('facebook','instagram'): raise ValueError('unsupported_instagram_login')
    token=(os.getenv('IG_ACCESS_TOKEN') if login=='instagram' else (os.getenv('FB_PAGE_ACCESS_TOKEN') or os.getenv('META_PAGE_ACCESS_TOKEN') or os.getenv('PAGE_ACCESS_TOKEN')))
    version=os.getenv('META_GRAPH_VERSION','')
    import re
    if not token or not re.fullmatch(r'v\d+\.\d+',version): raise ValueError('meta_transport_not_configured')
    recipient={'comment_id':event['comment_id']} if event['event_type']=='comment' else {'id':event['actor_id']}
    host='graph.instagram.com' if login=='instagram' else 'graph.facebook.com'
    response=(post or requests.post)(f'https://{host}/{version}/{account}/messages',
        headers={'Authorization':'Bearer '+token},json={'recipient':recipient,'message':{'text':text}},timeout=30)
    response.raise_for_status()
    data=response.json()
    if not data.get('message_id') or str(data.get('recipient_id'))!=event['actor_id']:
        raise ValueError('delivery_or_recipient_unverified')
    return data

class Send(BaseModel):
    request_id: str = Field(min_length=10,max_length=100)
    account_id: str = Field(min_length=1,max_length=100)
    event_key: str = Field(min_length=1,max_length=300)
    text: str = Field(min_length=1,max_length=1000)

@router.post('/api/meta-outbound/trigger-message')
def send_once(body:Send,authorization:str|None=Header(default=None)):
    token=os.getenv('META_OUTBOUND_TOKEN','').strip()
    if not token or not authorization or not hmac.compare_digest(authorization,'Bearer '+token):
        raise HTTPException(401,'Unauthorized')
    if os.getenv('META_OUTBOUND_ENABLED')!='1': raise HTTPException(503,'outbound_disabled')
    from meta_event_queue_v1 import connect
    from instagram_trigger_event_normalize_v1 import normalize
    # The caller cannot supply a fabricated comment timestamp or recipient.
    prefix,_,ident=body.event_key.partition(':')
    if prefix not in ('comment','message') or not ident: raise HTTPException(422,'unsupported_source_event')
    entry={'id':body.account_id}
    if prefix=='comment': entry['changes']=[{'field':'comments','value':{'id':ident}}]
    else: entry['messaging']=[{'message':{'mid':ident}}]
    with connect() as db:
        rows=db.execute("SELECT payload FROM meta_private.meta_webhook_events WHERE payload @> %s::jsonb ORDER BY id",(json.dumps({'object':'instagram','entry':[entry]}),)).fetchall()
    events=[e for r in rows for e in normalize(r[0],{body.account_id}) if e['event_key']==body.event_key]
    if not events: raise HTTPException(409,'signed_queue_evidence_missing')
    event=events[0]
    if any((e['actor_id'],e.get('comment_id'),e['external_post_id'])!=(event['actor_id'],event.get('comment_id'),event['external_post_id']) for e in events):
        raise HTTPException(409,'ambiguous_queue_evidence')
    allowed={v.strip() for v in os.getenv('META_OUTBOUND_ALLOWED_RECIPIENTS','').split(',')}
    if event['actor_id'] not in allowed: raise HTTPException(409,'recipient_not_allowlisted')
    try: check_window(event)
    except ValueError as exc: raise HTTPException(409,str(exc)) from None
    digest=hashlib.sha256(body.text.encode()).hexdigest()
    with connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS meta_private.instagram_trigger_sends_v1 (
            account_id TEXT NOT NULL,event_key TEXT NOT NULL,request_id TEXT NOT NULL UNIQUE,
            text_hash TEXT NOT NULL,status TEXT NOT NULL,result_json TEXT,
            PRIMARY KEY(account_id,event_key))''')
        inserted=db.execute("INSERT INTO meta_private.instagram_trigger_sends_v1 VALUES(%s,%s,%s,%s,'sending',NULL) ON CONFLICT DO NOTHING RETURNING request_id",(body.account_id,body.event_key,body.request_id,digest)).fetchone()
        if not inserted:
            old=db.execute('SELECT request_id,text_hash,status,result_json FROM meta_private.instagram_trigger_sends_v1 WHERE account_id=%s AND event_key=%s',(body.account_id,body.event_key)).fetchone()
            if not old or old[0]!=body.request_id or old[1]!=digest: raise HTTPException(409,'event_already_reserved')
            return {'ok':old[2]=='accepted','status':old[2],'result':json.loads(old[3] or '{}')}
    status='unknown';result={}
    try:
        result=meta_send(event,body.text);status='accepted'
    except Exception:
        # Includes timeout after Meta accepted the request. Never send again.
        pass
    with connect() as db:
        db.execute('UPDATE meta_private.instagram_trigger_sends_v1 SET status=%s,result_json=%s WHERE request_id=%s',(status,json.dumps(result),body.request_id))
    return {'ok':status=='accepted','status':status,'result':result}

