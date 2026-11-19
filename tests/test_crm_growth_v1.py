import sqlite3
from crm_core_v1 import connect, ingest_lead
from crm_context_memory_v1 import upsert_product, add_fact
from crm_growth_v1 import init_growth, prepare, get_plan


def test_prepare_evidence_and_no_send():
    db=connect(':memory:')
    db.row_factory=sqlite3.Row
    
    cid=ingest_lead(db,platform='test',external_id='1',event_id='event-1',display_name='Tester')
    upsert_product(db,product_id='p1',name='BV Training',description='Training',audience='both',tags=[])
    add_fact(db,contact_id=cid,kind='interest',value='BV Training',source='test',evidence_ref='e1')
    init_growth(db)
    with db: result=prepare(db,cid)
    assert result['product_id']=='p1'
    assert result['auto_send'] is False
    assert get_plan(db,cid)['status']=='DRAFT'
