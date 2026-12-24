import os
import sys
import logging
from sqlalchemy import text

# Ensure backend directory is in sys.path for direct CLI invocations
_backend_dir = os.path.dirname(os.path.abspath(__file__))
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

logger = logging.getLogger("pos-migrations")

# Comprehensive Auto-migrations for existing/old SQLite database files (fallback list)
MIGRATIONS = [
    # Table: store_config
    ("store_config", "csob_terminal_enabled", "BOOLEAN DEFAULT 0"),
    ("store_config", "csob_terminal_ip", "VARCHAR DEFAULT ''"),
    ("store_config", "csob_terminal_port", "INTEGER DEFAULT 8888"),
    ("store_config", "csob_terminal_id", "VARCHAR DEFAULT ''"),
    ("store_config", "cashier_pin", "VARCHAR"),
    ("store_config", "admin_pin", "VARCHAR"),
    ("store_config", "auto_lock_minutes", "INTEGER DEFAULT 15"),
    ("store_config", "direct_hardware_print", "BOOLEAN DEFAULT 1"),
    ("store_config", "id_provozovny", "VARCHAR DEFAULT ''"),
    ("store_config", "id_pokl", "VARCHAR DEFAULT ''"),
    ("store_config", "eet_enabled", "BOOLEAN DEFAULT 0"),
    ("store_config", "eet_cert_path", "VARCHAR DEFAULT ''"),
    ("store_config", "eet_cert_password", "VARCHAR DEFAULT ''"),
    ("store_config", "eet_environment", "VARCHAR DEFAULT 'playground'"),
    ("store_config", "eet_mode", "INTEGER DEFAULT 0"),
    ("store_config", "printer_interface", "VARCHAR DEFAULT 'USB'"),
    ("store_config", "printer_address", "VARCHAR DEFAULT '/dev/usb/lp0'"),
    ("store_config", "printer_paper_width", "VARCHAR DEFAULT '80'"),
    ("store_config", "receipt_font_size", "VARCHAR DEFAULT 'compact'"),
    # Table: sales
    ("sales", "cart_discount_percent", "FLOAT DEFAULT 0"),
    ("sales", "split_details", "VARCHAR DEFAULT ''"),
    ("sales", "eic_popl", "VARCHAR DEFAULT ''"),
    ("sales", "id_provozovny", "VARCHAR DEFAULT ''"),
    ("sales", "id_pokl", "VARCHAR DEFAULT ''"),
    ("sales", "is_sent_to_eet", "BOOLEAN DEFAULT 1"),
    ("sales", "eet_retry_count", "INTEGER DEFAULT 0"),
    ("sales", "is_refund", "BOOLEAN DEFAULT 0"),
    ("sales", "original_receipt_number", "VARCHAR DEFAULT ''"),
    ("sales", "refund_reason", "VARCHAR DEFAULT ''"),
    ("sales", "refund_status", "VARCHAR DEFAULT 'NONE'"),
    ("sales", "refunded_amount", "FLOAT DEFAULT 0"),
    # Table: sale_items
    ("sale_items", "discount_percent", "FLOAT DEFAULT 0"),
    ("sale_items", "quantity", "FLOAT DEFAULT 1.0"),
    # Table: catalog_presets
    ("catalog_presets", "is_open_price", "BOOLEAN DEFAULT 0"),
    ("catalog_presets", "color", "VARCHAR DEFAULT '#3b82f6'"),
    ("catalog_presets", "sort_order", "INTEGER DEFAULT 0"),
    # Table: presets
    ("presets", "stock_quantity", "FLOAT DEFAULT 0.0"),
    ("presets", "track_stock", "BOOLEAN DEFAULT 0"),
    ("presets", "min_stock_alert", "FLOAT DEFAULT 5.0"),
    ("presets", "barcode", "VARCHAR DEFAULT ''"),
    ("presets", "cost_price", "FLOAT DEFAULT 0.0"),
    ("presets", "unit", "VARCHAR DEFAULT 'ks'"),
    ("presets", "is_weighted", "BOOLEAN DEFAULT 0"),
    ("presets", "margin_coefficient", "FLOAT DEFAULT NULL"),
    # Table: categories
    ("categories", "natural_loss_norm", "FLOAT DEFAULT 0.0"),
    # Table: store_config
    ("store_config", "bank_account_iban", "VARCHAR DEFAULT 'CZ6508000000001234567890'"),
    ("store_config", "default_language", "VARCHAR DEFAULT 'cs'"),
    ("store_config", "enable_b2b_invoicing", "BOOLEAN DEFAULT 0"),
    ("store_config", "inventory_enabled", "BOOLEAN DEFAULT 0"),
    ("store_config", "pohoda_export_enabled", "BOOLEAN DEFAULT 0"),
    ("store_config", "price_check_enabled", "BOOLEAN DEFAULT 0"),
    ("store_config", "weighted_items_enabled", "BOOLEAN DEFAULT 0"),
    ("store_config", "receipt_show_barcode", "BOOLEAN DEFAULT 1"),
    ("store_config", "receipt_line_dots_a", "INTEGER DEFAULT 28"),
    ("store_config", "receipt_line_dots_b", "INTEGER DEFAULT 21"),
    ("store_config", "receipt_separator_dots", "INTEGER DEFAULT NULL"),
    ("store_config", "receipt_item_text_size", "VARCHAR DEFAULT 'normal'"),
    ("store_config", "default_margin_coefficient", "FLOAT DEFAULT 1.30"),
    # Table: cash_movements
    ("cash_movements", "shift_id", "VARCHAR DEFAULT ''"),
    ("cash_movements", "reason", "VARCHAR DEFAULT ''"),
    # Table: shift_sessions
    ("shift_sessions", "discrepancy", "FLOAT DEFAULT 0.0"),
    ("shift_sessions", "z_seq", "INTEGER DEFAULT 1"),
    # Table: stock_movements
    ("stock_movements", "unit_cost", "FLOAT DEFAULT 0.0"),
    ("stock_movements", "supplier_ico", "VARCHAR DEFAULT ''"),
    ("stock_movements", "supplier_name", "VARCHAR DEFAULT ''"),
    ("stock_movements", "document_ref", "VARCHAR DEFAULT ''"),
    ("stock_movements", "note", "VARCHAR DEFAULT ''"),
    # Table: sales B2B fields
    ("sales", "is_invoice", "BOOLEAN DEFAULT 0"),
    ("sales", "invoice_number", "VARCHAR DEFAULT ''"),
    ("sales", "customer_ico", "VARCHAR DEFAULT ''"),
    ("sales", "customer_dic", "VARCHAR DEFAULT ''"),
    ("sales", "customer_name", "VARCHAR DEFAULT ''"),
    ("sales", "customer_address", "VARCHAR DEFAULT ''"),
    # Table: store_config cloud staging
    ("store_config", "cloud_staging_enabled", "BOOLEAN DEFAULT 0"),
    ("store_config", "cloud_staging_url", "VARCHAR DEFAULT ''"),
    ("store_config", "cloud_staging_token", "VARCHAR DEFAULT ''"),
    ("store_config", "cloud_staging_last_sync", "VARCHAR DEFAULT ''"),
    ("store_config", "cloud_staging_last_status", "VARCHAR DEFAULT ''"),
    ("store_config", "cloud_staging_last_count", "INTEGER DEFAULT 0"),
    ("store_config", "receipt_line_columns", "INTEGER DEFAULT 42"),
]

