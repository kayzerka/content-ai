"""Versioned launch drafts. No dispatch or downstream mutations."""
import json
from uuid import uuid4
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

KINDS = ('content_plan','campaign','trigger','gift','sale','payment','course','feedback','assessment','nurture','mentoring','end')

def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_launch_drafts_v1(
        id TEXT PRIMARY KEY, title TEXT NOT NULL, revision INTEGER NOT NULL,
        graph_json TEXT NOT NULL, updated_at TEXT NOT NULL)""")

def validate(graph):
    nodes, edges = graph.get('nodes'), graph.get('edges')
    if not isinstance(nodes,list) or not 1<=len(nodes)<=100 or not isinstance(edges,list) or len(edges)>300:
        raise ValueError('invalid graph size')
    ids=set()
    for n in nodes:
        if not isinstance(n,dict) or not isinstance(n.get('id'),str) or not n['id'] or n['id'] in ids or n.get('kind') not in KINDS or not isinstance(n.get('config',{}),dict):
            raise ValueError('invalid node')
        if n['kind']=='course':
            from crm_launch_reporting_v1 import policy
            policy(n.get('config',{}))
        ids.add(n['id'])
    links=set()
    for e in edges:
        if not isinstance(e,dict) or not isinstance(e.get('from'),str) or not isinstance(e.get('to'),str) or e['from'] not in ids or e['to'] not in ids or e['from']==e['to']:
            raise ValueError('invalid edge')
        key=(e['from'],e['to'])
        if key in links: raise ValueError('duplicate edge')
        links.add(key)
    if len(json.dumps(graph,ensure_ascii=False))>200000: raise ValueError('graph too large')

def validate_catalog(db, graph):
    """Allow incomplete drafts, reject explicit stale or incompatible references."""
    nodes = graph['nodes']
    def lookup(table, columns, key, value):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            return None
        return db.execute(f"SELECT {columns} FROM {table} WHERE {key}=?", (value,)).fetchone()
    def fail(n, message):
        raise ValueError(f"{n['id']}: {message}")
    sales = {n.get('config', {}).get('product_id') for n in nodes
             if n['kind']=='sale' and isinstance(n.get('config', {}).get('product_id'), str)
             and n['config']['product_id']}
    main = next(iter(sales)) if len(sales)==1 else None
    campaigns = {n.get('config', {}).get('campaign_id') for n in nodes
                 if n['kind']=='campaign' and isinstance(n.get('config', {}).get('campaign_id'),str)
                 and n['config']['campaign_id']}
    for n in nodes:
        c = n.get('config', {})
        if n['kind']=='content_plan' and c.get('plan_id'):
            if not isinstance(c['plan_id'],str):
                fail(n,'invalid plan_id')
            plan=lookup('marketing_campaign_v1','draft_json','id',c['plan_id'])
            if not plan:
                fail(n,'unknown content plan')
            draft=json.loads(plan[0])
            if main and not draft.get('all_products') and main not in draft.get('product_ids',[]):
                fail(n,'content plan does not match sale product')
            linked=draft.get('crm_campaign_id')
            if linked and campaigns and linked not in campaigns:
                fail(n,'content plan linked to another campaign')
        for key in ('product_id','low_ticket_product_id','course_key','campaign_id'):
            value = c.get(key)
            if value is None or value == '':
                continue
            if not isinstance(value, str):
                fail(n, 'invalid '+key)
            if key in ('product_id','low_ticket_product_id'):
                if not lookup('crm_products','id','id',value):
                    fail(n, 'unknown '+key)
        if c.get('course_key'):
            course = lookup('crm_course_catalog_v1','product_id','course_key',c['course_key'])
            if not course:
                fail(n, 'unknown course')
            if main and course[0]!=main:
                fail(n, 'course does not match sale product')
        if c.get('campaign_id'):
            campaign = lookup('crm_marketing_campaign_drafts_v3','product_id,channel','id',c['campaign_id'])
            if not campaign:
                fail(n, 'unknown campaign')
            expected = (main if n['kind']=='campaign' else c.get('product_id') if n['kind']=='mentoring' else None)
            if expected and campaign[0]!=expected:
                fail(n, 'campaign does not match product')
            channel = c.get('channel')
            if channel and campaign[1] not in (channel,'all'):
                fail(n, 'campaign channel mismatch')

def save(db, title, graph, launch_id=None, revision=0):
    title=title.strip()
    if not title or len(title)>200: raise ValueError('invalid title')
    validate(graph)
    validate_catalog(db, graph)
    stamp=datetime.now(timezone.utc).isoformat()
    with db:
        schema(db)
        if launch_id is None:
            if revision!=0: raise ValueError('invalid initial revision')
            launch_id=uuid4().hex
            db.execute("INSERT INTO crm_launch_drafts_v1 VALUES(?,?,1,?,?)",(launch_id,title,json.dumps(graph,ensure_ascii=False),stamp))
        else:
            changed=db.execute("UPDATE crm_launch_drafts_v1 SET title=?,graph_json=?,revision=revision+1,updated_at=? WHERE id=? AND revision=?",(title,json.dumps(graph,ensure_ascii=False),stamp,launch_id,revision)).rowcount
            if changed!=1: raise ValueError('revision conflict')
    return {'id':launch_id,'revision':revision+1,'status':'DRAFT'}

def listing(db):
    from crm_launch_trigger_v1 import schema as trigger_schema, intake_schema
    with db:
        schema(db)
        trigger_schema(db)
        intake_schema(db)
    return [{'id':r[0],'title':r[1],'revision':r[2],'graph':json.loads(r[3]),'updated_at':r[4],'status':r[6],'registered_revision':r[5]} for r in db.execute("SELECT d.id,d.title,d.revision,d.graph_json,d.updated_at,t.revision,CASE WHEN p.launch_id IS NOT NULL THEN 'PAUSED' WHEN t.launch_id IS NOT NULL THEN 'REGISTERED' ELSE 'DRAFT' END FROM crm_launch_drafts_v1 d LEFT JOIN crm_launch_trigger_v1 t ON t.launch_id=d.id LEFT JOIN crm_launch_intake_pause_v1 p ON p.launch_id=d.id ORDER BY d.updated_at DESC")]

class DraftIn(BaseModel):
    title: str
    graph: dict
    id: str | None = None
    revision: int = Field(default=0,ge=0)

class ReportsIn(BaseModel):
    revision: int = Field(ge=1)
    confirm: bool = False

class IntakeIn(ReportsIn):
    paused: bool

def register(router,auth,connect):
    @router.post('/launches/{launch_id}/intake')
    def intake(launch_id: str,item: IntakeIn,_: None=Depends(auth)):
        from crm_launch_trigger_v1 import set_intake
        db=connect()
        try: return set_intake(db,launch_id,item.revision,paused=item.paused,confirm=item.confirm)
        except PermissionError as exc: raise HTTPException(403,str(exc)) from exc
        except ValueError as exc: raise HTTPException(409,str(exc)) from exc
        finally: db.close()

    @router.post('/launches/{launch_id}/activate')
    def activate_launch(launch_id: str,item: ReportsIn,_: None=Depends(auth)):
        from crm_launch_activate_v1 import activate
        db=connect()
        try: return activate(db,launch_id,item.revision,confirm=item.confirm)
        except PermissionError as exc: raise HTTPException(403,str(exc)) from exc
        except ValueError as exc: raise HTTPException(409,str(exc)) from exc
        finally: db.close()

    @router.post('/launches/{launch_id}/prepare-reports')
    def prepare_reports(launch_id: str,item: ReportsIn,_: None=Depends(auth)):
        from crm_launch_report_prepare_v1 import prepare
        db=connect()
        try: return prepare(db,launch_id,item.revision,confirm=item.confirm)
        except PermissionError as exc: raise HTTPException(403,str(exc)) from exc
        except ValueError as exc: raise HTTPException(409,str(exc)) from exc
        except Exception as exc: raise HTTPException(502,'Google resource preparation failed; reconciliation may be required') from exc
        finally: db.close()

    @router.get('/launches')
    def launches(_: None=Depends(auth)):
        db=connect()
        try: return {'items':listing(db),'kinds':KINDS}
        finally: db.close()
    @router.post('/launches')
    def put_launch(item: DraftIn,_: None=Depends(auth)):
        db=connect()
        try: return save(db,item.title,item.graph,item.id,item.revision)
        except ValueError as exc: raise HTTPException(409,str(exc)) from exc
        finally: db.close()
