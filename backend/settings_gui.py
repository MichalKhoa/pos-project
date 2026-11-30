import os
import sys
import json
import shutil
import subprocess
import urllib.request
import urllib.error
from pathlib import Path

# Ensure backend directory is in sys.path
BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Ensure pywebview is available
try:
    import webview
except ImportError:
    print("Installing pywebview...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pywebview"])
    import webview

# Import DB setup and paths
try:
    from database import SessionLocal, engine
    from models import StoreConfigModel, Base
    from paths import DB_PATH, CERTS_DIR, LOGS_DIR
    Base.metadata.create_all(bind=engine)
except Exception as e:
    print(f"Database initialization warning: {e}")
    SessionLocal = None
    StoreConfigModel = None
    DB_PATH = str(BACKEND_DIR / "data" / "pos_store.db")
    CERTS_DIR = str(BACKEND_DIR / "certs")
    LOGS_DIR = str(BACKEND_DIR / "logs")

ENV_PATH = BACKEND_DIR / ".env"
ENV_EXAMPLE_PATH = BACKEND_DIR / ".env.example"


def read_env_file() -> dict:
    """Read key-values from backend/.env into a dictionary."""
    target = ENV_PATH if ENV_PATH.exists() else ENV_EXAMPLE_PATH
    env_vars = {}
    if target.exists():
        with open(target, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip()
    return env_vars


def write_env_file(env_dict: dict):
    """Write/Update key-values into backend/.env preserving format."""
    lines = []
    existing_keys = set()
    
    if ENV_PATH.exists():
        with open(ENV_PATH, "r", encoding="utf-8") as f:
            for line in f:
                raw_line = line.rstrip("\r\n")
                stripped = raw_line.strip()
                if stripped and not stripped.startswith("#") and "=" in stripped:
                    k, _ = stripped.split("=", 1)
                    k = k.strip()
                    if k in env_dict:
                        lines.append(f"{k}={env_dict[k]}")
                        existing_keys.add(k)
                        continue
                lines.append(raw_line)

    # Append missing keys
    for k, v in env_dict.items():
        if k not in existing_keys:
            lines.append(f"{k}={v}")

    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


class SettingsAPI:
    """JS Bridge exposed to pywebview frontend via window.pywebview.api."""

    def __init__(self):
        self.server_process = None
        self.window = None

    def set_window(self, window):
        self.window = window

    def verify_pin(self, pin: str) -> dict:
        """Admin PIN gate: open when the Admin PIN switch is off, else Admin PIN or environment master key."""
        if not SessionLocal:
            return {"success": True, "message": "No DB lock"}

        from migrations import migrate_pin_settings
        from services.pin_auth import admin_pin_enabled, master_key_matches, verify_pin_column

        # This tool can run before the POS backend has ever migrated the database.
        migrate_pin_settings(engine)
        db = SessionLocal()
        try:
            config = db.query(StoreConfigModel).first()
            if not admin_pin_enabled(config):
                return {"success": True, "message": "Admin PIN switched off"}
            if master_key_matches(pin) or verify_pin_column(pin, config, "admin_pin"):
                return {"success": True}
            return {"success": False, "message": "Invalid PIN code"}
        except Exception as e:
            return {"success": False, "message": str(e)}
        finally:
            db.close()

    def get_settings(self) -> dict:
        """Return merged dictionary of .env and store_config database row."""
        from services.pin_auth import admin_pin_enabled, lock_screen_enabled, pin_is_set
        env_vars = read_env_file()
        db_config = {}

        if SessionLocal and StoreConfigModel:
            db = SessionLocal()
            try:
                config = db.query(StoreConfigModel).first()
                if not config:
                    config = StoreConfigModel()
                    db.add(config)
                    db.commit()
                    db.refresh(config)

                db_config = {
                    "storeName": config.store_name,
                    "street": config.street,
                    "city": config.city,
                    "ico": config.ico,
                    "dic": config.dic,
                    "defaultVat": config.default_vat,
                    "receiptFooter": config.receipt_footer,
                    "bankAccountIban": config.bank_account_iban,
                    "printerInterface": config.printer_interface,
                    "printerAddress": config.printer_address,
                    "printerPaperWidth": config.printer_paper_width,
                    "eetEnabled": bool(config.eet_enabled),
                    "eetEnvironment": config.eet_environment or "playground",
                    "eetCertPath": config.eet_cert_path or "",
                    "idProvozovny": config.id_provozovny or "",
                    "idPokl": config.id_pokl or "",
                    "csobTerminalEnabled": bool(config.csob_terminal_enabled),
                    "csobTerminalIp": config.csob_terminal_ip or "",
                    "csobTerminalPort": config.csob_terminal_port or 8888,
                    "csobTerminalId": config.csob_terminal_id or "",
                    "hasPin": pin_is_set(config.cashier_pin),
                    "hasAdminPin": pin_is_set(config.admin_pin),
                    "lockScreenEnabled": lock_screen_enabled(config),
                    "adminPinEnabled": admin_pin_enabled(config),
                    "autoLockMinutes": config.auto_lock_minutes or 15,
                    "directHardwarePrint": bool(config.direct_hardware_print),
                    "defaultLanguage": config.default_language or "cs",
                    "cartPosition": config.cart_position or "left"
                }
            except Exception as e:
                print(f"Error reading store config DB: {e}")
            finally:
                db.close()

        return {
            "env": env_vars,
            "config": db_config
        }

    def save_settings(self, payload: dict) -> dict:
        """Save updated env vars and DB store config."""
        try:
            env_data = payload.get("env", {})
            config_data = payload.get("config", {})
            recovery_code = None

            # Update store_config SQLite table
            from services.eet_service import EET_ENVIRONMENTS
            if "eetEnvironment" in config_data and config_data["eetEnvironment"] not in EET_ENVIRONMENTS:
                return {"success": False,
                        "message": f"Neznámé prostředí EET: {config_data['eetEnvironment']!r} (playground nebo production)"}
            if config_data and SessionLocal and StoreConfigModel:
                db = SessionLocal()
                try:
                    config = db.query(StoreConfigModel).first()
                    if not config:
                        config = StoreConfigModel()
                        db.add(config)

                    # Audit M1, M7: the same identity rules as PUT /config, checked before anything is stored
                    from services.store_identity import IDENTITY_FIELDS, settings_identity_problem
                    for key in ("ico", "dic", "idProvozovny", "idPokl"):
                        if isinstance(config_data.get(key), str):
                            config_data[key] = config_data[key].strip()
                    problem = settings_identity_problem(config, {k: config_data.get(k) for k in IDENTITY_FIELDS})
                    if problem:
                        db.rollback()
                        return {"success": False, "message": problem[1], "field": problem[0]}

                    if "storeName" in config_data: config.store_name = config_data["storeName"]
                    if "street" in config_data: config.street = config_data["street"]
                    if "city" in config_data: config.city = config_data["city"]
                    if "ico" in config_data: config.ico = config_data["ico"]
                    if "dic" in config_data: config.dic = config_data["dic"]
                    if "defaultVat" in config_data: config.default_vat = int(config_data["defaultVat"])
                    if "receiptFooter" in config_data: config.receipt_footer = config_data["receiptFooter"]
                    if "bankAccountIban" in config_data: config.bank_account_iban = config_data["bankAccountIban"]
                    if "printerInterface" in config_data: config.printer_interface = config_data["printerInterface"]
                    if "printerAddress" in config_data: config.printer_address = config_data["printerAddress"]
                    if "printerPaperWidth" in config_data: config.printer_paper_width = str(config_data["printerPaperWidth"])
                    if "eetEnabled" in config_data: config.eet_enabled = bool(config_data["eetEnabled"])
                    if "eetEnvironment" in config_data: config.eet_environment = config_data["eetEnvironment"]
                    if "eetCertPath" in config_data: config.eet_cert_path = config_data["eetCertPath"]
                    if "idProvozovny" in config_data: config.id_provozovny = config_data["idProvozovny"]
                    if "idPokl" in config_data: config.id_pokl = config_data["idPokl"]
                    if "csobTerminalEnabled" in config_data: config.csob_terminal_enabled = bool(config_data["csobTerminalEnabled"])
                    if "csobTerminalIp" in config_data: config.csob_terminal_ip = config_data["csobTerminalIp"]
                    if "csobTerminalPort" in config_data: config.csob_terminal_port = int(config_data["csobTerminalPort"])
                    if "csobTerminalId" in config_data: config.csob_terminal_id = config_data["csobTerminalId"]
                    if "autoLockMinutes" in config_data: config.auto_lock_minutes = int(config_data["autoLockMinutes"])
                    if "directHardwarePrint" in config_data: config.direct_hardware_print = bool(config_data["directHardwarePrint"])
                    if "defaultLanguage" in config_data: config.default_language = config_data["defaultLanguage"]
                    if "cartPosition" in config_data: config.cart_position = config_data["cartPosition"]

                    # PINs and lock switches follow the same rules as the web settings.
                    from services.pin_auth import apply_security_settings
                    try:
                        recovery_code = apply_security_settings(
                            config,
                            cashier_pin=config_data.get("cashierPin") or None,
                            admin_pin=config_data.get("adminPin") or None,
                            lock_screen=config_data.get("lockScreenEnabled"),
                            admin_switch=config_data.get("adminPinEnabled"),
                        )
                    except ValueError as e:
                        db.rollback()
                        return {"success": False, "message": str(e)}

                    db.commit()
                finally:
                    db.close()

            # .env is written only after the store config passed its checks, so a refused save changes nothing
            if env_data:
                write_env_file(env_data)

            result = {"success": True, "message": "Settings saved successfully"}
            if recovery_code:
                result["recoveryCode"] = recovery_code
            return result
        except Exception as e:
            return {"success": False, "message": str(e)}

    def select_eet_cert_file(self) -> dict:
        """Open native Windows file picker for EET PKCS#12 certificate (.p12/.pfx)."""
        if not self.window:
            return {"success": False, "message": "Window context missing"}

        try:
            result = self.window.create_file_dialog(
                webview.OPEN_DIALOG,
                allow_multiple=False,
                file_types=('EET Certificate Files (*.p12;*.pfx)', 'All files (*.*)')
            )

            if result and len(result) > 0:
                return {"success": True, "file_path": result[0]}
            return {"success": False, "message": "No file selected"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def upload_eet_cert(self, file_path: str, password: str) -> dict:
        """Process, validate and save EET certificate into backend/certs/."""
        if not file_path or not os.path.exists(file_path):
            return {"success": False, "message": "Certifikát nenalezen na zadané cestě."}

        filename = os.path.basename(file_path)
        if not filename.lower().endswith((".p12", ".pfx")):
            return {"success": False, "message": "Soubor musí mít příponu .p12 nebo .pfx"}

        certs_dir = Path(CERTS_DIR)
        certs_dir.mkdir(parents=True, exist_ok=True)

        # Audit H5: a file that fails to load never replaces the active certificate
        from services.eet_service import install_certificate
        try:
            with open(file_path, "rb") as f:
                dest_path, cert_info = install_certificate(f.read(), filename, password, str(certs_dir))
        except Exception as e:
            return {"success": False, "message": f"Chyba při kopírování souboru: {e}"}
        if dest_path is None:
            return {"success": False, "message": "Nepodařilo se načíst certifikát. Zkontrolujte prosím heslo."}

        # Update DB Config
        if SessionLocal and StoreConfigModel:
            db = SessionLocal()
            try:
                config = db.query(StoreConfigModel).first()
                if not config:
                    config = StoreConfigModel()
                    db.add(config)

                config.eet_cert_path = str(dest_path)
                if hasattr(config, 'set_encrypted_cert_password'):
                    config.set_encrypted_cert_password(password)
                else:
                    config.eet_cert_password = password

                db.commit()
            except Exception as e:
                return {"success": False, "message": f"Chyba DB: {e}"}
            finally:
                db.close()

        return {
            "success": True,
            "message": f"Certifikát '{filename}' byl úspěšně nahrán a uložen.",
            "cert_path": str(dest_path),
            "cert_info": cert_info
        }

    def get_server_status(self) -> dict:
        """Fast non-blocking check if FastAPI server is responding on configured port."""
        import socket
        env_vars = read_env_file()
        host = env_vars.get("HOST", "127.0.0.1")
        if host == "0.0.0.0":
            host = "127.0.0.1"
        try:
            port = int(env_vars.get("PORT", "8000"))
        except ValueError:
            port = 8000

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.15)
        try:
            result = sock.connect_ex((host, port))
            sock.close()
            if result == 0:
                return {"online": True, "url": f"http://{host}:{port}"}
        except Exception:
            try:
                sock.close()
            except Exception:
                pass

        return {"online": False, "url": f"http://{host}:{port}"}

    def trigger_backup(self) -> dict:
        """Create a manual timestamped backup of pos_store.db."""
        try:
            db_file = Path(DB_PATH)
            if not db_file.exists():
                for fallback in [PROJECT_ROOT / "pos_store.db", BACKEND_DIR / "pos_store.db"]:
                    if fallback.exists():
                        db_file = fallback
                        break

            if not db_file.exists():
                return {"success": False, "message": f"pos_store.db file not found (checked {DB_PATH})"}

            backups_dir = BACKEND_DIR / "backups"
            backups_dir.mkdir(exist_ok=True)

            from datetime import datetime
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest = backups_dir / f"manual_backup_{timestamp}.db"

            shutil.copy2(db_file, dest)
            return {"success": True, "message": f"Backup created: {dest.name}"}
        except Exception as e:
            return {"success": False, "message": str(e)}

    def get_logs(self) -> dict:
        """Read last 100 lines of app log files."""
        log_files = [
            Path(LOGS_DIR) / "app.log",
            Path(LOGS_DIR) / "backend.log",
            BACKEND_DIR / "logs" / "app.log",
            BACKEND_DIR / "logs" / "backend.log"
        ]

        lines = []
        for log_path in log_files:
            if log_path.exists():
                try:
                    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
                        lines.extend(f.readlines()[-100:])
                except Exception as e:
                    lines.append(f"Error reading {log_path.name}: {e}\n")

        if not lines:
            return {"logs": f"No log files found in {LOGS_DIR} or backend/logs/"}

        return {"logs": "".join(lines)}


def main():
    api = SettingsAPI()
    html_path = BACKEND_DIR / "settings_ui" / "index.html"

    window = webview.create_window(
        title="VoltFlow POS — Backend Settings",
        url=str(html_path.resolve()),
        js_api=api,
        width=1000,
        height=720,
        resizable=True,
        min_size=(800, 600),
        background_color='#0f172a'
    )

    api.set_window(window)
    webview.start(debug=False)


if __name__ == "__main__":
    main()