FLOAT_COLUMN_MIGRATIONS = [
    ("sale_items", "quantity", 1.0),
    ("presets", "stock_quantity", 0.0),
    ("presets", "min_stock_alert", 5.0),
]


def _get_column_sql_def(col) -> str:
    """Derive SQLite column type and default clause from SQLAlchemy Column object."""
    type_name = type(col.type).__name__.upper()
    if "INT" in type_name:
        sql_type = "INTEGER"
        default = " DEFAULT 0"
        if col.default is not None and hasattr(col.default, "arg") and isinstance(col.default.arg, (int, float)):
            default = f" DEFAULT {int(col.default.arg)}"
        return f"{sql_type}{default}"
    elif "BOOL" in type_name:
        sql_type = "BOOLEAN"
        val = 0
        if col.default is not None and hasattr(col.default, "arg"):
            val = 1 if col.default.arg else 0
        return f"{sql_type} DEFAULT {val}"
    elif any(k in type_name for k in ("NUMERIC", "DECIMAL")):
        sql_type = "DECIMAL(10,2)"
        default = " DEFAULT 0.00"
        if col.default is not None and hasattr(col.default, "arg") and isinstance(col.default.arg, (int, float)):
            default = f" DEFAULT {col.default.arg}"
        return f"{sql_type}{default}"
    elif "FLOAT" in type_name:
        sql_type = "FLOAT"
        default = " DEFAULT 0.0"
        if col.default is not None and hasattr(col.default, "arg") and isinstance(col.default.arg, (int, float)):
            default = f" DEFAULT {col.default.arg}"
        return f"{sql_type}{default}"
    elif any(k in type_name for k in ("DATETIME", "DATE", "TIME")):
        return "DATETIME"
    elif any(k in type_name for k in ("JSON", "TEXT")):
        return "TEXT"
    else:
        sql_type = "VARCHAR"
        default = " DEFAULT ''"
        if col.default is not None and hasattr(col.default, "arg") and isinstance(col.default.arg, str):
            escaped = col.default.arg.replace("'", "''")
            default = f" DEFAULT '{escaped}'"
        return f"{sql_type}{default}"


