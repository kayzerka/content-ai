import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock
import telegram_polling_runtime_v1 as runtime


class PollingRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.app = SimpleNamespace(state=SimpleNamespace())

    @patch.object(runtime.subprocess, "Popen")
    def test_disabled(self, spawn):
        with patch.dict(os.environ, {"CRM_TELEGRAM_LOCAL_POLLING_ENABLED": "0"}):
            runtime.start(self.app)
        spawn.assert_not_called()

    @patch.object(runtime.subprocess, "Popen")
    def test_start_once_and_stop(self, spawn):
        child = spawn.return_value
        child.poll.return_value = None
        with patch.dict(os.environ, {"CRM_TELEGRAM_LOCAL_POLLING_ENABLED": "1"}):
            runtime.start(self.app)
            runtime.start(self.app)
        spawn.assert_called_once()
        self.assertTrue(spawn.call_args.args[0][-1].endswith("telegram_local_polling.py"))
        runtime.shutdown(self.app)
        child.terminate.assert_called_once()
        child.wait.assert_called_once_with(timeout=5)
        self.assertIsNone(self.app.state.telegram_polling_child_v1)

    def test_kill_after_timeout(self):
        child = Mock()
        child.poll.return_value = None
        child.wait.side_effect = [runtime.subprocess.TimeoutExpired("poll", 5), 0]
        self.app.state.telegram_polling_child_v1 = child
        runtime.shutdown(self.app)
        child.kill.assert_called_once()
