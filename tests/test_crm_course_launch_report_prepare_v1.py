import unittest,sqlite3
from unittest.mock import patch,Mock
from crm_launch_builder_v1 import save
from crm_launch_report_prepare_v1 import prepare

class PrepareReportsTests(unittest.TestCase):
    def test_optional_and_revision(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute("CREATE TABLE crm_course_catalog_v1(course_key,product_id)")
        db.execute("INSERT INTO crm_course_catalog_v1 VALUES('c','p')")
        db.commit()
        graph={'nodes':[{'id':'c','kind':'course','config':{'course_key':'c'}}],'edges':[]}
        r=save(db,'Course',graph)
        p=Mock(return_value={'feedback_form':'f'})
        q=Mock()
        pub=Mock()
        self.assertEqual(prepare(db,r['id'],1,confirm=True,provisioner=p)['status'],'NOT_REQUIRED')
        p.assert_not_called()
        graph['nodes'][0]['config'].update(feedback_mode='form',feedback_questions='Ваш відгук')
        save(db,'Course',graph,r['id'],1)
        with self.assertRaises(ValueError): prepare(db,r['id'],1,confirm=True)
        with patch.dict('os.environ',{'CRM_GOOGLE_FORMS_ENABLED':'1'}):
            self.assertEqual(prepare(db,r['id'],2,confirm=True,provisioner=p,configurer=q,publisher=pub)['status'],'PREPARED')
        p.assert_called_once_with(db,'c','Course',confirm=True,homework=False,feedback=True)
        pub.assert_called_once_with(db,'c','feedback_form',confirm=True)
        q.assert_called_once_with(db,'c','feedback_form',[{'title':'Ваш відгук','required':True}],confirm=True)
