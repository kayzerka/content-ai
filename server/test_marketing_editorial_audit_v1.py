import unittest
from fastapi import HTTPException
from marketing_campaign_planner_v1 import review_requirements, validate_audit

class EditorialAuditTest(unittest.TestCase):
    def setUp(self):
        self.tasks=["Інтригуючі заголовки","М’які продажі"]
        self.strategy={"approach":"Спочатку інтрига, потім пояснення. М’які продажі."}
        self.rows=[{"index":0,"passed":True,"field":"approach","evidence":"Спочатку інтрига","reason":"Є послідовність"},
                   {"index":1,"passed":True,"field":"approach","evidence":"М’які продажі","reason":"Є підхід"}]
    def test_all_requirements(self):
        self.assertEqual(review_requirements({"draft":{"task":"\n".join(self.tasks)}}),self.tasks)
        self.assertEqual(len(validate_audit({"reviews":self.rows},self.tasks,self.strategy)),2)
    def test_missing_requirement_rejected(self):
        with self.assertRaises(HTTPException):
            validate_audit({"reviews":self.rows[:1]},self.tasks,self.strategy)
    def test_duplicate_requirement_rejected(self):
        with self.assertRaises(HTTPException):
            validate_audit({"reviews":[self.rows[0],self.rows[0]]},self.tasks,self.strategy)
    def test_fabricated_evidence_rejected(self):
        self.rows[0]["evidence"]="Вигадана цитата"
        reviewed=validate_audit({"reviews":self.rows},self.tasks,self.strategy)
        self.assertFalse(reviewed[0]["passed"])
        self.assertEqual(reviewed[0]["evidence"],"")
        self.assertTrue(reviewed[1]["passed"])
    def test_wrong_field_is_failed_without_crashing_audit(self):
        self.rows[0]["field"]="unrecognized"
        reviewed=validate_audit({"reviews":self.rows},self.tasks,self.strategy)
        self.assertFalse(reviewed[0]["passed"])
        self.assertEqual(reviewed[0]["requirement"],self.tasks[0])
    def test_exact_evidence_is_preserved(self):
        reviewed=validate_audit({"reviews":self.rows},self.tasks,self.strategy)
        self.assertTrue(all(r["passed"] for r in reviewed))
        self.assertEqual(reviewed[0]["evidence"],"Спочатку інтрига")
    def test_failed_requirement_preserved(self):
        self.rows[0]["passed"]=False
        self.assertFalse(validate_audit({"reviews":self.rows},self.tasks,self.strategy)[0]["passed"])
    def test_non_boolean_rejected(self):
        self.rows[0]["passed"]="true"
        with self.assertRaises(HTTPException):
            validate_audit({"reviews":self.rows},self.tasks,self.strategy)
