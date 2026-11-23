# Operator-controlled CRM marketing campaign drafts. No delivery integration.
import json, os, sqlite3, uuid
from datetime import datetime, timezone
from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

class Generate(BaseModel):
    product_id:str=Field(min_length=1,max_length=80)
    title:str=Field(default='BV → Gift · теплі клієнти',max_length=200)
class Update(BaseModel):
    blocks:list[dict]=Field(min_length=1,max_length=20)
    expected_updated_at:str

def register(router, auth, connect):
    def dbopen():
        db=connect()
        return db
    def schema(db):
        db.execute('''CREATE TABLE IF NOT EXISTS crm_marketing_campaign_drafts_v2 (
          id TEXT PRIMARY KEY, title TEXT NOT NULL, product_id TEXT NOT NULL,
          source_group TEXT NOT NULL, audience TEXT NOT NULL, goal TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'draft', blocks_json TEXT NOT NULL,
          report_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
    def cohort(db):
        # Same evidence types as interest-groups/v18; never accept IDs from browser.
        rows=db.execute('''SELECT DISTINCT c.id FROM crm_contacts c
            WHERE c.lifecycle='warm' AND (
              EXISTS (SELECT 1 FROM crm_memory_facts f WHERE f.contact_id=c.id
                AND f.kind='interest' AND f.value IN ('product:bv_session','product:bv_training'))
              OR EXISTS (SELECT 1 FROM crm_v2_product_interests p WHERE p.contact_id=c.id
                AND p.product_id IN ('bv_session','bv_training'))
            ) ORDER BY c.id''').fetchall()
        return [r[0] for r in rows]
    def gift_products(db):
        rows=db.execute('SELECT * FROM crm_products WHERE active=1 ORDER BY name').fetchall()
        result=[]
        for row in rows:
            p=dict(row)
            try: tags=json.loads(p.get('tags_json') or '[]')
            except (TypeError,ValueError): tags=[]
            if not isinstance(tags,list):tags=[]
            if any(str(t).strip().lower() in ('gift','подарунок','подарунковий','gift_product') for t in tags):
                p['tags']=tags;p.pop('tags_json',None);result.append(p)
        return result
    def load(db,cid):
        schema(db)
        row=db.execute('SELECT * FROM crm_marketing_campaign_drafts_v2 WHERE id=?',(cid,)).fetchone()
        if not row:raise HTTPException(404,'campaign_not_found')
        d=dict(row);d['blocks']=json.loads(d.pop('blocks_json'));d['report']=json.loads(d.pop('report_json'))
        return d
    @router.get('/marketing-wizard/v2/options',dependencies=[Depends(auth)])
    def options():
        db=dbopen()
        try:
            return {'source_group':'bv','audience':'warm','goal':'purchase','scenario':'cross_sell',
                    'cohort_count':len(cohort(db)),'products':gift_products(db),'outbound':False}
        finally:db.close()
    @router.post('/marketing-wizard/v2/generate',dependencies=[Depends(auth)])
    def generate(item:Generate):
        db=dbopen()
        try:
            products={p['id']:p for p in gift_products(db)}
            p=products.get(item.product_id)
            if p is None:raise HTTPException(422,'select_existing_active_gift_product')
            ids=cohort(db)
            if not ids:raise HTTPException(422,'no_confirmed_warm_bv_contacts')
            key=os.getenv('OPENAI_API_KEY','').strip()
            if not key:raise HTTPException(503,'OPENAI_API_KEY_not_configured')
            product={k:p.get(k) for k in ('id','name','description','audience','price_minor','currency','url','tags')}
            instructions=('Створи українською повну маркетингову кампанію перехресного продажу. '
                'Джерельний інтерес: Божественне вирівнювання, сеанси або навчання; '
                'аудиторія: теплі контакти; мета: покупка подарункового продукту. '
                'Не вигадуй ціни, знижки, гарантії, дедлайни, відгуки, попередні покупки чи згоду на розсилку. '
                'Не використовуй персональні дані. Не стверджуй медичних результатів. '
                'Поверни ТІЛЬКИ JSON object: {"blocks":[{"title":"...","text":"..."}],'
                '"report":{"strategy":"...","risks":"...","next_steps":"..."}}. '
                'Рівно 6 блоків: сегмент/гіпотеза, офер, перший контакт, прогрів, заперечення, CTA. '
                'Короткі конкретні тексти, без тиску. Це лише чернетка, не відправляй нічого.')
            try:
                from openai import OpenAI
                response=OpenAI(api_key=key,timeout=60,max_retries=0).chat.completions.create(
                    model=os.getenv('CRM_AI_MODEL','gpt-4o-mini'),temperature=0.4,
                    response_format={'type':'json_object'},
                    messages=[{'role':'system','content':instructions},
                              {'role':'user','content':json.dumps({'product':product,'audience_size':len(ids)},ensure_ascii=False)}])
                payload=json.loads(response.choices[0].message.content or '{}')
            except Exception as exc:raise HTTPException(502,'AI_generation_failed:'+type(exc).__name__) from exc
            blocks=payload.get('blocks');report=payload.get('report')
            if not isinstance(blocks,list) or len(blocks)!=6 or not isinstance(report,dict):
                raise HTTPException(502,'AI_invalid_campaign_structure')
            clean=[]
            for b in blocks:
                if not isinstance(b,dict) or not isinstance(b.get('title'),str) or not isinstance(b.get('text'),str):
                    raise HTTPException(502,'AI_invalid_block')
                clean.append({'title':b['title'][:150],'text':b['text'][:8000]})
            report={k:str(v)[:3000] for k,v in report.items()}
            report.update({'audience_count_at_creation':len(ids),'product_name':p['name'],
                           'source_group':'bv_session+bv_training','outbound_messages':0,
                           'requires_operator_review':True,'ai_generated':True})
            schema(db);now=datetime.now(timezone.utc).isoformat();cid=uuid.uuid4().hex
            with db:
                db.execute('''INSERT INTO crm_marketing_campaign_drafts_v2
                    (id,title,product_id,source_group,audience,goal,status,blocks_json,report_json,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
                    (cid,item.title,item.product_id,'bv','warm','purchase','draft',
                     json.dumps(clean,ensure_ascii=False),json.dumps(report,ensure_ascii=False),now,now))
            return load(db,cid)
        finally:db.close()
    @router.get('/marketing-wizard/v2/drafts',dependencies=[Depends(auth)])
    def drafts():
        db=dbopen()
        try:
            schema(db)
            rows=db.execute('SELECT id,title,product_id,status,updated_at FROM crm_marketing_campaign_drafts_v2 ORDER BY created_at DESC LIMIT 100').fetchall()
            return {'items':[dict(r) for r in rows]}
        finally:db.close()
    @router.get('/marketing-wizard/v2/drafts/{cid}',dependencies=[Depends(auth)])
    def detail(cid:str):
        db=dbopen()
        try:return load(db,cid)
        finally:db.close()
    @router.post('/marketing-wizard/v2/drafts/{cid}/blocks',dependencies=[Depends(auth)])
    def update(cid:str,item:Update):
        clean=[]
        for b in item.blocks:
            title=b.get('title');content=b.get('text')
            if not isinstance(title,str) or not isinstance(content,str) or len(title)>150 or len(content)>8000:
                raise HTTPException(422,'invalid_block')
            clean.append({'title':title,'text':content})
        db=dbopen()
        try:
            old=load(db,cid)
            if old['updated_at']!=item.expected_updated_at:raise HTTPException(409,'draft_changed_reload')
            now=datetime.now(timezone.utc).isoformat()
            with db:
                changed=db.execute('UPDATE crm_marketing_campaign_drafts_v2 SET blocks_json=?,updated_at=? WHERE id=? AND updated_at=? AND status=?',
                    (json.dumps(clean,ensure_ascii=False),now,cid,item.expected_updated_at,'draft')).rowcount
                if changed!=1:raise HTTPException(409,'draft_changed_reload')
            return load(db,cid)
        finally:db.close()
