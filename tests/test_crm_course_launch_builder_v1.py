import sqlite3
import unittest
from crm_launch_builder_v1 import save, listing

class LaunchDraftTest(unittest.TestCase):
    def test_revision_and_invalid_edge(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        graph={'nodes':[{'id':'a','kind':'course','config':{'days':10}}],'edges':[]}
        first=save(db,'Guide',graph)
        self.assertEqual(listing(db)[0]['graph'],graph)
        second=save(db,'Guide 2',graph,first['id'],1)
        self.assertEqual(second['revision'],2)
        with self.assertRaises(ValueError): save(db,'Stale',graph,first['id'],1)
        with self.assertRaises(ValueError): save(db,'Bad',dict(graph,edges=[{'from':'a','to':'b'}]))
        self.assertEqual(len(listing(db)),1)
