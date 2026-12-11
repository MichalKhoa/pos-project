import os
import sys
import logging

# Ensure stdout and stderr exist in PyInstaller windowless (console=False) mode
if getattr(sys, "stdout", None) is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if getattr(sys, "stderr", None) is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# Load environment variables from .env if present
def _load_env_file():
    for path in [os.path.join(os.path.dirname(__file__), ".env"), os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")]:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#") and "=" in line:
                        k, v = line.split("=", 1)
                        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

_load_env_file()

from fastapi import FastAPI, Request, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from database import engine, Base, run_wal_checkpoint
from migrations import run_schema_migrations
from routers import sales, printer, display, payments, eet, catalog, updater, config, qr, system, cash, stock, reports
from routers import help as help_router

from paths import LOGS_DIR, get_dist_dir, IS_FROZEN, APP_DIR
from logging.handlers import RotatingFileHandler

# Configure rotating file logging (20MB x 30 files retention = 600MB history)
logs_dir = LOGS_DIR
log_file = os.path.join(logs_dir, "pos_backend.log")

file_handler = RotatingFileHandler(log_file, maxBytes=20 * 1024 * 1024, backupCount=30, encoding="utf-8")
file_handler.setFormatter(logging.Formatter("[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s"))

logging.basicConfig(level=logging.INFO, handlers=[file_handler, logging.StreamHandler()])
logger = logging.getLogger("pos-backend")

# Run schema migrations once at startup
run_schema_migrations(engine)

from contextlib import asynccontextmanager
import threading
import time