# Per-table DDL with DECIMAL(10,2) for all monetary columns.
# quantity_delta / quantity / stock_quantity / min_stock_alert remain FLOAT.
_MONETARY_TABLE_DDL = {
    "sales": """\
        CREATE TABLE sales (
            id VARCHAR NOT NULL PRIMARY KEY,
            receipt_number VARCHAR NOT NULL,
            timestamp DATETIME NOT NULL,
            total_amount DECIMAL(10,2) NOT NULL,
            cart_discount_percent DECIMAL(10,2) DEFAULT 0.0,
            payment_method VARCHAR NOT NULL,
            split_details TEXT,
            tendered_amount DECIMAL(10,2) DEFAULT 0.0,
            change_due DECIMAL(10,2) DEFAULT 0.0,
            tax_summary TEXT NOT NULL,
            fik_code VARCHAR,
            bkp_code VARCHAR,
            pkp_code VARCHAR,
            eet_status VARCHAR DEFAULT 'EVD_OK',
            eic_popl VARCHAR,
            id_provozovny VARCHAR DEFAULT '11',
            id_pokl VARCHAR DEFAULT '1',
            is_sent_to_eet BOOLEAN DEFAULT 1,
            eet_retry_count INTEGER DEFAULT 0,
            is_refund BOOLEAN DEFAULT 0,
            original_receipt_number VARCHAR,
            refund_reason VARCHAR,
            refund_status VARCHAR DEFAULT 'NONE',
            refunded_amount DECIMAL(10,2) DEFAULT 0.0,
            is_invoice BOOLEAN DEFAULT 0 NOT NULL,
            invoice_number VARCHAR,
            customer_ico VARCHAR,
            customer_dic VARCHAR,
            customer_name VARCHAR,
            customer_address VARCHAR
        )""",
    "sale_items": """\
        CREATE TABLE sale_items (
            id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
            sale_id VARCHAR NOT NULL REFERENCES sales(id),
            item_id VARCHAR,
            name VARCHAR NOT NULL,
            price DECIMAL(10,2) NOT NULL,
            quantity FLOAT NOT NULL DEFAULT 1.0,
            vat INTEGER NOT NULL DEFAULT 21,
            discount_percent DECIMAL(10,2) DEFAULT 0.0
        )""",
    "presets": """\
        CREATE TABLE presets (
            id VARCHAR NOT NULL PRIMARY KEY,
            name VARCHAR NOT NULL,
            price DECIMAL(10,2) NOT NULL DEFAULT 0.0,
            category VARCHAR NOT NULL DEFAULT 'custom',
            vat INTEGER DEFAULT 21,
            color VARCHAR,
            is_open_price BOOLEAN DEFAULT 0,
            is_general BOOLEAN DEFAULT 0 NOT NULL,
            position INTEGER DEFAULT 0,
            stock_quantity FLOAT DEFAULT 0.0 NOT NULL,
            track_stock BOOLEAN DEFAULT 0 NOT NULL,
            min_stock_alert FLOAT DEFAULT 5.0 NOT NULL,
            barcode VARCHAR,
            icon VARCHAR,
            image_url VARCHAR,
            show_in_presets BOOLEAN DEFAULT 1 NOT NULL,
            cost_price DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            unit VARCHAR DEFAULT 'ks' NOT NULL,
            is_weighted BOOLEAN DEFAULT 0 NOT NULL,
            margin_coefficient FLOAT
        )""",
    "cash_movements": """\
        CREATE TABLE cash_movements (
            id VARCHAR NOT NULL PRIMARY KEY,
            shift_id VARCHAR,
            movement_type VARCHAR NOT NULL,
            amount DECIMAL(10,2) NOT NULL,
            reason VARCHAR,
            created_at DATETIME NOT NULL
        )""",
    "shift_sessions": """\
        CREATE TABLE shift_sessions (
            id VARCHAR NOT NULL PRIMARY KEY,
            shift_number INTEGER DEFAULT 1,
            opened_at DATETIME NOT NULL,
            closed_at DATETIME,
            opening_cash DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            expected_cash DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            actual_cash DECIMAL(10,2) DEFAULT 0.0,
            discrepancy DECIMAL(10,2) DEFAULT 0.0,
            is_closed BOOLEAN DEFAULT 0 NOT NULL,
            z_seq INTEGER DEFAULT 1 NOT NULL
        )""",
    "stock_movements": """\
        CREATE TABLE stock_movements (
            id VARCHAR NOT NULL PRIMARY KEY,
            preset_id VARCHAR NOT NULL REFERENCES presets(id) ON DELETE CASCADE,
            movement_type VARCHAR NOT NULL,
            quantity_delta FLOAT NOT NULL,
            unit_cost DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            supplier_ico VARCHAR,
            supplier_name VARCHAR,
            document_ref VARCHAR,
            note VARCHAR,
            timestamp DATETIME NOT NULL
        )""",
    "stock_write_offs": """\
        CREATE TABLE stock_write_offs (
            id VARCHAR NOT NULL PRIMARY KEY,
            protocol_number VARCHAR NOT NULL UNIQUE,
            reason VARCHAR NOT NULL,
            responsible_person VARCHAR,
            note VARCHAR,
            total_cost_value DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            total_retail_value DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            is_tax_deductible BOOLEAN DEFAULT 1 NOT NULL,
            vat_adjustment_required BOOLEAN DEFAULT 0 NOT NULL,
            timestamp DATETIME NOT NULL
        )""",
    "stock_write_off_items": """\
        CREATE TABLE stock_write_off_items (
            id VARCHAR NOT NULL PRIMARY KEY,
            write_off_id VARCHAR NOT NULL REFERENCES stock_write_offs(id) ON DELETE CASCADE,
            preset_id VARCHAR NOT NULL REFERENCES presets(id),
            preset_name VARCHAR NOT NULL,
            quantity FLOAT NOT NULL,
            unit VARCHAR DEFAULT 'ks' NOT NULL,
            unit_cost DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            unit_price DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            vat INTEGER DEFAULT 21 NOT NULL,
            total_cost DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            total_price DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            is_norm_loss BOOLEAN DEFAULT 1 NOT NULL
        )""",
    "inventory_audit_items": """\
        CREATE TABLE inventory_audit_items (
            id VARCHAR NOT NULL PRIMARY KEY,
            audit_id VARCHAR NOT NULL REFERENCES inventory_audits(id) ON DELETE CASCADE,
            preset_id VARCHAR NOT NULL REFERENCES presets(id),
            preset_name VARCHAR NOT NULL,
            system_quantity FLOAT NOT NULL,
            physical_quantity FLOAT NOT NULL,
            difference FLOAT NOT NULL,
            unit VARCHAR DEFAULT 'ks' NOT NULL,
            unit_cost DECIMAL(10,2) DEFAULT 0.0 NOT NULL,
            total_cost_impact DECIMAL(10,2) DEFAULT 0.0 NOT NULL
        )""",
    "deposit_movements": """\
        CREATE TABLE deposit_movements (
            id VARCHAR NOT NULL PRIMARY KEY,
            container_type VARCHAR NOT NULL,
            container_name VARCHAR NOT NULL,
            deposit_value DECIMAL(10,2) DEFAULT 3.0 NOT NULL,
            movement_type VARCHAR NOT NULL,
            quantity_delta FLOAT NOT NULL,
            total_value DECIMAL(10,2) NOT NULL,
            document_ref VARCHAR,
            supplier_ico VARCHAR,
            note VARCHAR,
            timestamp DATETIME NOT NULL
        )""",
}

