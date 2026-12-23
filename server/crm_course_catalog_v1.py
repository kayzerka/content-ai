"""Idempotent course catalog projection; new products remain inactive until configured."""
import hashlib
import sqlite3
from pathlib import Path
from datetime import datetime, timezone


def sync_catalog(crm, content_path):
    path = Path(content_path).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    source = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    try:
        courses = source.execute('SELECT course_key,title,description FROM course_projects').fetchall()
    finally:
        source.close()
    with crm:
        crm.execute('''CREATE TABLE IF NOT EXISTS crm_course_catalog_v1 (
            course_key TEXT PRIMARY KEY, product_id TEXT NOT NULL UNIQUE,
            individual_enabled INTEGER NOT NULL DEFAULT 0,
            cohort_enabled INTEGER NOT NULL DEFAULT 0)''')
        for key, title, description in courses:
            row = crm.execute('SELECT product_id FROM crm_course_catalog_v1 WHERE course_key=?', (key,)).fetchone()
            if row:
                product = row[0]
            else:
                product = 'course_' + hashlib.sha256(key.encode()).hexdigest()
                if crm.execute('SELECT 1 FROM crm_products WHERE id=?', (product,)).fetchone():
                    raise ValueError('Unmapped product collision: ' + product)
                crm.execute('INSERT INTO crm_course_catalog_v1(course_key,product_id) VALUES (?,?)', (key,product))
            crm.execute('''INSERT INTO crm_products(id,name,description,audience,tags_json,active,created_at)
                VALUES(?,?,?,'both','["course"]',0,?)
                ON CONFLICT(id) DO UPDATE SET name=excluded.name,description=excluded.description''',
                (product,title,description or title,datetime.now(timezone.utc).isoformat()))
    return len(courses)
