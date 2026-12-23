"""Course purchase contracts and payment-gated enrollment. No Telegram sends."""
from datetime import datetime, timezone

def ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_orders_v1 (
        order_id TEXT PRIMARY KEY REFERENCES crm_orders(id),
        course_key TEXT NOT NULL, product_id TEXT NOT NULL,
        mode TEXT NOT NULL CHECK(mode IN ('INDIVIDUAL','COHORT')),
        cohort_id TEXT,
        CHECK((mode='INDIVIDUAL' AND cohort_id IS NULL) OR
              (mode='COHORT' AND cohort_id IS NOT NULL)))""")
    db.execute("""CREATE TABLE IF NOT EXISTS crm_course_enrollments_v1 (
        order_id TEXT PRIMARY KEY REFERENCES crm_course_orders_v1(order_id),
        contact_id TEXT NOT NULL, course_key TEXT NOT NULL,
        mode TEXT NOT NULL, cohort_id TEXT,
        status TEXT NOT NULL DEFAULT 'PENDING_DELIVERY',
        created_at TEXT NOT NULL)""")

def reconcile_order(db, order_id):
    """Caller owns transaction. Only verified payment ledger is authoritative."""
    ensure_schema(db)
    row = db.execute("""SELECT o.contact_id,o.amount_minor,o.currency,
        c.course_key,c.mode,c.cohort_id FROM crm_orders o
        JOIN crm_course_orders_v1 c ON c.order_id=o.id WHERE o.id=?""",
        (order_id,)).fetchone()
    if not row:
        return False
    contact, amount, currency, course, mode, cohort = row
    paid = db.execute("""SELECT COALESCE(SUM(amount_minor),0) FROM crm_payments
        WHERE order_id=? AND currency=?""",(order_id,currency)).fetchone()[0]
    if paid < amount:
        return False
    db.execute("""INSERT OR IGNORE INTO crm_course_enrollments_v1
        (order_id,contact_id,course_key,mode,cohort_id,created_at)
        VALUES(?,?,?,?,?,?)""",
        (order_id,contact,course,mode,cohort,datetime.now(timezone.utc).isoformat()))
    return True

def bind_order(db, *, order_id, product_id, mode, cohort_id=None):
    """Trusted operator/service only. Immutable contract; no access granted here."""
    if mode not in ('INDIVIDUAL','COHORT') or (mode=='COHORT') != bool(cohort_id):
        raise ValueError('invalid delivery format')
    if mode=='INDIVIDUAL' and cohort_id is not None:
        raise ValueError('individual cannot have cohort')
    with db:
        ensure_schema(db)
        mapping = db.execute("""SELECT course_key,individual_enabled,cohort_enabled
            FROM crm_course_catalog_v1 WHERE product_id=?""",(product_id,)).fetchone()
        if not mapping or not mapping[1 if mode=='INDIVIDUAL' else 2]:
            raise ValueError('course format not enabled')
        order = db.execute('SELECT id FROM crm_orders WHERE id=?',(order_id,)).fetchone()
        if not order:
            raise ValueError('unknown order')
        contract=(mapping[0],product_id,mode,cohort_id)
        existing=db.execute("""SELECT course_key,product_id,mode,cohort_id
            FROM crm_course_orders_v1 WHERE order_id=?""",(order_id,)).fetchone()
        if existing and tuple(existing)!=contract:
            raise ValueError('immutable course order')
        db.execute("""INSERT OR IGNORE INTO crm_course_orders_v1
            (order_id,course_key,product_id,mode,cohort_id) VALUES(?,?,?,?,?)""",
            (order_id,*contract))
        return reconcile_order(db,order_id)
