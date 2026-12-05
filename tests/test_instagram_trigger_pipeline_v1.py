"""Offline end-to-end trigger contracts. All databases temporary; network prohibited."""
import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
import marketing_funnel_bridge_v1 as bridge
import crm_instagram_triggers_v1 as triggers
import crm_campaign_autorun_v1 as autorun
import crm_adaptive_live_state_v1 as live
import crm_outbox_telegram_bridge_v1 as approval
import crm_campaign_funnel_integration_v1 as integration
import instagram_private_reply_v1 as transport
import funnel_core as funnel
from crm_campaign_run_approval_v1 import decide, get_run

@pytest.fixture
def env(tmp_path,monkeypatch):
    path=tmp_path/'crm.sqlite'
    monkeypatch.setenv('CRM_DB_PATH',str(path))
    for key in ('CRM_ADAPTIVE_INSTAGRAM_ENABLED','CRM_CAMPAIGN_AUTORUN_ENABLED','CRM_INSTAGRAM_OUTBOX_ENABLED'):
        monkeypatch.setenv(key,'1')
    monkeypatch.setenv('META_OUTBOUND_ALLOWED_RECIPIENTS','123')
    monkeypatch.setenv('MARKETING_META_ACCOUNT_IDS','456')
    monkeypatch.setenv('META_OUTBOUND_TOKEN','mock-token')
    monkeypatch.setenv('CRM_OUTBOX_ADMIN_CHAT_ID','admin')
    monkeypatch.setenv('CRM_OUTBOX_ADMIN_USER_IDS','owner')
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN','mock-telegram')
    monkeypatch.setattr(funnel,'DB_PATH',str(tmp_path/'funnel.sqlite'))
    monkeypatch.setattr(live,'DB',tmp_path/'live.sqlite')
    monkeypatch.setattr(autorun,'_DB',tmp_path/'ledger.sqlite')
    @contextmanager
    def runs():
        c=sqlite3.connect(tmp_path/'approvals.sqlite')
        try:
            with c: yield c
        finally: c.close()
    monkeypatch.setattr(approval,'_run_db',runs)
    monkeypatch.setattr(autorun,'_run_db',runs)
    # Absolute denial of unexpected HTTP or paid model calls.
    import requests,urllib.request
    monkeypatch.setattr(requests,'post',Mock(side_effect=AssertionError('unexpected network')))
    monkeypatch.setattr(requests,'get',Mock(side_effect=AssertionError('unexpected network')))
    monkeypatch.setattr(urllib.request,'urlopen',Mock(side_effect=AssertionError('unexpected network')))
    notify=Mock(return_value=Mock(json=lambda:{'ok':True,'result':{'message_id':7}},raise_for_status=lambda:None))
    monkeypatch.setattr(approval.requests,'post',notify)
    monkeypatch.setattr(integration,'adaptive_sandbox_decision',Mock(side_effect=AssertionError('paid AI prohibited')))
    db=triggers.connect();bridge.schema(db)
    db.executescript('''CREATE TABLE crm_contacts(id TEXT PRIMARY KEY,lifecycle TEXT);
    CREATE TABLE crm_identities(platform TEXT,external_id TEXT,contact_id TEXT);
    CREATE TABLE crm_products(id TEXT PRIMARY KEY,name TEXT);
    CREATE TABLE crm_marketing_campaign_drafts_v3(id TEXT PRIMARY KEY,title TEXT,product_id TEXT,scenario TEXT,audience TEXT,goal TEXT,interest_product_id TEXT,channel TEXT,status TEXT,blocks_json TEXT,report_json TEXT,created_at TEXT,updated_at TEXT);
    CREATE TABLE crm_campaign_technical_graph_v3(campaign_id TEXT PRIMARY KEY,graph_json TEXT,updated_at TEXT);
    INSERT INTO crm_contacts VALUES('contact','cold');
    INSERT INTO crm_identities VALUES('instagram','123','contact');
    INSERT INTO crm_products VALUES('horar','Хорар');''')
    db.execute('INSERT INTO crm_marketing_campaign_drafts_v3 VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',('crm','Хорар','horar','first_sale','all','purchase',None,'instagram','draft',json.dumps([{'text':'Hello'}]*8),'{}','now','v1'))
    graph={'nodes':[{'id':'campaign_0','kind':'message','text':'Вітаю! Яке питання?'},{'id':'wait','kind':'wait'},{'id':'branch','kind':'branch'},{'id':'answer','kind':'message','text':'Відповідь'},{'id':'end','kind':'end'}],
           'edges':[{'from':'campaign_0','to':'wait','label':'sent'},{'from':'wait','to':'branch','label':'received'},{'from':'branch','to':'answer','label':'interest'},{'from':'branch','to':'end','label':'refusal'},{'from':'answer','to':'wait','label':'sent'}]}
    db.execute('INSERT INTO crm_campaign_technical_graph_v3 VALUES(?,?,?)',('crm',json.dumps(graph),'v1'))
    brief={'product_id':'horar','format':'post'}
    db.execute('INSERT INTO marketing_content_v1 VALUES(?,?,?,?,?,?,?)',('content','m',1,0,json.dumps(brief),1,'APPROVED'))
    now=datetime.now(timezone.utc).isoformat()
    db.execute('INSERT INTO marketing_publication_v1 VALUES(?,?,?,?,?,?,?,?)',('pub','m','content',1,'instagram',now,'PUBLISHED',now))
    db.execute('INSERT INTO marketing_publication_attempt_v1(publication_id,token,claimed_at,lease_until,external_id,finished_at,account_id) VALUES(?,?,?,?,?,?,?)',('pub','tok',now,now,'media',now,'456'))
    config=triggers.Trigger(kind='post_comment',account_id='456',media_ids=['media'],keywords='Хорар',enabled=True,auto_prepare=True)
    db.execute('INSERT INTO marketing_funnel_mapping_v1 VALUES(?,?,?,?,?,?)',('m','horar','crm',1,'Хорар',config.model_dump_json()))
    db.commit()
    campaign={'id':'m','status':'ACTIVE','product_stale':False,'draft':{'sales_algorithm':bridge.stories.KEY,'all_products':False,'product_ids':['horar'],'crm_campaign_id':'crm'}}
    monkeypatch.setattr(bridge,'read',lambda *a:campaign)
    import marketing_campaign_core_v1 as core
    monkeypatch.setattr(core,'read',lambda *a:campaign)
    yield db,runs,notify,graph
    db.close()

