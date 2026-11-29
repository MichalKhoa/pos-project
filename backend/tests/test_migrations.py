import unittest
import sys
import os
from sqlalchemy import create_engine, Column, Integer, String, Boolean, Float, text

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from migrations import run_schema_migrations, _get_column_sql_def, clear_fabricated_fik


class TestMigrations(unittest.TestCase):
    def test_get_column_sql_def(self):
        col_int = Column(Integer, default=42)
        self.assertEqual(_get_column_sql_def(col_int), "INTEGER DEFAULT 42")

        col_bool = Column(Boolean, default=True)
        self.assertEqual(_get_column_sql_def(col_bool), "BOOLEAN DEFAULT 1")

        col_float = Column(Float, default=9.99)
        self.assertEqual(_get_column_sql_def(col_float), "FLOAT DEFAULT 9.99")

        col_str = Column(String, default="test")
        self.assertEqual(_get_column_sql_def(col_str), "VARCHAR DEFAULT 'test'")

    def test_run_schema_migrations_dynamic_add_column(self):
        engine = create_engine("sqlite:///:memory:")

        # Create a mock table missing some columns
        with engine.connect() as conn:
            conn.execute(text("CREATE TABLE store_config (id INTEGER PRIMARY KEY, store_name VARCHAR)"))
            conn.commit()

            # Verify initial column count
            res = conn.execute(text("PRAGMA table_info('store_config')")).fetchall()
            initial_cols = [r[1] for r in res]
            self.assertIn("id", initial_cols)
            self.assertIn("store_name", initial_cols)
            self.assertNotIn("cashier_pin", initial_cols)

        # Run migrations against this engine
        res = run_schema_migrations(engine=engine)
        self.assertEqual(res["status"], "SUCCESS")

        # Verify missing columns were dynamically added
        with engine.connect() as conn:
            res = conn.execute(text("PRAGMA table_info('store_config')")).fetchall()
            updated_cols = [r[1] for r in res]
            self.assertIn("cashier_pin", updated_cols)
            self.assertIn("eet_enabled", updated_cols)

        # Second run should be idempotent with no new columns added
        res2 = run_schema_migrations(engine=engine)
        self.assertEqual(res2["status"], "SUCCESS")
        self.assertEqual(len(res2["added_columns"]), 0)

    def test_old_sales_table_gets_cash_rounding_column(self):
        engine = create_engine("sqlite:///:memory:")
        with engine.connect() as conn:
            conn.execute(text("CREATE TABLE sales (id VARCHAR PRIMARY KEY, receipt_number VARCHAR, total_amount NUMERIC)"))
            conn.execute(text("INSERT INTO sales (id, receipt_number, total_amount) VALUES ('old', '2025-000001', 12)"))
            conn.commit()
        run_schema_migrations(engine=engine)
        with engine.connect() as conn:
            cols = [r[1] for r in conn.execute(text("PRAGMA table_info('sales')")).fetchall()]
            self.assertIn("cash_rounding", cols)
            value = conn.execute(text("SELECT cash_rounding FROM sales WHERE id = 'old'")).scalar()
            self.assertIn(value, (0, 0.0))



class TestClearFabricatedFik(unittest.TestCase):
    """Audit C1 clean-up: a FIK on a sale that EET never confirmed was made up by an older build."""

    def test_clears_fik_only_where_eet_did_not_confirm(self):
        engine = create_engine("sqlite:///:memory:")
        with engine.connect() as conn:
            conn.execute(text("CREATE TABLE sales (id VARCHAR PRIMARY KEY, eet_status VARCHAR, fik_code VARCHAR)"))
            conn.execute(text(
                "INSERT INTO sales VALUES ('ok', 'EVD_OK', 'real-fik'), ('off', 'OFFLINE_PENDING', 'fake-1'), "
                "('err', 'ERROR', 'fake-2'), ('dis', 'DISABLED', NULL)"
            ))
            conn.commit()

        self.assertEqual(clear_fabricated_fik(engine), 2)
        self.assertEqual(clear_fabricated_fik(engine), 0)

        with engine.connect() as conn:
            fiks = dict(conn.execute(text("SELECT id, fik_code FROM sales")).fetchall())
        self.assertEqual(fiks, {"ok": "real-fik", "off": None, "err": None, "dis": None})

    def test_no_sales_table(self):
        self.assertEqual(clear_fabricated_fik(create_engine("sqlite:///:memory:")), 0)

    def test_runs_with_schema_migrations(self):
        engine = create_engine("sqlite:///:memory:")
        with engine.connect() as conn:
            conn.execute(text("CREATE TABLE sales (id VARCHAR PRIMARY KEY, receipt_number VARCHAR, total_amount NUMERIC)"))
            conn.commit()
        run_schema_migrations(engine=engine)
        with engine.connect() as conn:
            conn.execute(text("UPDATE sales SET eet_status = 'OFFLINE_PENDING'"))
            conn.execute(text("INSERT INTO sales (id, eet_status, fik_code) VALUES ('off', 'OFFLINE_PENDING', 'fake')"))
            conn.commit()
        run_schema_migrations(engine=engine)
        with engine.connect() as conn:
            self.assertIsNone(conn.execute(text("SELECT fik_code FROM sales WHERE id = 'off'")).scalar())


if __name__ == "__main__":
    unittest.main()
