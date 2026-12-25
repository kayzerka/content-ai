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
        ids.add(n['id'])
    links=set()
    for e in edges:
        if not isinstance(e,dict) or not isinstance(e.get('from'),str) or not isinstance(e.get('to'),str) or e['from'] not in ids or e['to'] not in ids or e['from']==e['to']:
            raise ValueError('invalid edge')
        key=(e['from'],e['to'])
        if key in links: raise ValueError('duplicate edge')
        links.add(key)
    if len(json.dumps(graph,ensure_ascii=False))>200000: raise ValueError('graph too large')

def save(db, title, graph, launch_id=None, revision=0):
    title=title.strip()
    if not title or len(title)>200: raise ValueError('invalid title')
    validate(graph)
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
    with db: schema(db)
    return [{'id':r[0],'title':r[1],'revision':r[2],'graph':json.loads(r[3]),'updated_at':r[4],'status':'DRAFT'} for r in db.execute("SELECT id,title,revision,graph_json,updated_at FROM crm_launch_drafts_v1 ORDER BY updated_at DESC")]

class DraftIn(BaseModel):
    title: str
    graph: dict
    id: str | None = None
    revision: int = Field(default=0,ge=0)

def register(router,auth,connect):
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