def payload(text='Хорар',media='media',actor='123',kind='FEED',comment='comment'):
    return {'object':'instagram','entry':[{'id':'456','time':time.time()-10,'changes':[{'field':'comments','value':{'id':comment,'media':{'id':media,'media_product_type':kind},'from':{'id':actor,'username':'client'},'text':text}}]}]}

def count(db,table): return db.execute('SELECT COUNT(*) FROM '+table).fetchone()[0]

def test_comment_keyword_publication_and_story_classifier(env):
    db,runs,notify,_=env
    for i,p in enumerate((payload('Інше'),payload(media='foreign'),payload(kind='REELS'))): triggers.ingest_payload(db,p,i+1)
    assert count(db,'marketing_funnel_candidate_v1')==0
    triggers.ingest_payload(db,payload(comment='good'),4)
    assert count(db,'marketing_funnel_candidate_v1')==1
    assert notify.call_count==1
    row=db.execute("SELECT * FROM marketing_event_v1 WHERE comment_id='good'").fetchone()
    assert row['username']=='client' and row['source_event_at'] and row['account_id']=='456'
    with runs() as r: assert r.execute('SELECT status FROM crm_campaign_run_approvals_v1').fetchone()[0]=='pending'

@pytest.mark.parametrize('ambiguous',[False,True])
def test_unknown_or_ambiguous_never_notified(env,ambiguous):
    db,_,notify,_=env
    if ambiguous:
        db.execute("INSERT INTO crm_contacts VALUES('other','cold')")
        db.execute("INSERT INTO crm_identities VALUES('instagram','123','other')")
        db.commit()
    triggers.ingest_payload(db,payload(actor='123' if ambiguous else '999'),1)
    assert count(db,'marketing_funnel_candidate_v1')==0
    assert notify.call_count==0
    assert db.execute("SELECT reason FROM crm_instagram_trace_v1 WHERE stage='BLOCKED'").fetchone()[0]=='identity_missing_or_ambiguous'