# (table, monetary_col) — used for the idempotency check only.
_MONETARY_CHECK_COL = {
    "sales": "total_amount",
    "sale_items": "price",
    "presets": "price",
    "cash_movements": "amount",
    "shift_sessions": "opening_cash",
    "stock_movements": "unit_cost",
    "stock_write_offs": "total_cost_value",
    "stock_write_off_items": "unit_cost",
    "inventory_audit_items": "unit_cost",
    "deposit_movements": "deposit_value",
}


def migrate_monetary_columns_to_decimal(db_path: str) -> list[str]:
    """
    Recreate each affected table with DECIMAL(10,2) for all monetary columns.
    Idempotent: skips tables that already report DECIMAL type for the sentinel column.
    Uses PRAGMA foreign_keys = OFF / ON around each recreation.
    Raises on failure — never silently swallows migration errors.
    """
    import sqlite3
    from contextlib import closing

    migrated: list[str] = []

    with closing(sqlite3.connect(db_path)) as conn:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("PRAGMA legacy_alter_table = ON")
        try:
            for table, ddl in _MONETARY_TABLE_DDL.items():
                check_col = _MONETARY_CHECK_COL[table]
                try:
                    rows = conn.execute(
                        f"SELECT type FROM pragma_table_info('{table}') WHERE name = '{check_col}'"
                    ).fetchall()
                except Exception:
                    rows = []

                if not rows:
                    # Table doesn't exist yet — will be created by create_all; skip.
                    logger.debug(f"migrate_monetary: {table} not found, skipping")
                    continue

                current_type = (rows[0][0] or "").upper()
                if "DECIMAL" in current_type:
                    logger.debug(f"migrate_monetary: {table}.{check_col} already DECIMAL, skipping")
                    continue

                logger.info(f"migrate_monetary: recreating {table} ({check_col} is {current_type!r} → DECIMAL(10,2))")
                try:
                    conn.execute("BEGIN")
                    conn.execute(f"ALTER TABLE {table} RENAME TO _{table}_old")
                    conn.execute(ddl)
                    # Copy columns that exist in both old and new schema
                    cols_old = [r[1] for r in conn.execute(f"PRAGMA table_info('_{table}_old')").fetchall()]
                    cols_new = [r[1] for r in conn.execute(f"PRAGMA table_info('{table}')").fetchall()]
                    shared = ", ".join(c for c in cols_new if c in cols_old)
                    conn.execute(f"INSERT INTO {table} ({shared}) SELECT {shared} FROM _{table}_old")
                    conn.execute(f"DROP TABLE _{table}_old")
                    if table == "sales":
                        conn.execute("CREATE INDEX IF NOT EXISTS ix_sales_timestamp ON sales (timestamp);")
                        conn.execute("CREATE INDEX IF NOT EXISTS ix_sales_timestamp_payment_method ON sales (timestamp, payment_method);")
                    conn.execute("COMMIT")
                    migrated.append(table)
                    logger.info(f"migrate_monetary: {table} recreated successfully")
                except Exception as exc:
                    conn.execute("ROLLBACK")
                    logger.error(f"migrate_monetary: failed recreating {table}: {exc}")
                    raise RuntimeError(f"migrate_monetary_columns_to_decimal: {table} failed") from exc
        finally:
            conn.execute("PRAGMA legacy_alter_table = OFF")
            conn.execute("PRAGMA foreign_keys = ON")

    return migrated


