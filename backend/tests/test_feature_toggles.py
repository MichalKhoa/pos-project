import os
import sys
import unittest
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from main import app
from database import SessionLocal, init_db_schema
from models import StoreConfigModel

FLAGS = {
    "pohodaExportEnabled": "pohoda_export_enabled",
    "priceCheckEnabled": "price_check_enabled",
    "weightedItemsEnabled": "weighted_items_enabled",
}


class TestFeatureToggles(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        init_db_schema()
        self.db = SessionLocal()
        cfg = self.db.query(StoreConfigModel).first()
        if not cfg:
            cfg = StoreConfigModel()
            self.db.add(cfg)
            self.db.commit()
        self._prev = {col: getattr(cfg, col) for col in FLAGS.values()}

    def tearDown(self):
        self.db.expire_all()
        cfg = self.db.query(StoreConfigModel).first()
        for col, value in self._prev.items():
            setattr(cfg, col, value)
        self.db.commit()
        self.db.close()

    def test_flags_default_off_and_persist(self):
        for key, col in FLAGS.items():
            with self.subTest(flag=key):
                self.assertIs(getattr(StoreConfigModel, col).default.arg, False)
                self.assertEqual(self.client.post("/api/v1/config", json={key: True}).status_code, 200)
                self.assertTrue(self.client.get("/api/v1/config").json()[key])
                self.assertEqual(self.client.post("/api/v1/config", json={key: False}).status_code, 200)
                self.assertFalse(self.client.get("/api/v1/config").json()[key])


if __name__ == "__main__":
    unittest.main()
