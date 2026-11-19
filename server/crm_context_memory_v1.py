"""Evidence-first CRM memory and product recommendations; no automatic messaging."""
import json
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

def now():
    return datetime.now(timezone.utc).isoformat()

def init(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS crm_memory_facts (
      id TEXT PRIMARY KEY, contact_id TEXT NOT NULL REFERENCES crm_contacts(id),
      kind TEXT NOT NULL CHECK(kind IN ('interest','need','objection','preference','note','opt_out')),
      value TEXT NOT NULL, source TEXT NOT NULL, evidence_ref TEXT NOT NULL,
      created_at TEXT NOT NULL, UNIQUE(contact_id,kind,value,source,evidence_ref)
    );
    CREATE INDEX IF NOT EXISTS crm_memory_contact_idx ON crm_memory_facts(contact_id,created_at);
    CREATE TABLE IF NOT EXISTS crm_products (
      id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
      audience TEXT NOT NULL CHECK(audience IN ('cold','warm','both')),
      tags_json TEXT NOT NULL DEFAULT '[]', url TEXT, price_minor INTEGER,
      currency TEXT, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS crm_recommendation_log (
      id TEXT PRIMARY KEY, contact_id TEXT NOT NULL, product_id TEXT NOT NULL,
      reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'proposed'
        CHECK(status IN ('proposed','offered','declined','accepted')),
      created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS crm_recommendation_contact_idx
      ON crm_recommendation_log(contact_id,created_at);
    """)

def add_fact(db, *, contact_id, kind, value, source, evidence_ref):
    init(db)
    if kind not in ('interest','need','objection','preference','note','opt_out'):
        raise ValueError('unsupported memory kind')
    if not all((value.strip(),source.strip(),evidence_ref.strip())):
        raise ValueError('value, source and evidence required')
    with db:
        db.execute("""INSERT OR IGNORE INTO crm_memory_facts
          (id,contact_id,kind,value,source,evidence_ref,created_at)
          VALUES(?,?,?,?,?,?,?)""",
          (uuid4().hex,contact_id,kind,value.strip(),source.strip(),evidence_ref.strip(),now()))

def upsert_product(db, *, product_id, name, description, audience, tags, url=None,
                   price_minor=None, currency=None, active=True):
    init(db)
    if audience not in ('cold','warm','both') or not name.strip() or not description.strip():
        raise ValueError('invalid product')
    if price_minor is not None and (price_minor < 0 or not currency):
        raise ValueError('price requires currency')
    if not isinstance(tags,list) or any(not isinstance(t,str) for t in tags):
        raise ValueError('tags must be strings')
    with db:
        db.execute("""INSERT INTO crm_products
        (id,name,description,audience,tags_json,url,price_minor,currency,active,created_at)
        VALUES(?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET name=excluded.name,description=excluded.description,
          audience=excluded.audience,tags_json=excluded.tags_json,url=excluded.url,
          price_minor=excluded.price_minor,currency=excluded.currency,active=excluded.active""",
        (product_id,name.strip(),description.strip(),audience,json.dumps(tags,ensure_ascii=False),
         url,price_minor,currency,int(active),now()))

def context(db,contact_id):
    init(db)
    row=db.execute('SELECT id,display_name,lifecycle FROM crm_contacts WHERE id=?',(contact_id,)).fetchone()
    if row is None:
        raise ValueError('contact not found')
    facts=[dict(x) for x in db.execute(
      'SELECT kind,value,source,evidence_ref,created_at FROM crm_memory_facts WHERE contact_id=? ORDER BY created_at DESC LIMIT 60',
      (contact_id,))]
    paid=[dict(x) for x in db.execute("""
      SELECT o.description,o.currency,o.amount_minor,p.confirmed_at
      FROM crm_payments p JOIN crm_orders o ON o.id=p.order_id
      WHERE o.contact_id=? ORDER BY p.confirmed_at DESC LIMIT 15""",(contact_id,))]
    offers=[dict(x) for x in db.execute("""
      SELECT product_id,status,created_at FROM crm_recommendation_log
      WHERE contact_id=? ORDER BY created_at DESC LIMIT 30""",(contact_id,))]
    return {'contact':dict(row),'facts':facts,'verified_purchases':paid,
            'previous_recommendations':offers,
            'marketing_opt_out':any(x['kind']=='opt_out' for x in facts)}

def recommend(db,contact_id,limit=5):
    c=context(db,contact_id)
    if c['marketing_opt_out']:
        return {'context':c,'recommendations':[],'reason':'opted_out'}
    segment=('warm' if c['contact']['lifecycle']=='warm' or
             any(f['kind']=='interest' and f['value']=='warm_group_member' for f in c['facts'])
             else 'cold')
    products=[dict(r) for r in db.execute(
      'SELECT * FROM crm_products WHERE active=1 AND audience IN (?,?)',
      (segment,'both'))]
    # Exact tag matching only against explicitly evidenced needs/interests.
    evidence={f['value'].casefold().strip() for f in c['facts']
              if f['kind'] in ('interest','need')}
    previous={r['product_id'] for r in c['previous_recommendations']
              if r['status'] in ('offered','declined','accepted')}
    candidates=[]
    for p in products:
        if p['id'] in previous:
            continue
        tags=json.loads(p['tags_json'])
        matches=[t for t in tags if t.casefold().strip() in evidence]
        # Do not suggest a product without documented relevance.
        if not matches:
            continue
        candidates.append({'product_id':p['id'],'name':p['name'],
          'description':p['description'],'url':p['url'],'price_minor':p['price_minor'],
          'currency':p['currency'],'matched_evidence':matches,'score':len(matches)})
    candidates.sort(key=lambda p:(-p['score'],p['name']))
    return {'context':c,'recommendations':candidates[:limit],
            'reason':'evidence_matched' if candidates else 'insufficient_evidence_or_catalog'}

def log_recommendation(db,contact_id,product_id,reason,status='proposed'):
    init(db)
    if status not in ('proposed','offered','declined','accepted'):
        raise ValueError('invalid status')
    with db:
        db.execute('INSERT INTO crm_recommendation_log VALUES(?,?,?,?,?,?)',
          (uuid4().hex,contact_id,product_id,reason,status,now()))