def repair_broken_sales_foreign_keys(db_path: str) -> list[str]:
    """Repair child tables whose FK was rewritten to '_sales_old' by older SQLite migrations.

    SQLite 3.26+ rewrites foreign keys during ALTER TABLE ... RENAME TO unless
    PRAGMA legacy_alter_table = ON is set. This idempotently recreates any affected
    eet_audit_logs table so its sale_id foreign key points back to sales(id).
    """
    import sqlite3
    from contextlib import closing

    if not db_path or db_path == ":memory:" or not os.path.exists(db_path):
        return []

    repaired: list[str] = []
    with closing(sqlite3.connect(db_path, isolation_level=None)) as conn:
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='eet_audit_logs'"
        ).fetchone()
        if not row or not row[0] or "_sales_old" not in row[0].lower():
            return []

        logger.warning("repair_broken_sales_foreign_keys: rebuilding eet_audit_logs (broken FK to _sales_old)")
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("PRAGMA legacy_alter_table = ON")
        try:
            conn.execute("BEGIN")
            conn.execute("ALTER TABLE eet_audit_logs RENAME TO _eet_audit_logs_repair_old")
            conn.execute(
                """
                CREATE TABLE eet_audit_logs (
                    id INTEGER NOT NULL,
                    sale_id VARCHAR NOT NULL,
                    timestamp DATETIME NOT NULL,
                    action VARCHAR NOT NULL,
                    status VARCHAR NOT NULL,
                    bkp VARCHAR,
                    fik VARCHAR,
                    request_hash VARCHAR,
                    error_message VARCHAR,
                    PRIMARY KEY (id),
                    FOREIGN KEY(sale_id) REFERENCES sales (id)
                )
                """
            )
            cols_old = [r[1] for r in conn.execute("PRAGMA table_info('_eet_audit_logs_repair_old')").fetchall()]
            cols_new = [r[1] for r in conn.execute("PRAGMA table_info('eet_audit_logs')").fetchall()]
            shared = ", ".join(c for c in cols_new if c in cols_old)
            conn.execute(
                f"INSERT INTO eet_audit_logs ({shared}) SELECT {shared} FROM _eet_audit_logs_repair_old"
            )
            conn.execute("DROP TABLE _eet_audit_logs_repair_old")
            conn.execute("COMMIT")
            repaired.append("eet_audit_logs")
            logger.info("repair_broken_sales_foreign_keys: eet_audit_logs FK restored to sales(id)")
        except Exception as exc:
            conn.execute("ROLLBACK")
            logger.error(f"repair_broken_sales_foreign_keys: failed rebuilding eet_audit_logs: {exc}")
            raise RuntimeError("repair_broken_sales_foreign_keys: eet_audit_logs failed") from exc
        finally:
            conn.execute("PRAGMA legacy_alter_table = OFF")
            conn.execute("PRAGMA foreign_keys = ON")

    return repaired