def test_duplicate_replay_one_approval_and_no_delivery_without_approval(env,monkeypatch):
    db,runs,notify,_=env
    p=payload();triggers.ingest_payload(db,p,1);triggers.ingest_payload(db,p,1)
    assert count(db,'marketing_event_v1')==1
    assert count(db,'marketing_funnel_candidate_v1')==1
    assert notify.call_count==1
    with runs() as r: rid=r.execute('SELECT run_id FROM crm_campaign_run_approvals_v1').fetchone()[0]
    send=Mock(side_effect=AssertionError('no approval'));monkeypatch.setattr(transport,'send_approved_trigger',send)
    assert autorun.tick(rid,dry_run=False)['status']=='pending';send.assert_not_called()
    assert db.execute('SELECT attempts FROM crm_instagram_queue_receipts_v1').fetchone()[0]==2

def start(env,monkeypatch):
    db,runs,notify,graph=env
    triggers.ingest_payload(db,payload(),1)
    with runs() as r:
        row=r.execute('SELECT run_id FROM crm_campaign_run_approvals_v1').fetchone()
        assert row, [tuple(r) for r in db.execute('SELECT stage,reason FROM crm_instagram_trace_v1')]
        rid=row[0];decide(r,rid,'owner','approved')
    send=Mock(return_value={'status':'accepted','result':{'message_id':'meta-mid','recipient_id':'123'}})
    monkeypatch.setattr(transport,'send_approved_trigger',send)
    assert autorun.tick(rid,dry_run=False)['processed'][0]['status']=='accepted'
    return rid,send

def test_approved_opening_session_no_fake_consent_and_no_resend(env,monkeypatch):
    rid,send=start(env,monkeypatch)
    db,runs,_,_=env
    with runs() as r: run=get_run(r,rid)
    contact=funnel.get_contact_by_external(int(run['campaign_id']),'instagram','123')
    assert not autorun._explicit_consent(contact)
    with pytest.raises(ValueError): live.authorize_turn(rid,'123','crm')
    triggers.ingest_payload(db,payload(),1)
    autorun.tick(rid,dry_run=False)
    assert send.call_count==1
    c=live.connect();assert c.execute('SELECT node_id FROM sessions').fetchone()[0]=='wait';c.close()

def test_reply_advances_saved_graph_and_optout_stops(env,monkeypatch):
    rid,_=start(env,monkeypatch)
    import meta_queue_mac_sync_v1 as worker
    c=live.connect()
    state=json.loads(c.execute('SELECT state FROM sessions').fetchone()[0]);state['opening_accepted_at']=(datetime.now(timezone.utc)-timedelta(seconds=30)).isoformat()
    with c: c.execute('UPDATE sessions SET state=?',(json.dumps(state),))
    c.close()
    def ai(crm,campaign,body,**kw):
        assert campaign=='crm' and body.node_id=='wait'
        assert body.history[0]['text']=='Вітаю! Яке питання?'
        return {'response_draft':'Розкажіть докладніше','next_node_id':'answer','action':'reply','conversation_state':{}}
    monkeypatch.setattr(integration,'adaptive_live_draft',ai)
    import urllib.request
    class Response:
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def read(self): return json.dumps({'ok':True,'status':'accepted','result':{'message_id':'reply-mid'}}).encode()
    sent=Mock(return_value=Response());monkeypatch.setattr(urllib.request,'urlopen',sent)
    event={'event_type':'message','external_user_id':'123','external_event_id':'reply1','text':'Цікаво'}
    worker.process_adaptive_dm(event,{'status':'updated'},time.time()*1000,'456')
    c=live.connect();assert c.execute('SELECT node_id FROM sessions').fetchone()[0]=='answer';c.close()
    worker.process_adaptive_dm(event,{'status':'duplicate'},time.time()*1000,'456')
    assert sent.call_count==1
    worker.process_adaptive_dm(dict(event,external_event_id='stop',text='Стоп'),{'status':'updated'},time.time()*1000,'456')
    c=live.connect();assert c.execute('SELECT status FROM sessions').fetchone()[0]=='stop';c.close()
    assert sent.call_count==1

