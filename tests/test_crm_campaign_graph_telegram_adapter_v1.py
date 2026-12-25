import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from crm_campaign_graph_telegram_adapter_v1 import accept_telegram_update


class TelegramAdapterTests(unittest.TestCase):
    def setUp(self):
        self.update = {
            "update_id": 100,
            "message": {
                "message_id": 3,
                "chat": {"id": 42, "type": "private"},
                "from": {"id": 42, "is_bot": False},
                "text": "Interested"
            }
        }

    def call(self, update=None, received="secret", configured="secret"):
        return accept_telegram_update(
            lambda: None, self.update if update is None else update,
            received_secret=received, configured_secret=configured
        )

    def test_rejects_missing_or_invalid_secret(self):
        for received, configured in [("", "secret"), ("wrong", "secret"), ("secret", "")]:
            with self.assertRaises(PermissionError):
                self.call(received=received, configured=configured)

    def test_verified_private_message_calls_bridge(self):
        with patch("crm_campaign_graph_telegram_adapter_v1.accept_verified_inbound",
                   return_value={"advanced": 1}) as bridge:
            result = self.call()
            self.assertEqual(result["advanced"], 1)
            bridge.assert_called_once_with(
                unittest.mock.ANY, channel="telegram", provider_sender_id="42",
                provider_event_id="telegram:100", verified_by_adapter=True, message_text="Interested"
            )

    def test_group_and_bot_messages_ignored(self):
        for change in ("group", "bot", "mismatch"):
            update = {**self.update, "message": {
                **self.update["message"],
                "chat": dict(self.update["message"]["chat"]),
                "from": dict(self.update["message"]["from"])
            }}
            if change == "group":
                update["message"]["chat"]["type"] = "group"
            elif change == "bot":
                update["message"]["from"]["is_bot"] = True
            else:
                update["message"]["from"]["id"] = 55
            with patch("crm_campaign_graph_telegram_adapter_v1.accept_verified_inbound") as bridge:
                self.assertEqual(self.call(update)["advanced"], 0)
                bridge.assert_not_called()

    def test_missing_update_id_rejected(self):
        with self.assertRaises(ValueError):
            self.call({"message": self.update["message"]})

    def test_non_message_ignored(self):
        self.assertEqual(self.call({"update_id": 100, "callback_query": {}})["advanced"], 0)


if __name__ == "__main__":
    unittest.main()