def run_schema_migrations(engine=None):
    """
    Check for database schema changes and execute SQLite migrations.
    1. Base.metadata.create_all to create any newly introduced tables.
    2. Dynamic reflection comparing Base.metadata.tables columns to SQLite PRAGMA table_info.
    3. Executes ALTER TABLE ADD COLUMN for any missing columns in existing tables.
    4. Executes legacy MIGRATIONS list for backward compatibility.
    """
    if engine is None:
        from database import engine as default_engine
        engine = default_engine

    from database import Base
    import models  # noqa: F401 - ensure all models are registered in Base.metadata

    # 1. Create any brand new tables
    Base.metadata.create_all(bind=engine)

    # 1b. Migrate monetary columns to DECIMAL(10,2) via table recreation (idempotent)
    db_url = str(engine.url)
    if db_url.startswith("sqlite:///"):
        db_path = db_url[len("sqlite:///"):]
        try:
            recreated = migrate_monetary_columns_to_decimal(db_path)
            if recreated:
                logger.info(f"Monetary DECIMAL migration: recreated tables: {', '.join(recreated)}")
            repaired = repair_broken_sales_foreign_keys(db_path)
            if repaired:
                logger.info(f"Foreign key repair: rebuilt tables: {', '.join(repaired)}")
        except Exception as e:
            logger.error(f"Monetary DECIMAL migration failed: {e}")
            raise

    added_columns = []

    with engine.connect() as conn:
        # Fetch all existing tables in SQLite
        tables_res = conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()
        existing_tables = {row[0] for row in tables_res}

        table_info_cache = {}

        def _get_table_info(t_name: str):
            if t_name not in table_info_cache:
                table_info_cache[t_name] = conn.execute(text(f"PRAGMA table_info('{t_name}')")).fetchall()
            return table_info_cache[t_name]

        # 2. Dynamic reflection against Base.metadata
        for table_name, table in Base.metadata.tables.items():
            if table_name not in existing_tables:
                continue

            pragma_res = _get_table_info(table_name)
            existing_col_names = {row[1] for row in pragma_res}

            for col in table.columns:
                if col.name not in existing_col_names:
                    col_def = _get_column_sql_def(col)
                    try:
                        conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col.name} {col_def}"))
                        conn.commit()
                        table_info_cache.pop(table_name, None)
                        added_columns.append(f"{table_name}.{col.name}")
                        logger.info(f"Auto-migrated {table_name}: added missing column {col.name} ({col_def})")
                        existing_col_names.add(col.name)
                    except Exception as e:
                        logger.warning(f"Could not add column {table_name}.{col.name}: {e}")

        # 3. Fallback explicit migrations list (uses cached table info)
        for table, col, col_type in MIGRATIONS:
            if table in existing_tables:
                pragma_res = _get_table_info(table)
                existing_cols = {row[1] for row in pragma_res}
                if col not in existing_cols:
                    try:
                        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}"))
                        conn.commit()
                        table_info_cache.pop(table, None)
                        added_columns.append(f"{table}.{col}")
                        existing_cols.add(col)
                        logger.info(f"Applied legacy migration {table}.{col} ({col_type})")
                    except Exception:
                        pass

        # 4. Safely migrate existing INTEGER columns to FLOAT without data loss
        for table, col, default_val in FLOAT_COLUMN_MIGRATIONS:
            if table in existing_tables:
                try:
                    pragma_res = _get_table_info(table)
                    col_info = next((row for row in pragma_res if row[1] == col), None)
                    if col_info:
                        current_type = (col_info[2] or "").upper()
                        if "FLOAT" not in current_type and "REAL" not in current_type:
                            temp_col = f"{col}_new_float"
                            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {temp_col} FLOAT DEFAULT {default_val}"))
                            conn.execute(text(f"UPDATE {table} SET {temp_col} = CAST({col} AS FLOAT)"))
                            conn.execute(text(f"ALTER TABLE {table} DROP COLUMN {col}"))
                            conn.execute(text(f"ALTER TABLE {table} RENAME COLUMN {temp_col} TO {col}"))
                            conn.commit()
                            table_info_cache.pop(table, None)
                            added_columns.append(f"{table}.{col}->FLOAT")
                            logger.info(f"Auto-migrated {table}.{col}: converted {current_type} to FLOAT")
                except Exception as e:
                    logger.warning(f"Could not migrate column {table}.{col} to FLOAT: {e}")

        # 5. Ensure stock_movements has ON DELETE CASCADE on preset_id foreign key
        if "stock_movements" in existing_tables:
            try:
                fks = conn.execute(text("PRAGMA foreign_key_list('stock_movements')")).fetchall()
                has_cascade = any(row[2] == "presets" and (row[6] or "").upper() == "CASCADE" for row in fks)
                if not has_cascade:
                    conn.execute(text("PRAGMA foreign_keys=OFF;"))
                    conn.execute(text("""
                        CREATE TABLE stock_movements_new (
                            id VARCHAR NOT NULL PRIMARY KEY,
                            preset_id VARCHAR NOT NULL REFERENCES presets(id) ON DELETE CASCADE,
                            movement_type VARCHAR NOT NULL,
                            quantity_delta FLOAT NOT NULL,
                            unit_cost FLOAT NOT NULL,
                            supplier_ico VARCHAR,
                            supplier_name VARCHAR,
                            document_ref VARCHAR,
                            note VARCHAR,
                            timestamp DATETIME NOT NULL
                        );
                    """))
                    conn.execute(text("""
                        INSERT INTO stock_movements_new (id, preset_id, movement_type, quantity_delta, unit_cost, supplier_ico, supplier_name, document_ref, note, timestamp)
                        SELECT id, preset_id, movement_type, quantity_delta, unit_cost, supplier_ico, supplier_name, document_ref, note, timestamp FROM stock_movements;
                    """))
                    conn.execute(text("DROP TABLE stock_movements;"))
                    conn.execute(text("ALTER TABLE stock_movements_new RENAME TO stock_movements;"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_stock_movements_preset_id ON stock_movements (preset_id);"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_stock_movements_movement_type ON stock_movements (movement_type);"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_stock_movements_supplier_ico ON stock_movements (supplier_ico);"))
                    conn.execute(text("CREATE INDEX IF NOT EXISTS ix_stock_movements_timestamp ON stock_movements (timestamp);"))
                    conn.execute(text("PRAGMA foreign_keys=ON;"))
                    conn.commit()
                    added_columns.append("stock_movements->ON_DELETE_CASCADE")
                    logger.info("Migrated stock_movements: added ON DELETE CASCADE to foreign key")
            except Exception as e:
                logger.warning(f"Could not migrate stock_movements foreign key: {e}")

        # 6. Ensure covering index on sales.timestamp (DB-L1)
        if "sales" in existing_tables:
            try:
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_sales_timestamp ON sales (timestamp);"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_sales_timestamp_payment_method ON sales (timestamp, payment_method);"))
                conn.commit()
                logger.info("Ensured covering indexes ix_sales_timestamp on sales")
            except Exception as e:
                logger.warning(f"Could not ensure index on sales.timestamp: {e}")

    migrate_pin_settings(engine)
    clear_fabricated_fik(engine)
    normalize_eet_environment(engine)
    clear_placeholder_identity(engine)

    if added_columns:
        logger.info(f"Schema migrations completed: {len(added_columns)} columns added: {', '.join(added_columns)}")
    else:
        logger.info("Database schema is fully up to date (no migrations required).")

    return {"status": "SUCCESS", "added_columns": added_columns}