def test_private_reply_official_comment_id_and_window(env,monkeypatch):
    monkeypatch.setenv('IG_USER_ID','456');monkeypatch.setenv('FB_PAGE_ACCESS_TOKEN','mock');monkeypatch.setenv('META_GRAPH_VERSION','v25.0')
    event={'account_id':'456','actor_id':'123','comment_id':'comment','event_type':'comment','source_event_at':datetime.now(timezone.utc).isoformat()}
    post=Mock(return_value=Mock(raise_for_status=lambda:None,json=lambda:{'message_id':'mid','recipient_id':'123'}))
    transport.meta_send(event,'hello',post)
    assert post.call_args.kwargs['json']['recipient']=={'comment_id':'comment'}
    with pytest.raises(ValueError): transport.meta_send(dict(event,source_event_at=(datetime.now(timezone.utc)-timedelta(days=8)).isoformat()),'hello',post)
    assert post.call_count==1

def test_persistence_reload_and_authorization(env):
    db,_,_,_=env
    app=FastAPI()
    def auth(): raise HTTPException(401,'CRM local session required')
    triggers.register(app,auth,triggers.connect)
    client=TestClient(app);url='/marketing-wizard/v3/drafts/crm/instagram-trigger'
    assert client.get(url).status_code==401
    app.dependency_overrides[auth]=lambda:None
    cfg=triggers.Trigger(kind='reels_comment',account_id='456',media_ids=['media'],keywords='Хорар',enabled=True).model_dump()
    assert client.put(url,json={'campaign_id':'m','trigger':cfg}).status_code==200
    assert TestClient(app).get(url).json()['mappings'][0]['trigger']==cfg
    assert client.put(url,json={'campaign_id':'m','trigger':dict(cfg,telegram_approval=False)}).status_code==422

def test_story_and_reels_source_distinction(env):
    event={'account_id':'456','source_kind':'story_reply','comment_text':'🔥','external_post_id':'media','publication_id':'pub'}
    base={'account_id':'456','media_ids':['media'],'enabled':True}
    assert triggers.matches_trigger(event,dict(base,kind='story_reaction'))
    assert not triggers.matches_trigger(event,dict(base,kind='post_comment'))
    assert not triggers.matches_trigger(event,dict(base,kind='story_reply'))
    assert triggers.matches_trigger(dict(event,comment_text='Вітаю'),dict(base,kind='story_reply'))
    assert not triggers.matches_trigger(dict(event,source_kind='reels_comment'),dict(base,kind='post_comment'))

def test_fresh_window_required_again_before_followup(env,monkeypatch):
    rid,_=start(env,monkeypatch)
    c=live.connect();state=json.loads(c.execute('SELECT state FROM sessions').fetchone()[0])
    state['last_verified_reply_at']=(datetime.now(timezone.utc)-timedelta(hours=25)).isoformat()
    with c: c.execute('UPDATE sessions SET state=?',(json.dumps(state),))
    c.close()
    with pytest.raises(ValueError,match='window_expired'):live.authorize_turn(rid,'123','crm')

def test_unknown_transport_outcome_never_retried_or_opens_session(env,monkeypatch):
    db,runs,_,_=env;triggers.ingest_payload(db,payload(),1)
    with runs() as r:
        rid=r.execute('SELECT run_id FROM crm_campaign_run_approvals_v1').fetchone()[0];decide(r,rid,'owner','approved')
    send=Mock(side_effect=TimeoutError('uncertain'));monkeypatch.setattr(transport,'send_approved_trigger',send)
    autorun.tick(rid,dry_run=False);autorun.tick(rid,dry_run=False)
    assert send.call_count==1
    c=live.connect();assert count(c,'sessions')==0;c.close()

def test_archive_replay_recovers_already_acked_event(env,monkeypatch):
    import marketing_meta_bridge_v1 as meta
    db,_,notify,_=env
    monkeypatch.setattr(meta,'history_batch',lambda **kw:{'events':[{'id':91,'payload':payload()}],'has_more':False})
    app=FastAPI();triggers.register(app,lambda:None,triggers.connect);client=TestClient(app)
    url='/marketing-wizard/v3/drafts/crm/instagram-trigger/archive'
    assert client.post(url).json()['processed']==1
    assert client.post(url).json()['processed']==1
    assert notify.call_count==1 and count(db,'marketing_event_v1')==1

