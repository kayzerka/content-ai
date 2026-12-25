import unittest
from datetime import datetime
from crm_course_reminders_v1 import due_today

class ReminderTimingTests(unittest.TestCase):
    def test_local_day(self):
        due='2026-12-25T09:00:00+02:00'
        self.assertFalse(due_today(due,'18:00','Europe/Kyiv',datetime.fromisoformat('2026-12-25T15:59:00+00:00')))
        self.assertTrue(due_today(due,'18:00','Europe/Kyiv',datetime.fromisoformat('2026-12-25T16:00:00+00:00')))
        self.assertFalse(due_today(due,'18:00','Europe/Kyiv',datetime.fromisoformat('2026-12-26T16:00:00+00:00')))
