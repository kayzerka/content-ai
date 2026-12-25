import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from crm_course_catalog_v1 import sync_catalog

class CatalogTest(unittest.TestCase):
    def test_repeat_and_preserve_price(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'content.db'
            with closing(sqlite3.connect(path)) as source, source:
                source.execute('CREATE TABLE course_projects(course_key,title,description)')
                source.execute("INSERT INTO course_projects VALUES ('guide','Guide','Description')")
            with closing(sqlite3.connect(':memory:')) as crm, crm:
                crm.execute('CREATE TABLE crm_products(id TEXT PRIMARY KEY,name,description,audience,tags_json,active,created_at,price_minor)')
                sync_catalog(crm,path)
                crm.execute('UPDATE crm_products SET price_minor=500,active=1')
                sync_catalog(crm,path)
                self.assertEqual(crm.execute('SELECT price_minor,active FROM crm_products').fetchall(),[(500,1)])
                self.assertEqual(crm.execute('SELECT count(*) FROM crm_course_catalog_v1').fetchone()[0],1)