def test_local_session_cookie_401_recovery_for_both_crm_resources(monkeypatch):
    # Execute the real auth functions without importing the application's unrelated workers.
    import ast,os,hmac,hashlib
    from pathlib import Path
    from typing import Optional
    from fastapi import Request,Response,Header,Depends,APIRouter
    source=ast.parse((Path(__file__).parents[1]/'server/routes/crm_api_v1.py').read_text())
    names={'_local_browser','_cookie_value','local_session','admin_auth'}
    module=ast.Module(body=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[])
    router=APIRouter(prefix='/api/crm')
    ns=dict(os=os,hmac=hmac,hashlib=hashlib,time=time,Optional=Optional,Request=Request,Response=Response,Header=Header,HTTPException=HTTPException,router=router)
    exec(compile(module,'real_crm_auth','exec'),ns)
    for path in ('/interest-groups/v18','/marketing/v1/products'):
        router.add_api_route(path,lambda:{'ok':True},dependencies=[Depends(ns['admin_auth'])])
    app=FastAPI();app.include_router(router)
    monkeypatch.setenv('CRM_ADMIN_TOKEN','x'*40)
    client=TestClient(app,base_url='http://localhost:8001',client=('127.0.0.1',3333))
    for path in ('/api/crm/interest-groups/v18','/api/crm/marketing/v1/products'):
        client.cookies.clear();assert client.get(path).status_code==401
        assert client.post('/api/crm/local-session',headers={'X-CRM-Local-Session':'1'}).status_code==200
        assert client.get(path).status_code==200
    remote=TestClient(app,base_url='http://localhost:8001',client=('192.0.2.1',3333))
    assert remote.post('/api/crm/local-session',headers={'X-CRM-Local-Session':'1'}).status_code==403
    client.cookies.clear()
    assert client.post('/api/crm/local-session',headers={'X-CRM-Local-Session':'1','Origin':'https://evil.example'}).status_code==403

def test_public_webhook_queues_before_200_and_fails_closed(monkeypatch):
    import ast,hmac,hashlib,os
    from pathlib import Path
    from fastapi import Request
    import meta_event_queue_v1 as queue
    source=ast.parse((Path(__file__).parents[1]/'server/app.py').read_text())
    fn=next(n for n in source.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='webhook')
    app=FastAPI();ns={'app':app,'Request':Request,'os':os}
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'real_public_webhook','exec'),ns)
    monkeypatch.setenv('META_QUEUE_ENABLED','1');monkeypatch.setenv('META_APP_SECRET','test-secret')
    store=Mock(return_value=True);monkeypatch.setattr(queue,'enqueue',store)
    client=TestClient(app);raw=json.dumps(payload()).encode()
    sig='sha256='+hmac.new(b'test-secret',raw,hashlib.sha256).hexdigest()
    assert client.post('/webhook',content=raw,headers={'X-Hub-Signature-256':'bad'}).status_code==403
    store.assert_not_called()
    assert client.post('/webhook',content=raw,headers={'X-Hub-Signature-256':sig}).status_code==200
    assert store.call_count==1
    store.side_effect=RuntimeError('storage unavailable')
    assert client.post('/webhook',content=raw,headers={'X-Hub-Signature-256':sig}).status_code==503

def test_queue_worker_ack_after_pipeline_and_failure_keeps_event(env,monkeypatch):
    import meta_queue_mac_sync_v1 as worker
    api=Mock(side_effect=[{'lease_id':'lease','events':[{'id':1,'payload':payload()}]},{'ok':True}]);monkeypatch.setattr(worker,'api_call',api)
    monkeypatch.setattr(worker,'ingest_instagram_event',lambda **kw:{'status':'duplicate'})
    worker.sync_once();assert api.call_args_list[-1].args[0]=='ack'
    api.reset_mock();api.side_effect=[{'lease_id':'lease','events':[{'id':2,'payload':payload()}]}]
    monkeypatch.setattr(triggers,'ingest_payload',Mock(side_effect=RuntimeError('disk error')))
    worker.sync_once();assert api.call_count==1

