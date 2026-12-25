import sqlite3,unittest,tempfile
from pathlib import Path
from contextlib import closing
from crm_launch_builder_v1 import save
from crm_launch_activate_v1 import activate

class ActivateTests(unittest.TestCase):
    def test_registration(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE crm_products(id,active,price_minor,currency);
        INSERT INTO crm_products VALUES('p',1,100,'EUR');
        CREATE TABLE crm_course_catalog_v1(course_key,product_id,individual_enabled);
        INSERT INTO crm_course_catalog_v1 VALUES('c','p',1);""")
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        source=Path(tmp.name)/'content.sqlite'
        with closing(sqlite3.connect(source)) as content:
            content.execute("CREATE TABLE course_lessons(course_key TEXT,lesson_no INTEGER)")
            content.execute("INSERT INTO course_lessons VALUES('c',1)")
            content.commit()
        configs={'trigger':{'channel':'telegram','keyword':'+'},'gift':{'message_text':'gift','url':'https://example.com/g'},'sale':{'product_id':'p','message_text':'offer'},'payment':{'url':'https://example.com/p'},'course':{'course_key':'c','days':2}}
        kinds=list(configs)
        graph={'nodes':[{'id':k,'kind':k,'config':v} for k,v in configs.items()],'edges':[{'from':a,'to':b} for a,b in zip(kinds,kinds[1:])]}
        r=save(db,'Launch',graph)
        with self.assertRaises(PermissionError): activate(db,r['id'],1)
        with self.assertRaisesRegex(ValueError,'welcome material'):
            activate(db,r['id'],1,confirm=True,content_path=source)
        db.execute("CREATE TABLE crm_course_materials_v1(course_key,step,message_text)")
        db.execute("INSERT INTO crm_course_materials_v1 VALUES('c','WELCOME_GIFT','Welcome')")
        db.commit()
        with self.assertRaisesRegex(ValueError,'contiguous lessons'):
            activate(db,r['id'],1,confirm=True,content_path=source)
        with closing(sqlite3.connect(source)) as content:
            content.execute("INSERT INTO course_lessons VALUES('c',2)")
            content.commit()
        for _ in range(2):
            self.assertEqual(activate(db,r['id'],1,confirm=True,content_path=source)['status'],'REGISTERED')
        self.assertEqual(db.execute('SELECT count(*) FROM crm_launch_trigger_v1').fetchone()[0],1)
        self.assertEqual(db.execute('SELECT count(*) FROM crm_launch_lead_v1').fetchone()[0],0)