_shutdown_event = threading.Event()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Startup SQLite integrity quick check (non-blocking background worker)
    def _bg_integrity_check():
        from database import check_db_integrity
        try:
            if check_db_integrity():
                logger.info("SQLite database PRAGMA quick_check: OK")
            else:
                logger.critical("SQLite database PRAGMA quick_check FAILED!")
        except Exception as e:
            logger.warning(f"Integrity check background worker error: {e}")

    threading.Thread(target=_bg_integrity_check, daemon=True, name="pos-db-integrity").start()

    # Auto-resolve Windows printer config in background (non-blocking)
    if os.name == 'nt':
        def _bg_printer_resolve():
            try:
                from database import SessionLocal
                from models import StoreConfigModel
                from services.printer_discovery import detect_connected_printers
                with SessionLocal() as db:
                    cfg = db.query(StoreConfigModel).first()
                    if cfg and (not cfg.printer_address or cfg.printer_address.startswith("/dev/")):
                        devs = detect_connected_printers()
                        connected_devs = [d for d in devs if d.get("status") == "CONNECTED" and d.get("interface") == "WIN32"]
                        target_dev = next((d for d in connected_devs if d.get("is_default")), None) or (connected_devs[0] if connected_devs else None)
                        if target_dev:
                            cfg.printer_interface = "WIN32"
                            cfg.printer_address = target_dev["address"]
                            db.commit()
                            logger.info(f"Auto-configured Windows POS printer in database: {target_dev['address']}")
            except Exception as e:
                logger.warning(f"Could not auto-configure Windows printer in database: {e}")

        threading.Thread(target=_bg_printer_resolve, daemon=True, name="pos-printer-resolve").start()

    # Help bot log: drop questions older than 90 days (rows marked 'gap' stay)
    try:
        from database import SessionLocal
        from routers.help import purge_old_questions
        with SessionLocal() as db:
            purged = purge_old_questions(db)
        if purged:
            logger.info(f"Help log: purged {purged} old questions")
    except Exception as e:
        logger.warning(f"Help log purge failed: {e}")

    # 2. Periodic WAL Checkpoint daemon (every 15 minutes, checks shutdown event)
    def _wal_checkpoint_loop():
        while not _shutdown_event.is_set():
            if _shutdown_event.wait(timeout=900):
                break
            try:
                run_wal_checkpoint()
            except Exception as e:
                logger.warning(f"Error in WAL checkpoint loop: {e}")

    wal_thread = threading.Thread(target=_wal_checkpoint_loop, daemon=True)
    wal_thread.start()

    # 3. Hourly Automated Database Backup daemon (every 60 minutes)
    def _hourly_backup_loop():
        from services.backup_service import create_database_backup
        while not _shutdown_event.is_set():
            if _shutdown_event.wait(timeout=3600):
                break
            try:
                create_database_backup(upload_to_cloud=True)
            except Exception as e:
                logger.warning(f"Error in hourly database backup daemon: {e}")

    backup_thread = threading.Thread(target=_hourly_backup_loop, daemon=True)
    backup_thread.start()

    try:
        from services.email_payment_listener import start_email_listener_from_env
        start_email_listener_from_env()
    except Exception as e:
        logger.warning(f"Failed to start bank email listener: {e}")

    try:
        from services.eet_resend_daemon import start_eet_resend_daemon
        start_eet_resend_daemon()
    except Exception as e:
        logger.warning(f"Failed to start EET resend daemon: {e}")

    # 4. In-memory cache prewarm daemon
    def _prewarm_cache_worker():
        # Defer prewarming by 2 seconds to let initial frontend requests (status, config, sales) execute instantly
        if _shutdown_event.wait(2.0):
            return

        from database import SessionLocal
        from models import CategoryModel, PresetModel
        from routers.sales import get_daily_sales_stats
        from services.hardware_profile import get_hardware_profile
        from datetime import datetime

        db = SessionLocal()
        try:
            profile = get_hardware_profile()
            logger.info(f"Starting in-memory cache prewarm (Tier {profile.tier}, {profile.prewarm_months} months)...")

            # 1. Warm SQLite buffers for catalog
            _ = db.query(CategoryModel).all()
            _ = db.query(PresetModel).all()

            # 2. Warm sales daily stats for recent profile.prewarm_months
            now = datetime.now()
            for i in range(max(1, profile.prewarm_months)):
                y = now.year
                m = now.month - i
                while m <= 0:
                    m += 12
                    y -= 1
                month_str = f"{y:04d}-{m:02d}"
                try:
                    get_daily_sales_stats(month=month_str, db=db)
                except Exception as ex:
                    logger.debug(f"Prewarm stats for {month_str} encountered: {ex}")

            logger.info(f"Cache prewarm completed successfully for {profile.prewarm_months} months.")
        except Exception as e:
            logger.warning(f"Error during backend cache prewarm: {e}")
        finally:
            db.close()

    prewarm_thread = threading.Thread(target=_prewarm_cache_worker, daemon=True, name="pos-prewarm-worker")
    prewarm_thread.start()

    # 5. Remote staging queue pull daemon (boot sync + 15 min loop)
    def _remote_staging_sync_worker():
        from database import SessionLocal
        from services.remote_staging_sync import remote_staging_sync_service

        # Initial delay of 5 seconds after boot
        if _shutdown_event.wait(5.0):
            return

        while not _shutdown_event.is_set():
            db = SessionLocal()
            try:
                remote_staging_sync_service.sync_pending_batches(db)
            except Exception as e:
                logger.debug(f"Remote staging sync encountered: {e}")
            finally:
                db.close()

            # Periodic interval: 15 minutes (900s)
            if _shutdown_event.wait(900.0):
                break

    staging_thread = threading.Thread(target=_remote_staging_sync_worker, daemon=True, name="pos-staging-sync-worker")
    staging_thread.start()

    yield

    # Graceful shutdown sequence
    logger.info("VoltFlow POS Backend shutting down gracefully...")
    _shutdown_event.set()
    try:
        run_wal_checkpoint()
    except Exception:
        pass
    logger.info("Shutdown WAL checkpoint and cleanup completed.")


app = FastAPI(
    title="VoltFlow POS Backend API",
    description="Python FastAPI backend for POS register sales database, ESC/POS hardware printing, customer LCD display, and Czech EET 2.0 / QR payment verification.",
    version="1.0.0",
    lifespan=lifespan
)

# Enable secure CORS for React frontend (Vite & LAN network clients)
cors_kwargs = {
    "allow_credentials": True,
    "allow_methods": ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    "allow_headers": ["Content-Type", "Authorization", "X-API-Key", "X-Admin-Override", "X-Admin-PIN", "X-Idempotency-Key"],
}

allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "").strip()
if allowed_origins_env and allowed_origins_env != "*":
    cors_kwargs["allow_origins"] = [o.strip() for o in allowed_origins_env.split(",") if o.strip()]
else:
    cors_kwargs["allow_origin_regex"] = r"^(https?://(localhost|127\.0\.0\.1|tauri\.localhost|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})(:\d+)?|tauri://localhost)$"

app.add_middleware(CORSMiddleware, **cors_kwargs)


# Include API Routers
app.include_router(sales.router)
app.include_router(catalog.router)
app.include_router(config.router)
app.include_router(eet.router)
app.include_router(printer.router)
app.include_router(display.router)
app.include_router(payments.router)
app.include_router(updater.router)
app.include_router(qr.router)
app.include_router(system.router)
app.include_router(cash.router)
app.include_router(stock.router)
app.include_router(reports.router)
app.include_router(help_router.router)


# Single-Process Production Serving: Serve compiled React dist/ static assets dynamically
import mimetypes
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")

from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

dist_dir = get_dist_dir()
assets_dir = os.path.join(dist_dir, "assets")

# Ensure assets dir exists so mount does not fail
os.makedirs(assets_dir, exist_ok=True)
app.mount("/assets", StaticFiles(directory=assets_dir), name="static_assets")

@app.get("/api/v1/status")
@app.get("/api/status")
def status_check():
    from services.hardware_profile import get_hardware_profile
    profile = get_hardware_profile()
    return {
        "status": "ONLINE",
        "app": "VoltFlow POS Python FastAPI Backend",
        "docs_url": "/docs",
        "version": "1.0.0",
        "hardware_tier": profile.tier,
        "ram_gb": profile.ram_gb,
        "sqlite_cache_size": profile.sqlite_cache_size,
        "mmap_size": profile.mmap_size
    }

@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str):
    # Allow API endpoints to pass through if unhandled
    if full_path.startswith("api/") or full_path.startswith("docs") or full_path.startswith("openapi.json"):
        raise HTTPException(status_code=404, detail="API endpoint not found")
        
    abs_dist = os.path.abspath(dist_dir)
    file_path = os.path.abspath(os.path.join(dist_dir, full_path))

    # Path traversal protection: ensure requested file is strictly inside dist_dir
    try:
        if os.path.commonpath([abs_dist, file_path]) != abs_dist:
            raise HTTPException(status_code=403, detail="Access denied")
    except ValueError:
        raise HTTPException(status_code=403, detail="Access denied")

    if full_path and os.path.exists(file_path) and os.path.isfile(file_path):
        media_type, _ = mimetypes.guess_type(file_path)
        return FileResponse(file_path, media_type=media_type)

    index_file = os.path.join(dist_dir, "index.html")
    if os.path.exists(index_file):
        headers = {
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
        return FileResponse(index_file, media_type="text/html", headers=headers)

    return {
        "status": "ONLINE",
        "app": "VoltFlow POS Python FastAPI Backend",
        "docs_url": "/docs",
        "version": "1.0.0",
        "notice": "Frontend build (dist/index.html) missing. Run 'npm run build' to generate static UI."
    }


if __name__ == "__main__":
    import os
    import uvicorn
    default_host = "127.0.0.1" if IS_FROZEN else "0.0.0.0"
    host = os.getenv("HOST", default_host)
    port = int(os.getenv("PORT", 8000))
    is_dev = os.getenv("ENV", "production").lower() == "development"
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    
    kwargs = {
        "host": host,
        "port": port,
        "reload": is_dev,
    }
    if is_dev and not IS_FROZEN:
        kwargs["reload_dirs"] = [
            os.path.join(backend_dir, "routers"),
            os.path.join(backend_dir, "services")
        ]
        kwargs["reload_includes"] = ["main.py", "database.py", "models.py"]
        
    if IS_FROZEN:
        kwargs["reload"] = False
        uvicorn.run(app, **kwargs)
    else:
        uvicorn.run("main:app", **kwargs)

