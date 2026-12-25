import sqlite3
import unittest
from crm_campaign_graph_sessions_v1 import bind_sent_telegram_message
from crm_telegram_outbox_v1 import init_outbox, create_draft, approve, claim_send, finish_send

class TelegramReceiptTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        init_outbox(self.db)
        self.draft = create_draft(self.db, contact_id="c1", destination_kind="bot",
                                  chat_id="123", message_text="Hello", created_by="operator")
        self.args = dict(campaign_id="campaign", contact_id="c1", channel="telegram",
                         node=dict(id="n1", kind="message", text="Hello"), draft_id=self.draft)

    def tearDown(self):
        self.db.close()

    def sent(self):
        digest = self.db.execute("SELECT message_hash FROM crm_telegram_outbox WHERE id=?", (self.draft,)).fetchone()[0]
        approve(self.db, draft_id=self.draft, operator_id="operator", expected_hash=digest)
        claim_send(self.db, draft_id=self.draft, operator_id="operator")
        finish_send(self.db, draft_id=self.draft, telegram_message_id="456")

    def test_unsent_rejected(self):
        self.assertFalse(bind_sent_telegram_message(self.db, **self.args))

    def test_sent_receipt_consumed_once(self):
        self.sent()
        self.assertTrue(bind_sent_telegram_message(self.db, **self.args))
        self.assertFalse(bind_sent_telegram_message(self.db, **self.args))

    def test_wrong_contact_text_channel_and_attachment(self):
        self.sent()
        for change in (dict(contact_id="c2"), dict(channel="instagram"),
                       dict(node=dict(id="n1", kind="message", text="Other")),
                       dict(node=dict(id="n1", kind="message", text="Hello", attachment="file"))):
            self.assertFalse(bind_sent_telegram_message(self.db, **{**self.args, **change}))
        self.assertTrue(bind_sent_telegram_message(self.db, **self.args))
