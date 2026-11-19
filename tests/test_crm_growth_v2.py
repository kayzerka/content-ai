import sqlite3
import pytest
from crm_growth_v2 import init_v2,transition,request_review,contact_report

def setup():
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    db.executescript('''CREATE TABLE crm_contacts(id TEXT PRIMARY KEY,display_name TEXT,lifecycle TEXT);
    CREATE TABLE crm_products(id TEXT PRIMARY KEY);
    CREATE TABLE crm_orders(id TEXT PRIMARY KEY,contact_id TEXT,description TEXT,amount_minor INTEGER,currency TEXT,created_at TEXT);
    CREATE TABLE crm_payments(id TEXT PRIMARY KEY,order_id TEXT);''')
    init_v2(db)
    db.execute("INSERT INTO crm_contacts VALUES('c1','Example','warm')")
    db.execute("INSERT INTO crm_growth_plans_v1 VALUES('p1','c1',NULL,'warm','DRAFT','reason','{}','[]','t','t')")
    db.commit();return db

def test_approval_and_idempotency():
    db=setup()
    with db: assert request_review(db,'p1')['status']=='PENDING_APPROVAL'
    with db: assert transition(db,'p1','APPROVE','operator')['status']=='APPROVED'
    with db: assert transition(db,'p1','APPROVE','operator')['idempotent'] is True
    assert db.execute('SELECT COUNT(*) FROM crm_growth_approvals_v2').fetchone()[0]==1
    with pytest.raises(ValueError,match='invalid_plan_transition'):
        with db: transition(db,'p1','REJECT','operator')
    assert contact_report(db,'c1')['customer_sends_from_growth_v2']==0

def test_reject_and_validation():
    db=setup()
    with db: assert transition(db,'p1','REJECT','operator')['status']=='REJECTED'
    with pytest.raises(ValueError,match='operator_id_required'):
        with db: transition(db,'p1','APPROVE','')
