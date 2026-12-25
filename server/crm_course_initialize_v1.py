"""Initialize course catalog and delivery schema without starting any worker."""
import json
from pathlib import Path
from crm_course_catalog_v1 import sync_catalog
from crm_course_delivery_v1 import init_delivery
from crm_course_materials_v1 import init_materials

def initialize(db, content_path):
    if db.in_transaction:
        raise ValueError('independent transaction required')
    count = sync_catalog(db, content_path)
    with db:
        init_delivery(db)
        init_materials(db)
    return {'synced_courses': count, 'courses': [
        dict(zip(('course_key','product_id','name','active','individual_enabled','cohort_enabled'), row))
        for row in db.execute("""SELECT c.course_key,c.product_id,p.name,p.active,
            c.individual_enabled,c.cohort_enabled FROM crm_course_catalog_v1 c
            JOIN crm_products p ON p.id=c.product_id ORDER BY c.course_key""")
    ]}

def main():
    from routes.crm_api_v1 import db_connect
    db = db_connect()
    try:
        print(json.dumps(initialize(db, Path(__file__).resolve().parent / 'data' / 'content.db'),
                         ensure_ascii=False, indent=2))
    finally:
        db.close()

if __name__ == '__main__':
    main()