def migrate_pin_settings(engine) -> int:
    """Normalise PIN settings stored before Batch G (pin_policy_version 0 or NULL).

    The old factory PIN 1234 becomes "no PIN"; plaintext PINs are hashed. The old
    "Change Admin PIN" button saved into cashier_pin, so a chosen cashier PIN is
    copied into an unset admin PIN. A lock stays on only if its PIN was chosen.
    """
    from models import PIN_POLICY_VERSION
    from services.pin_auth import stored_pin_hash

    with engine.connect() as conn:
        has_table = conn.execute(text(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='store_config'"
        )).first()
        if not has_table:
            return 0
        rows = conn.execute(text(
            "SELECT id, cashier_pin, admin_pin FROM store_config "
            "WHERE pin_policy_version IS NULL OR pin_policy_version < :v"
        ), {"v": PIN_POLICY_VERSION}).fetchall()
        for row_id, cashier, admin in rows:
            cashier_hash = stored_pin_hash(cashier)
            admin_hash = stored_pin_hash(admin) or cashier_hash
            conn.execute(text(
                "UPDATE store_config SET cashier_pin = :c, admin_pin = :a, lock_screen_enabled = :lock, "
                "admin_pin_enabled = :admin, pin_policy_version = :v WHERE id = :id"
            ), {
                "c": cashier_hash, "a": admin_hash,
                "lock": cashier_hash is not None, "admin": admin_hash is not None,
                "v": PIN_POLICY_VERSION, "id": row_id,
            })
        conn.commit()
    if rows:
        logger.info(f"PIN settings migrated for {len(rows)} store_config row(s)")
    return len(rows)


