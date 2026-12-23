"""Read-only deployment inventory. Never starts workers or contacts Telegram."""
import json
import os
import sqlite3
from pathlib import Path

FLAGS = (
    'CRM_COURSE_WORKER_ENABLED', 'CRM_CLIENT_SEND_ENABLED',
    'CRM_COURSE_AUTO_OUTBOX_ENABLED', 'CRM_COURSE_INVITES_ENABLED',
    'CRM_COURSE_AUTO_PUBLISH_ENABLED', 'CRM_COURSE_COHORT_PUBLISH_ENABLED',
    'CRM_COURSE_POSTCOURSE_ENABLED', 'CRM_COURSE_AI_ENABLED',
    'CRM_COURSE_EXTERNAL_AI_AUTHORIZED', 'CRM_COURSE_POSTCOURSE_AUTO_STAGE_ENABLED',
)

def inventory(path, tables):
    path = Path(path).resolve()
    if not path.is_file():
        return {'exists': False}
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    try:
        db.execute('PRAGMA query_only=ON')
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {'exists': True, 'tables': {
            name: db.execute('SELECT COUNT(*) FROM "' + name + '"').fetchone()[0]
            if name in names else None for name in tables
        }}
    finally:
        db.close()

def main():
    from routes.crm_api_v1 import _crm_db_path
    root = Path(__file__).resolve().parent
    print(json.dumps({
        'mode': 'READ_ONLY_INVENTORY',
        'flags': {k: os.getenv(k) == '1' for k in FLAGS},
        'bot_token_present': bool(os.getenv('CLIENT_TELEGRAM_BOT_TOKEN', '').strip()),
        'allowed_chat_count': len({x.strip() for x in os.getenv('CRM_CLIENT_ALLOWED_CHAT_IDS', '').split(',') if x.strip()}),
        'crm': inventory(_crm_db_path(), (
            'crm_products', 'crm_orders', 'crm_payments', 'crm_telegram_bindings',
            'crm_course_catalog_v1', 'crm_course_cohorts_v1',
            'crm_course_enrollments_v1', 'crm_course_delivery_v1',
            'crm_course_materials_v1', 'crm_course_postcourse_routes_v1',
            'crm_marketing_campaign_drafts_v3',
        )),
        'content': inventory(root / 'data' / 'content.db', ('course_projects', 'course_lessons')),
    }, indent=2))

if __name__ == '__main__':
    main()
