import unittest
import sqlite3
from contextlib import closing
from unittest.mock import patch
from crm_launch_handoff_v1 import issue,redeem

class HandoffTest(unittest.TestCase):
    def test_one_time_identity(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript("""CREATE TABLE crm_contacts(id PRIMARY KEY);
            INSERT INTO crm_contacts VALUES('c');
            CREATE TABLE crm_identities(platform,external_id,contact_id,PRIMARY KEY(platform,external_id));
            INSERT INTO crm_identities VALUES('instagram','123','c');
            CREATE TABLE crm_deleted_identity_blocks(platform,external_id);
            CREATE TABLE crm_telegram_bindings(contact_id,destination_kind,chat_id,business_connection_id,confirmed_by,evidence,confirmed_at,PRIMARY KEY(destination_kind,chat_id,business_connection_id));
            """)
            token=issue(db,'c',confirm=True)
            with patch('crm_course_delivery_v1.plan_contact_orders'):
                self.assertEqual(redeem(db,token,'456',1,verified=True),'LINKED')
                self.assertEqual(redeem(db,token,'456',1,verified=True),'DUPLICATE')
                self.assertEqual(redeem(db,token,'789',2,verified=True),'INVALID')
            self.assertEqual(db.execute("SELECT contact_id FROM crm_identities WHERE platform='telegram_bot'").fetchone(),('c',))
