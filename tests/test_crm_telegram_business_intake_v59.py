"""Fail-closed Telegram Business CRM intake tests. No live Telegram or CRM DB."""
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from crm_telegram_intake_v1 import intake_business_update


def event(connection="conn-1", sender=123, chat=123):
    return {"business_message": {
        "business_connection_id": connection,
        "message_id": 15,
        "chat": {"type": "private", "id": chat},
        "from": {"id": sender, "first_name": "Client"}
    }}


class BusinessIntakeTests(unittest.TestCase):
    def test_disabled_fails_closed(self):
        with patch.dict(os.environ, {"CRM_TELEGRAM_BUSINESS_ENABLED": "0"}):
            self.assertEqual(intake_business_update(event())["reason"], "business_disabled")

    def test_missing_owner_or_allowlist_fails_closed(self):
        with patch.dict(os.environ, {
            "CRM_TELEGRAM_BUSINESS_ENABLED": "1",
            "CRM_TELEGRAM_BUSINESS_OWNER_USER_ID": "",
            "CRM_TELEGRAM_BUSINESS_CONNECTION_IDS": ""
        }):
            self.assertEqual(intake_business_update(event())["reason"], "business_configuration_missing")

    def test_unknown_connection_rejected_without_db(self):
        with patch.dict(os.environ, {
            "CRM_TELEGRAM_BUSINESS_ENABLED": "1",
            "CRM_TELEGRAM_BUSINESS_OWNER_USER_ID": "999",
            "CRM_TELEGRAM_BUSINESS_CONNECTION_IDS": "conn-2"
        }):
            with patch("crm_telegram_intake_v1.connect") as connect:
                self.assertEqual(intake_business_update(event())["reason"], "business_connection_not_allowed")
                connect.assert_not_called()

    def test_mismatched_private_chat_sender_rejected(self):
        with patch.dict(os.environ, {
            "CRM_TELEGRAM_BUSINESS_ENABLED": "1",
            "CRM_TELEGRAM_BUSINESS_OWNER_USER_ID": "999",
            "CRM_TELEGRAM_BUSINESS_CONNECTION_IDS": "conn-1"
        }):
            with patch("crm_telegram_intake_v1.connect") as connect:
                self.assertEqual(
                    intake_business_update(event(sender=123, chat=456))["reason"],
                    "business_message_ineligible"
                )
                connect.assert_not_called()

    def test_owner_message_rejected_without_db(self):
        with patch.dict(os.environ, {
            "CRM_TELEGRAM_BUSINESS_ENABLED": "1",
            "CRM_TELEGRAM_BUSINESS_OWNER_USER_ID": "999",
            "CRM_TELEGRAM_BUSINESS_CONNECTION_IDS": "conn-1"
        }):
            with patch("crm_telegram_intake_v1.connect") as connect:
                self.assertEqual(intake_business_update(event(sender=999))["reason"], "business_message_ineligible")
                connect.assert_not_called()

    def test_allowed_message_namespaced_and_no_send(self):
        with patch.dict(os.environ, {
            "CRM_TELEGRAM_BUSINESS_ENABLED": "1",
            "CRM_TELEGRAM_BUSINESS_OWNER_USER_ID": "999",
            "CRM_TELEGRAM_BUSINESS_CONNECTION_IDS": "conn-1"
        }):
            db = MagicMock()

            with patch(
                "crm_telegram_intake_v1.excluded_ids",
                return_value=set()
            ), patch(
                "crm_telegram_intake_v1.connect",
                return_value=db
            ), patch(
                "crm_telegram_intake_v1.ingest_lead",
                return_value="cid-1"
            ) as ingest, patch(
                "crm_telegram_business_message_storage_v1.store_business_message",
                return_value="created"
            ) as storage:

                result = intake_business_update(
                    event(),
                    db_path=":memory:"
                )

                self.assertTrue(result["handled"])
                self.assertEqual(result["contact_id"], "cid-1")
                self.assertEqual(
                    ingest.call_args.kwargs["platform"],
                    "telegram_business:conn-1"
                )
                self.assertEqual(
                    ingest.call_args.kwargs["external_id"],
                    "123"
                )

                storage.assert_called_once()
                self.assertEqual(result["platform"], "telegram_business")
                db.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