def clear_fabricated_fik(engine) -> int:
    """Remove FIKs that older builds made up when EET was unreachable (audit C1).

    EET returns a real FIK only with EVD_OK, so a FIK on an OFFLINE_PENDING or ERROR
    sale is fabricated. Safe to run on every start: EVD_OK rows are never touched.
    """
    with engine.connect() as conn:
        has_table = conn.execute(text(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sales'"
        )).first()
        if not has_table:
            return 0
        cleared = conn.execute(text(
            "UPDATE sales SET fik_code = NULL "
            "WHERE fik_code IS NOT NULL AND eet_status IN ('OFFLINE_PENDING', 'ERROR')"
        )).rowcount
        conn.commit()
    if cleared:
        logger.info(f"Cleared fabricated FIK on {cleared} sale(s)")
    return cleared


def normalize_eet_environment(engine) -> int:
    """Audit H6, decision 4: any stored environment other than playground or production
    becomes playground. Older builds already sent those stores to the playground."""
    with engine.connect() as conn:
        has_table = conn.execute(text(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='store_config'"
        )).first()
        if not has_table:
            return 0
        changed = conn.execute(text(
            "UPDATE store_config SET eet_environment = 'playground' "
            "WHERE eet_environment IS NULL OR eet_environment NOT IN ('playground', 'production')"
        )).rowcount
        conn.commit()
    if changed:
        logger.warning(f"EET environment set to playground on {changed} store_config row(s) with an unknown value")
    return changed


def clear_placeholder_identity(engine) -> int:
    """Audit M7: older builds stored IČO 12345678 and DIČ CZ12345678 as defaults. That IČO fails
    its own check digit, so neither value is ever real. id_provozovny 11 and id_pokl 1 stay:
    they can be real."""
    with engine.connect() as conn:
        has_table = conn.execute(text(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='store_config'"
        )).first()
        if not has_table:
            return 0
        changed = conn.execute(text("UPDATE store_config SET ico = '' WHERE ico = '12345678'")).rowcount
        changed += conn.execute(text("UPDATE store_config SET dic = '' WHERE dic = 'CZ12345678'")).rowcount
        conn.commit()
    if changed:
        logger.warning(f"Cleared {changed} placeholder IČO/DIČ value(s) in store_config")
    return changed


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    print("========================================================")
    print("  Checking database schema & applying migrations...")
    print("========================================================")
    try:
        res = run_schema_migrations()
        if res["added_columns"]:
            print(f"[OK] Migrated {len(res['added_columns'])} missing columns: {', '.join(res['added_columns'])}")
        else:
            print("[OK] Database schema is up to date.")
        print("========================================================")
        sys.exit(0)
    except Exception as exc:
        print(f"[ERROR] Migration failed: {exc}", file=sys.stderr)
        sys.exit(1)