@pytest.mark.parametrize('uncertain',[False,True])
def test_render_private_reply_claim_is_once_and_uses_signed_queue(env,monkeypatch,uncertain):
    import meta_event_queue_v1 as queue
    records={}
    class Result:
        def __init__(self,row=None,rows=None): self.row=row;self.rows=rows
        def fetchone(self): return self.row
        def fetchall(self): return self.rows
    class PG:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def execute(self,sql,args=()):
            if sql.startswith('SELECT payload'):return Result(rows=[(payload(),)])
            if sql.startswith('CREATE TABLE'):return Result()
            if sql.startswith('INSERT INTO'):
                account,event,req,digest=args
                if event in records:return Result()
                records[event]=[req,digest,'sending',None];return Result((req,))
            if sql.startswith('SELECT request_id'):return Result(records.get(args[1]))
            if sql.startswith('UPDATE'):
                status,result,req=args
                for row in records.values():
                    if row[0]==req:row[2:]=[status,result]
                return Result()
            raise AssertionError(sql)
    monkeypatch.setattr(queue,'connect',PG);monkeypatch.setenv('META_OUTBOUND_ENABLED','1')
    send=Mock(side_effect=TimeoutError('uncertain')) if uncertain else Mock(return_value={'message_id':'meta','recipient_id':'123'})
    monkeypatch.setattr(transport,'meta_send',send)
    app=FastAPI();app.include_router(transport.router);client=TestClient(app)
    body={'request_id':'trigger_123456789','account_id':'456','event_key':'comment:comment','text':'hello'}
    url='/api/meta-outbound/trigger-message';headers={'Authorization':'Bearer mock-token'}
    assert client.post(url,json=body).status_code==401
    first=client.post(url,json=body,headers=headers)
    assert first.status_code==200
    assert first.json()['status']==('unknown' if uncertain else 'accepted')
    again=client.post(url,json=body,headers=headers)
    assert again.json()==first.json() and send.call_count==1
    assert client.post(url,json=dict(body,text='different'),headers=headers).status_code==409
    assert send.call_count==1

def test_disabled_trigger_or_changed_graph_blocks_approved_opening(env,monkeypatch):
    db,runs,_,_=env;triggers.ingest_payload(db,payload(),1)
    with runs() as r:
        rid=r.execute('SELECT run_id FROM crm_campaign_run_approvals_v1').fetchone()[0]
        decide(r,rid,'owner','approved');run=get_run(r,rid)
    db.execute("UPDATE crm_campaign_technical_graph_v3 SET graph_json='{}'");db.commit()
    with pytest.raises(PermissionError,match='graph_changed'):transport.send_approved_trigger(rid,run['snapshot'])
    db.execute("UPDATE marketing_funnel_mapping_v1 SET trigger_json=json_set(trigger_json,'$.enabled',json('false'))");db.commit()
    with pytest.raises(HTTPException):transport.send_approved_trigger(rid,run['snapshot'])

def test_direct_trigger_and_reels_positive_routing(env):
    db,_,notify,_=env
    cfg=triggers.Trigger(kind='direct',account_id='456',keywords='Хорар',enabled=True,auto_prepare=True)
    db.execute('UPDATE marketing_funnel_mapping_v1 SET trigger_json=?',(cfg.model_dump_json(),));db.commit()
    msg={'object':'instagram','entry':[{'id':'456','messaging':[{'sender':{'id':'123'},'recipient':{'id':'456'},'timestamp':time.time()*1000,'message':{'mid':'direct','text':'Хорар'}}]}]}
    triggers.ingest_payload(db,msg,1)
    assert count(db,'marketing_funnel_candidate_v1')==1 and notify.call_count==1
    assert db.execute('SELECT source_kind FROM marketing_event_v1').fetchone()[0]=='direct'
    event={'account_id':'456','external_post_id':'media','source_kind':'reels_comment','comment_text':'Хорар'}
    assert triggers.matches_trigger(event,{'kind':'reels_comment','account_id':'456','media_ids':['media'],'enabled':True,'keywords':'Хорар'})
