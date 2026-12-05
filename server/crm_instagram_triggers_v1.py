"""Instagram trigger configuration on the existing marketing funnel mapping.

Only authenticated queue/archive adapters may call ingest_payload. Replay never
resets approvals, transport claims, candidates or adaptive sessions.
"""
import json
import os
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from typing import Literal
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

class Trigger(BaseModel):
    kind: Literal['post_comment','reels_comment','story_reaction','story_reply','direct','manual'] = 'manual'
    account_id: str = Field(default='', max_length=100)
    media_ids: list[str] = Field(default_factory=list, max_length=100)
    publication_ids: list[str] = Field(default_factory=list, max_length=100)
    keywords: str = Field(default='', max_length=100)
    auto_register: bool = True
    auto_prepare: bool = False
    telegram_approval: Literal[True] = True
    enabled: bool = False

class TriggerSave(BaseModel):
    campaign_id: str
    trigger: Trigger

def connect():
    db=sqlite3.connect(os.getenv('CRM_DB_PATH', str(Path(__file__).parent/'data/crm_v1.sqlite')),timeout=30)
    db.row_factory=sqlite3.Row
    return db

def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS crm_instagram_trace_v1 (
        id INTEGER PRIMARY KEY, event_id TEXT NOT NULL, funnel_id TEXT NOT NULL,
        stage TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', at TEXT NOT NULL,
        UNIQUE(event_id,funnel_id,stage,reason))''')
    db.execute('''CREATE TABLE IF NOT EXISTS crm_instagram_queue_receipts_v1 (
        queue_id INTEGER PRIMARY KEY, payload TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        last_success TEXT, error TEXT)''')

def trace(db,event_id,funnel_id,stage,reason=''):
    if stage=='BLOCKED' and not reason:
        raise ValueError('blocked_reason_required')
    schema(db)
    db.execute('INSERT OR IGNORE INTO crm_instagram_trace_v1(event_id,funnel_id,stage,reason,at) VALUES(?,?,?,?,?)',
               (str(event_id),str(funnel_id or ''),stage,str(reason),datetime.now(timezone.utc).isoformat()))

def matches_trigger(event,config):
    from marketing_funnel_bridge_v1 import keyword_matches
    cfg=Trigger(**config)
    if not cfg.enabled or not cfg.auto_register or cfg.kind=='manual' or event['account_id']!=cfg.account_id:
        return False
    source=event.get('source_kind')
    if source=='comment_unknown':
        # Only a confirmed publication format can resolve a webhook without media_product_type.
        brief=json.loads(event.get('brief_json') or '{}')
        fmt=str(brief.get('format') or brief.get('content_format') or '').lower()
        source={'post':'post_comment','reels':'reels_comment','story':'story_comment','stories':'story_comment'}.get(fmt)
    if source=='story_reply' and (event.get('comment_text') or '').strip() in ('🔥','❤️','❤','😍','👏','😮','😢','😂','👍'):
        source='story_reaction'
    if source!=cfg.kind:
        return False
    if cfg.kind!='direct' and not (cfg.media_ids or cfg.publication_ids):
        return False
    if cfg.media_ids and event['external_post_id'] not in cfg.media_ids:
        return False
    if cfg.publication_ids and event.get('publication_id') not in cfg.publication_ids:
        return False
    return keyword_matches(cfg.keywords,event.get('comment_text'))

def ingest_payload(db,payload,queue_id):
    from marketing_meta_bridge_v1 import normalize
    from marketing_campaign_events_v1 import ingest_verified
    from marketing_funnel_bridge_v1 import schema as mapping_schema, collect
    mapping_schema(db);schema(db);db.commit()
    accounts={x.strip() for x in os.getenv('MARKETING_META_ACCOUNT_IDS',os.getenv('IG_USER_ID','')).split(',') if x.strip()}
    accounts.update(r[0] for r in db.execute("SELECT json_extract(trigger_json,'$.account_id') FROM marketing_funnel_mapping_v1 WHERE json_extract(trigger_json,'$.enabled')=1") if r[0])
    if not accounts:
        raise ValueError('instagram_account_allowlist_missing')
    with db:
        db.execute('INSERT INTO crm_instagram_queue_receipts_v1(queue_id,payload,attempts) VALUES(?,?,1) ON CONFLICT(queue_id) DO UPDATE SET attempts=attempts+1', (queue_id,json.dumps(payload,ensure_ascii=False)))
        for stage in ('WEBHOOK_RECEIVED','QUEUE_STORED','QUEUE_CLAIMED'):
            trace(db,'queue:'+str(queue_id),'',stage)
    try:
        for event in normalize(payload,accounts):
            stamp=event.pop('source_event_at',None)
            url=event.pop('source_story_url',None);permalink=event.pop('source_story_permalink',None)
            saved=ingest_verified(db,**event)
            with db:
                db.execute('UPDATE marketing_event_v1 SET source_event_at=COALESCE(source_event_at,?),source_story_url=COALESCE(source_story_url,?),source_story_permalink=COALESCE(source_story_permalink,?) WHERE id=?',(stamp,url,permalink,saved['id']))
                trace(db,saved['id'],'','EVENT_NORMALIZED')
                if saved['publication_id']: trace(db,saved['id'],'','PUBLICATION_MATCHED')
                # Explicit Direct trigger: exactly one matching mapping, never guess a campaign.
                if saved['status']=='UNMATCHED':
                    choices=[dict(r) for r in db.execute('SELECT * FROM marketing_funnel_mapping_v1 WHERE trigger_json IS NOT NULL') if matches_trigger(saved,json.loads(r['trigger_json']))]
                    if len(choices)==1:
                        m=choices[0]
                        db.execute("UPDATE marketing_event_v1 SET campaign_id=?,product_id=?,status='ATTRIBUTED_REVIEW_REQUIRED' WHERE id=?",(m['campaign_id'],m['product_id'],saved['id']))
                        trace(db,saved['id'],m['crm_campaign_id'],'PUBLICATION_MATCHED','explicit_trigger_scope')
                    elif len(choices)>1: trace(db,saved['id'],'','BLOCKED','ambiguous_trigger')
                    else: trace(db,saved['id'],'','BLOCKED','publication_or_trigger_not_matched')
        for row in db.execute('SELECT DISTINCT campaign_id FROM marketing_funnel_mapping_v1 WHERE trigger_json IS NOT NULL').fetchall():
            try: collect(db,row[0])
            except HTTPException as exc:
                with db: trace(db,'queue:'+str(queue_id),'','BLOCKED',str(exc.detail))
        prepare_candidates(db)
        with db:
            db.execute('UPDATE crm_instagram_queue_receipts_v1 SET last_success=?,error=NULL WHERE queue_id=?',(datetime.now(timezone.utc).isoformat(),queue_id))
    except Exception as exc:
        db.rollback()
        with db:
            db.execute('UPDATE crm_instagram_queue_receipts_v1 SET error=? WHERE queue_id=?',(type(exc).__name__+': '+str(exc)[:300],queue_id))
        raise

def prepare_candidates(db):
    from crm_campaign_funnel_integration_v1 import StageFunnelInput, stage_funnel_impl
    if not db.execute('SELECT 1 FROM marketing_funnel_mapping_v1 WHERE trigger_json IS NOT NULL').fetchone(): return
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='crm_marketing_campaign_drafts_v3'").fetchone(): return
    rows=db.execute('''SELECT x.*,d.updated_at,m.trigger_json FROM marketing_funnel_candidate_v1 x
        JOIN marketing_funnel_mapping_v1 m ON m.campaign_id=x.campaign_id AND m.crm_campaign_id=x.crm_campaign_id
        JOIN crm_marketing_campaign_drafts_v3 d ON d.id=x.crm_campaign_id
        WHERE x.stage='REQUEST_READY' AND m.trigger_json IS NOT NULL''').fetchall()
    db.commit()
    for r in rows:
        cfg=Trigger(**json.loads(r['trigger_json']))
        if not (cfg.enabled and cfg.auto_prepare): continue
        try:
            result=stage_funnel_impl(r['crm_campaign_id'],StageFunnelInput(channel='instagram',contact_ids=[r['contact_id']],expected_updated_at=r['updated_at'],confirm=True,source_event_id=r['event_id']),connect)
            with db:
                db.execute('UPDATE marketing_event_v1 SET funnel_id=? WHERE id=?',(str(result['funnel_id']),r['event_id']))
                if result['status']=='pending': trace(db,r['event_id'],r['crm_campaign_id'],'APPROVAL_PENDING',result['run_id'])
        except Exception as exc:
            with db: trace(db,r['event_id'],r['crm_campaign_id'],'BLOCKED',str(getattr(exc,'detail',str(exc)))[:300])

def register(router,auth,db_connect):
    base='/marketing-wizard/v3/drafts/{cid}/instagram-trigger'
    @router.get(base,dependencies=[Depends(auth)])
    def get_trigger(cid:str):
        from marketing_funnel_bridge_v1 import schema as mapping_schema
        db=db_connect()
        try:
            mapping_schema(db);schema(db);db.commit()
            rows=[dict(r) for r in db.execute('SELECT * FROM marketing_funnel_mapping_v1 WHERE crm_campaign_id=?',(cid,))]
            for row in rows: row['trigger']=json.loads(row.pop('trigger_json') or '{}')
            return {'mappings':rows}
        finally: db.close()
    @router.put(base,dependencies=[Depends(auth)])
    def save_trigger(cid:str,body:TriggerSave):
        from marketing_funnel_bridge_v1 import schema as mapping_schema
        from marketing_campaign_core_v1 import read
        db=db_connect()
        try:
            mapping_schema(db);db.commit()
            cfg=body.trigger
            if cfg.enabled and cfg.kind!='manual' and (not cfg.account_id or (cfg.kind!='direct' and not (cfg.media_ids or cfg.publication_ids))):
                raise HTTPException(422,'account_and_publication_scope_required')
            with db:
                db.execute('BEGIN IMMEDIATE')
                c=read(db,body.campaign_id)
                target=db.execute('SELECT product_id,channel FROM crm_marketing_campaign_drafts_v3 WHERE id=?',(cid,)).fetchone()
                if not target or target['channel'] not in ('instagram','all') or (not c['draft']['all_products'] and target['product_id'] not in c['draft']['product_ids']):
                    raise HTTPException(422,'incompatible_campaign_product')
                existing=db.execute('SELECT crm_campaign_id FROM marketing_funnel_mapping_v1 WHERE campaign_id=? AND product_id=?',(body.campaign_id,target['product_id'])).fetchone()
                if existing and existing[0]!=cid: raise HTTPException(409,'existing_mapping_targets_another_funnel')
                raw=cfg.model_dump_json() if hasattr(cfg,'model_dump_json') else cfg.json()
                db.execute('''INSERT INTO marketing_funnel_mapping_v1(campaign_id,product_id,crm_campaign_id,auto_prepare,keyword,trigger_json) VALUES(?,?,?,?,?,?)
                    ON CONFLICT(campaign_id,product_id) DO UPDATE SET trigger_json=excluded.trigger_json,auto_prepare=excluded.auto_prepare,keyword=excluded.keyword''',
                    (body.campaign_id,target['product_id'],cid,int(cfg.auto_prepare),cfg.keywords,raw))
            return {'saved':True,'trigger':json.loads(raw)}
        finally: db.close()
    @router.get(base+'/events',dependencies=[Depends(auth)])
    def events(cid:str):
        db=db_connect()
        try:
            from marketing_funnel_bridge_v1 import schema as mapping_schema
            mapping_schema(db);schema(db);db.commit()
            return {'journal':[dict(r) for r in db.execute('SELECT * FROM crm_instagram_trace_v1 WHERE funnel_id IN (?,\'\') ORDER BY id DESC LIMIT 300',(cid,))],
                    'queue':[dict(r) for r in db.execute('SELECT * FROM crm_instagram_queue_receipts_v1 ORDER BY queue_id DESC LIMIT 50')],
                    'normalized':[dict(r) for r in db.execute('SELECT e.* FROM marketing_event_v1 e WHERE e.campaign_id IN (SELECT campaign_id FROM marketing_funnel_mapping_v1 WHERE crm_campaign_id=?) OR e.campaign_id IS NULL ORDER BY e.received_at DESC LIMIT 100',(cid,))],
                    'last_success':db.execute('SELECT MAX(last_success) FROM crm_instagram_queue_receipts_v1').fetchone()[0]}
        finally: db.close()
    @router.post(base+'/archive',dependencies=[Depends(auth)])
    def archive(cid:str,after_id:int=0):
        if after_id<0: raise HTTPException(422,'invalid_cursor')
        from marketing_meta_bridge_v1 import history_batch
        batch=history_batch(after_id=after_id,limit=100)
        db=db_connect()
        try:
            last=after_id
            for row in batch['events']:
                if type(row.get('id')) is not int or row['id']<=last: raise HTTPException(502,'archive_cursor_invalid')
                ingest_payload(db,row['payload'],row['id']);last=row['id']
            return {'after_id':last,'has_more':batch['has_more'],'processed':len(batch['events'])}
        finally: db.close()
    @router.post(base+'/replay',dependencies=[Depends(auth)])
    def replay(cid:str):
        db=db_connect()
        try:
            schema(db);db.commit()
            rows=db.execute('SELECT queue_id,payload FROM crm_instagram_queue_receipts_v1 ORDER BY queue_id DESC LIMIT 100').fetchall()
            for row in rows: ingest_payload(db,json.loads(row['payload']),row['queue_id'])
            return {'replayed':len(rows),'reset_delivery_claims':False}
        finally: db.close()

def verified_source(db,cid,contacts,event_id):
    from marketing_funnel_bridge_v1 import intake_open
    from marketing_campaign_core_v1 import read
    if len(contacts)!=1: raise HTTPException(409,'single_trigger_contact_required')
    row=db.execute('''SELECT e.*,m.trigger_json,co.brief_json FROM marketing_funnel_candidate_v1 x
        JOIN marketing_event_v1 e ON e.id=x.event_id
        JOIN marketing_funnel_mapping_v1 m ON m.campaign_id=x.campaign_id AND m.crm_campaign_id=x.crm_campaign_id
        LEFT JOIN marketing_publication_v1 p ON p.id=e.publication_id
        LEFT JOIN marketing_content_v1 co ON co.id=p.content_id
        WHERE x.event_id=? AND x.crm_campaign_id=? AND x.contact_id=? AND x.stage='REQUEST_READY' ''',(event_id,cid,contacts[0])).fetchone()
    if not row or not row['trigger_json']: raise HTTPException(409,'verified_trigger_candidate_required')
    event=dict(row)
    if not matches_trigger(event,json.loads(row['trigger_json'])) or not intake_open(db,read(db,row['campaign_id'])):
        raise HTTPException(409,'trigger_disabled_or_no_longer_matches')
    ids=db.execute("SELECT DISTINCT contact_id FROM crm_identities WHERE lower(platform) LIKE 'instagram%' AND external_id=?",(row['actor_id'],)).fetchall()
    if len(ids)!=1 or ids[0][0]!=contacts[0]: raise HTTPException(409,'trigger_identity_ambiguous')
    from instagram_private_reply_v1 import check_window
    check_window(event)
    return event

def record_run_stage(snapshot,stage,reason=''):
    event=snapshot.get('trigger_event')
    if not event: return
    db=connect()
    try:
        with db: trace(db,event['id'],snapshot['generated_campaign_id'],stage,reason)
    finally: db.close()

def require_reply_window(run_id,recipient):
    from crm_adaptive_live_state_v1 import connect as session_connect
    db=session_connect()
    try:
        row=db.execute('SELECT state FROM sessions WHERE run_id=? AND recipient=?',(run_id,recipient)).fetchone()
        state=json.loads(row[0]) if row else {}
        from instagram_private_reply_v1 import check_window
        check_window({'source_event_at':state.get('last_verified_reply_at'),'event_type':'message'})
    finally: db.close()
