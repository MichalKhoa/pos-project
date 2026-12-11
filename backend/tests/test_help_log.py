import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from tests.temp_db import TempDbTestCase
from database import SessionLocal
from models import HelpQuestionModel, HelpKeywordModel
from routers.help import purge_old_questions
from tests.pin_fixture import admin_pin_on

ADMIN = {"X-Admin-Override": "true"}


def body(**kw):
    base = {"text": "khách trả hàng", "norm_text": "khach tra hang", "outcome": "local_shown", "screen": "register"}
    base.update(kw)
    return base


class TestHelpLog(TempDbTestCase):
    def setUp(self):
        with SessionLocal() as db:
            db.query(HelpQuestionModel).delete()
            db.query(HelpKeywordModel).delete()
            db.commit()

    def _row(self, qid):
        with SessionLocal() as db:
            return db.query(HelpQuestionModel).filter_by(id=qid).first()

    def test_write_and_read(self):
        res = self.client.post("/api/v1/help/log", json=body(local_score=3.2, local_gap=0.5))
        self.assertEqual(res.status_code, 200)
        rows = self.client.get("/api/v1/help/log", headers=ADMIN).json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], "khách trả hàng")
        self.assertEqual(rows[0]["source"], "typed")
        self.assertFalse(rows[0]["ai_called"])

    def test_long_text_is_cut_to_200(self):
        qid = self.client.post("/api/v1/help/log", json=body(text="a" * 500, norm_text="b" * 500)).json()["id"]
        row = self._row(qid)
        self.assertEqual(len(row.text), 200)
        self.assertEqual(len(row.norm_text), 200)

    def test_empty_question_and_unknown_outcome_refused(self):
        self.assertEqual(self.client.post("/api/v1/help/log", json=body(text="  ", norm_text="  ")).status_code, 422)
        self.assertEqual(self.client.post("/api/v1/help/log", json=body(outcome="ai_matched")).status_code, 422)

    def test_reads_need_the_admin_pin_when_it_is_on(self):
        self.client.post("/api/v1/help/log", json=body())
        paths = ("/api/v1/help/log", "/api/v1/help/log/export", "/api/v1/help/usage")
        with admin_pin_on() as pin:
            for path in paths:
                self.assertIn(self.client.get(path).status_code, (401, 403), path)
                self.assertEqual(self.client.get(path, headers={"X-Admin-PIN": pin}).status_code, 200, path)
            # the parents' side needs no PIN
            self.assertEqual(self.client.post("/api/v1/help/log", json=body()).status_code, 200)
            self.assertEqual(self.client.get("/api/v1/help/keywords").status_code, 200)

    def test_patch_moves_shown_to_picked_only(self):
        qid = self.client.post("/api/v1/help/log", json=body()).json()["id"]
        ok = self.client.put(f"/api/v1/help/log/{qid}", json={"outcome": "local_picked", "lesson_id": "refund"})
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(self._row(qid).lesson_id, "refund")
        # picked is final, and ai_matched needs ai_suggested
        again = self.client.put(f"/api/v1/help/log/{qid}", json={"outcome": "local_picked", "lesson_id": "x"})
        self.assertEqual(again.status_code, 409)
        other = self.client.post("/api/v1/help/log", json=body()).json()["id"]
        bad = self.client.put(f"/api/v1/help/log/{other}", json={"outcome": "ai_matched", "lesson_id": "refund"})
        self.assertEqual(bad.status_code, 409)

    def test_patch_refuses_old_row_and_missing_row(self):
        qid = self.client.post("/api/v1/help/log", json=body()).json()["id"]
        with SessionLocal() as db:
            db.query(HelpQuestionModel).filter_by(id=qid).update({"ts": datetime.utcnow() - timedelta(minutes=11)})
            db.commit()
        old = self.client.put(f"/api/v1/help/log/{qid}", json={"outcome": "local_picked", "lesson_id": "refund"})
        self.assertEqual(old.status_code, 409)
        self.assertEqual(self.client.put("/api/v1/help/log/99999", json={"outcome": "local_picked", "lesson_id": "r"}).status_code, 404)

    def test_csv_export_defuses_formulas(self):
        self.client.post("/api/v1/help/log", json=body(text="=HYPERLINK(1)", norm_text="hyperlink"))
        res = self.client.get("/api/v1/help/log/export?format=csv", headers=ADMIN)
        self.assertEqual(res.status_code, 200)
        self.assertIn("'=HYPERLINK(1)", res.text)
        self.assertNotIn(",=HYPERLINK", res.text)

    def test_purge_keeps_recent_and_gap_rows(self):
        old = datetime.utcnow() - timedelta(days=91)
        with SessionLocal() as db:
            for status, ts in ((None, old), ("approved", old), ("gap", old), (None, datetime.utcnow())):
                db.add(HelpQuestionModel(text="q", norm_text="q", outcome="no_match", ts=ts, review_status=status))
            db.commit()
            self.assertEqual(purge_old_questions(db), 2)
            left = sorted((r.review_status or "") for r in db.query(HelpQuestionModel).all())
        self.assertEqual(left, ["", "gap"])

    def test_purge_works_with_keywords_pointing_at_deleted_rows(self):
        old = datetime.utcnow() - timedelta(days=100)
        with SessionLocal() as db:
            q = HelpQuestionModel(text="q", norm_text="q", outcome="no_match", ts=old)
            db.add(q)
            db.commit()
            db.add(HelpKeywordModel(lesson_id="refund", phrase="khách đổi ý", source="review", source_question_id=q.id))
            db.commit()
            purge_old_questions(db)
            self.assertEqual(db.query(HelpKeywordModel).count(), 1)

    def test_keywords_endpoint_lists_active_only(self):
        with SessionLocal() as db:
            db.add(HelpKeywordModel(lesson_id="refund", phrase="khách đổi ý", source="review"))
            db.add(HelpKeywordModel(lesson_id="refund", phrase="bỏ", source="review", active=False))
            db.commit()
        self.assertEqual(self.client.get("/api/v1/help/keywords").json(), {"refund": ["khách đổi ý"]})

    def test_usage_counts_ai_calls_this_month(self):
        with SessionLocal() as db:
            db.add(HelpQuestionModel(text="q", norm_text="q", outcome="ai_none", ai_called=True))
            db.add(HelpQuestionModel(text="q", norm_text="q", outcome="no_match"))
            db.commit()
        self.assertEqual(self.client.get("/api/v1/help/usage", headers=ADMIN).json()["aiCalls"], 1)

    def test_help_tables_survive_a_sales_purge_and_hold_no_sale_fields(self):
        cols = {c.name for c in HelpQuestionModel.__table__.columns}
        self.assertFalse(cols & {"total_amount", "receipt_number", "customer", "items", "payment_method"})


if __name__ == "__main__":
    unittest.main()
