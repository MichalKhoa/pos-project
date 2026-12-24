import os
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from database import get_db
from models import StoreConfigModel
from services.eet_service import EET_ENVIRONMENTS
from services.escpos_service import clamp_calibration
from services.store_identity import IDENTITY_FIELDS, settings_identity_problem
from services.pin_auth import (
    admin_pin_enabled, apply_security_settings, client_ip, lock_screen_enabled, master_key_matches,
    new_recovery_code, pin_is_set, recovery_code_hash, recovery_code_matches,
    require_admin_pin, verify_pin_column,
)
from services.rate_limiter import pin_rate_limiter

router = APIRouter(prefix="/api/v1/config", tags=["config"])


class StoreConfigSchema(BaseModel):
    storeName: Optional[str] = None
    storeDisplayName: Optional[str] = None
    street: Optional[str] = None
    city: Optional[str] = None
    ico: Optional[str] = None
    dic: Optional[str] = None
    defaultVat: Optional[int] = None
    receiptFooter: Optional[str] = None
    bankAccountIban: Optional[str] = None
    printerInterface: Optional[str] = None
    printerAddress: Optional[str] = None
    printerPaperWidth: Optional[str] = None
    drawerPin: Optional[int] = None
    idProvozovny: Optional[str] = None
    idPokl: Optional[str] = None
    eetEnabled: Optional[bool] = None
    eetEnvironment: Optional[str] = None
    eetAutoRenew: Optional[bool] = None
    csobTerminalEnabled: Optional[bool] = None
    csobTerminalIp: Optional[str] = None
    csobTerminalPort: Optional[int] = None
    csobTerminalId: Optional[str] = None
    cashierPin: Optional[str] = None
    adminPin: Optional[str] = None
    lockScreenEnabled: Optional[bool] = None
    adminPinEnabled: Optional[bool] = None
    autoLockMinutes: Optional[int] = None
    directHardwarePrint: Optional[bool] = None
    defaultLanguage: Optional[str] = None
    cartPosition: Optional[str] = None
    fontSize: Optional[str] = None
    customerDisplayTitle: Optional[str] = None
    customerDisplayAutoSleep: Optional[bool] = None
    customerDisplayStandbyDelay: Optional[int] = None
    autoPrintReceipt: Optional[bool] = None
    presetGridColumns: Optional[str] = None
    presetDensity: Optional[str] = None
    presetButtonStyle: Optional[str] = None
    showPresetVat: Optional[bool] = None
    enableB2bInvoicing: Optional[bool] = None
    inventoryEnabled: Optional[bool] = None
    pohodaExportEnabled: Optional[bool] = None
    priceCheckEnabled: Optional[bool] = None
    weightedItemsEnabled: Optional[bool] = None
    defaultMarginCoefficient: Optional[float] = None

    # Receipt Customization
    receiptTopMargin: Optional[int] = None
    receiptBottomMargin: Optional[int] = None
    receiptCopies: Optional[int] = None
    receiptFontSize: Optional[str] = None
    receiptLineColumns: Optional[int] = None
    receiptEncoding: Optional[str] = None
    stripDiacritics: Optional[bool] = None
    receiptSeparatorStyle: Optional[str] = None
    receiptSeparatorSpacing: Optional[str] = None
    receiptLineDotsA: Optional[int] = None
    receiptLineDotsB: Optional[int] = None
    receiptSeparatorDots: Optional[int] = None
    receiptItemTextSize: Optional[str] = None
    receiptTitleStyle: Optional[str] = None
    receiptBoldStoreName: Optional[bool] = None
    receiptBoldItemNames: Optional[bool] = None
    receiptBoldPrices: Optional[bool] = None
    receiptBoldTotal: Optional[bool] = None
    receiptBoldFooter: Optional[bool] = None
    receiptShowStoreContact: Optional[bool] = None
    receiptStorePhone: Optional[str] = None
    receiptStoreEmail: Optional[str] = None
    receiptVatPayerStatus: Optional[str] = None
    receiptItemDensity: Optional[str] = None
    receiptShowItemSku: Optional[bool] = None
    receiptShowItemVat: Optional[bool] = None
    receiptShowItemDiscount: Optional[bool] = None
    receiptTaxMatrixStyle: Optional[str] = None
    receiptQrCodeType: Optional[str] = None
    receiptQrCodeUrl: Optional[str] = None
    receiptShowLogo: Optional[bool] = None
    receiptLogoBase64: Optional[str] = None
    receiptCustomHeader: Optional[str] = None
    receiptFooterLines: Optional[str] = None
    receiptShowBranding: Optional[bool] = None
    receiptShowCashier: Optional[bool] = None
    receiptShowBarcode: Optional[bool] = None


@router.get("")
def get_store_config(db: Session = Depends(get_db)):
    config = db.query(StoreConfigModel).first()
    if not config:
        config = StoreConfigModel()
        db.add(config)
        db.commit()
        db.refresh(config)

    return {
        "storeName": config.store_name,
        "storeDisplayName": getattr(config, 'store_display_name', "") or "",
        "street": config.street,
        "city": config.city,
        "ico": config.ico,
        "dic": config.dic,
        "defaultVat": config.default_vat,
        "receiptFooter": config.receipt_footer,
        "bankAccountIban": (config.bank_account_iban or "").strip() if config.bank_account_iban != "CZ6508000000001234567890" else "",
        "printerInterface": config.printer_interface,
        "printerAddress": config.printer_address,
        "printerPaperWidth": config.printer_paper_width,
        "drawerPin": getattr(config, 'drawer_pin', 2) or 2,
        "idProvozovny": config.id_provozovny or "",
        "idPokl": config.id_pokl or "",
        "eetEnabled": config.eet_enabled if config.eet_enabled is not None else False,
        "eetEnvironment": config.eet_environment or "playground",
        "eetAutoRenew": config.eet_auto_renew is not False,
        "csobTerminalEnabled": config.csob_terminal_enabled or False,
        "csobTerminalIp": config.csob_terminal_ip or "",
        "csobTerminalPort": config.csob_terminal_port or 8888,
        "csobTerminalId": config.csob_terminal_id or "",
        "hasPin": pin_is_set(config.cashier_pin),
        "hasAdminPin": pin_is_set(config.admin_pin),
        "lockScreenEnabled": lock_screen_enabled(config),
        "adminPinEnabled": admin_pin_enabled(config),
        "cashierPinLength": config.cashier_pin_length if pin_is_set(config.cashier_pin) else None,
        "adminPinLength": config.admin_pin_length if pin_is_set(config.admin_pin) else None,
        "hasRecoveryCode": bool(config.recovery_code_hash),
        "autoLockMinutes": config.auto_lock_minutes if config.auto_lock_minutes is not None else 15,
        "directHardwarePrint": config.direct_hardware_print if config.direct_hardware_print is not None else True,
        "autoPrintReceipt": getattr(config, 'auto_print_receipt', False) if getattr(config, 'auto_print_receipt', None) is not None else False,
        "presetGridColumns": getattr(config, 'preset_grid_columns', "auto") or "auto",
        "presetDensity": getattr(config, 'preset_density', "standard") or "standard",
        "presetButtonStyle": getattr(config, 'preset_button_style', "tinted") or "tinted",
        "defaultLanguage": config.default_language or "cs",
        "cartPosition": config.cart_position if getattr(config, 'cart_position', None) else "left",
        "customerDisplayTitle": getattr(config, 'customer_display_title', "Vítejte u nás") or "Vítejte u nás",
        "customerDisplayAutoSleep": getattr(config, 'customer_display_auto_sleep', True) if getattr(config, 'customer_display_auto_sleep', None) is not None else True,
        "customerDisplayStandbyDelay": getattr(config, 'customer_display_standby_delay', 10) or 10,
        "showPresetVat": getattr(config, 'show_preset_vat', False) if getattr(config, 'show_preset_vat', None) is not None else False,
        "enableB2bInvoicing": getattr(config, 'enable_b2b_invoicing', False) if getattr(config, 'enable_b2b_invoicing', None) is not None else False,
        "inventoryEnabled": bool(getattr(config, 'inventory_enabled', False)),
        "pohodaExportEnabled": bool(getattr(config, 'pohoda_export_enabled', False)),
        "priceCheckEnabled": bool(getattr(config, 'price_check_enabled', False)),
        "weightedItemsEnabled": bool(getattr(config, 'weighted_items_enabled', False)),
        "defaultMarginCoefficient": getattr(config, 'default_margin_coefficient', 1.30) if getattr(config, 'default_margin_coefficient', None) is not None else 1.30,
        # Receipt Overhaul Fields
        "receiptTopMargin": getattr(config, 'receipt_top_margin', 1) if getattr(config, 'receipt_top_margin', None) is not None else 1,
        "receiptBottomMargin": getattr(config, 'receipt_bottom_margin', 3) if getattr(config, 'receipt_bottom_margin', None) is not None else 3,
        "receiptCopies": getattr(config, 'receipt_copies', 1) if getattr(config, 'receipt_copies', None) is not None else 1,
        "receiptFontSize": getattr(config, 'receipt_font_size', "compact") or "compact",
        "receiptLineColumns": getattr(config, 'receipt_line_columns', 42) or 42,
        "receiptEncoding": getattr(config, 'receipt_encoding', "CP852") or "CP852",
        "stripDiacritics": getattr(config, 'strip_diacritics', False) if getattr(config, 'strip_diacritics', None) is not None else False,
        "receiptSeparatorStyle": getattr(config, 'receipt_separator_style', "dashed") or "dashed",
        "receiptSeparatorSpacing": getattr(config, 'receipt_separator_spacing', "standard") or "standard",
        "receiptLineDotsA": getattr(config, 'receipt_line_dots_a', None) or 28,
        "receiptLineDotsB": getattr(config, 'receipt_line_dots_b', None) or 21,
        "receiptSeparatorDots": getattr(config, 'receipt_separator_dots', None),
        "receiptItemTextSize": getattr(config, 'receipt_item_text_size', "normal") or "normal",
        "receiptTitleStyle": getattr(config, 'receipt_title_style', "banner") or "banner",
        "receiptBoldStoreName": getattr(config, 'receipt_bold_store_name', True) if getattr(config, 'receipt_bold_store_name', None) is not None else True,
        "receiptBoldItemNames": getattr(config, 'receipt_bold_item_names', True) if getattr(config, 'receipt_bold_item_names', None) is not None else True,
        "receiptBoldPrices": getattr(config, 'receipt_bold_prices', True) if getattr(config, 'receipt_bold_prices', None) is not None else True,
        "receiptBoldTotal": getattr(config, 'receipt_bold_total', True) if getattr(config, 'receipt_bold_total', None) is not None else True,
        "receiptBoldFooter": getattr(config, 'receipt_bold_footer', False) if getattr(config, 'receipt_bold_footer', None) is not None else False,
        "receiptShowStoreContact": getattr(config, 'receipt_show_store_contact', True) if getattr(config, 'receipt_show_store_contact', None) is not None else True,
        "receiptStorePhone": getattr(config, 'receipt_store_phone', "") or "",
        "receiptStoreEmail": getattr(config, 'receipt_store_email', "") or "",
        "receiptVatPayerStatus": getattr(config, 'receipt_vat_payer_status', "payer") or "payer",
        "receiptItemDensity": getattr(config, 'receipt_item_density', "standard") or "standard",
        "receiptShowItemSku": getattr(config, 'receipt_show_item_sku', False) if getattr(config, 'receipt_show_item_sku', None) is not None else False,
        "receiptShowItemVat": getattr(config, 'receipt_show_item_vat', True) if getattr(config, 'receipt_show_item_vat', None) is not None else True,
        "receiptShowItemDiscount": getattr(config, 'receipt_show_item_discount', True) if getattr(config, 'receipt_show_item_discount', None) is not None else True,
        "receiptTaxMatrixStyle": getattr(config, 'receipt_tax_matrix_style', "detailed") or "detailed",
        "receiptQrCodeType": getattr(config, 'receipt_qr_code_type', "none") or "none",
        "receiptQrCodeUrl": getattr(config, 'receipt_qr_code_url', "") or "",
        "receiptShowLogo": getattr(config, 'receipt_show_logo', False) if getattr(config, 'receipt_show_logo', None) is not None else False,
        "receiptLogoBase64": getattr(config, 'receipt_logo_base64', "") or "",
        "receiptCustomHeader": getattr(config, 'receipt_custom_header', "") or "",
        "receiptFooterLines": getattr(config, 'receipt_footer_lines', "Děkujeme za váš nákup!\nReklamace možná do 14 dnů s účtenkou.") or "Děkujeme za váš nákup!\nReklamace možná do 14 dnů s účtenkou.",
        "receiptShowBranding": bool(getattr(config, 'receipt_show_branding', False)),
        "receiptShowCashier": bool(getattr(config, 'receipt_show_cashier', False)),
        "receiptShowBarcode": getattr(config, 'receipt_show_barcode', True) if getattr(config, 'receipt_show_barcode', None) is not None else True
    }


@router.post("")
def update_store_config(request: Request, data: StoreConfigSchema, db: Session = Depends(get_db)):
    if data.eetEnvironment is not None and data.eetEnvironment not in EET_ENVIRONMENTS:
        raise HTTPException(status_code=422, detail=f"Neznámé prostředí EET: {data.eetEnvironment!r} (playground nebo production)")
    config = db.query(StoreConfigModel).first()
    if not config:
        config = StoreConfigModel()
        db.add(config)

    # Audit M1, M7: the seller identity is checked before anything is stored
    for key in ("ico", "dic", "idProvozovny", "idPokl"):
        if getattr(data, key) is not None:
            setattr(data, key, getattr(data, key).strip())
    problem = settings_identity_problem(config, {k: getattr(data, k) for k in IDENTITY_FIELDS})
    if problem:
        raise HTTPException(status_code=422, detail={"field": problem[0], "message": problem[1]})

    # Changing a PIN or a lock switch needs the Admin PIN while the Admin PIN switch is on.
    # Other settings stay open (audit item C1 remains open for the rest of the API).
    if any(v is not None for v in (data.cashierPin, data.adminPin, data.lockScreenEnabled, data.adminPinEnabled)):
        require_admin_pin(request, config, request.headers.get("X-Admin-PIN"),
                          "Změna PIN kódu nebo zamykání vyžaduje Admin PIN.")

    if data.storeName is not None: config.store_name = data.storeName
    if data.storeDisplayName is not None: config.store_display_name = data.storeDisplayName.strip()
    if data.street is not None: config.street = data.street
    if data.city is not None: config.city = data.city
    if data.ico is not None: config.ico = data.ico
    if data.dic is not None: config.dic = data.dic
    if data.defaultVat is not None: config.default_vat = data.defaultVat
    if data.receiptFooter is not None: config.receipt_footer = data.receiptFooter
    if data.bankAccountIban is not None: config.bank_account_iban = data.bankAccountIban
    if data.printerInterface is not None: config.printer_interface = data.printerInterface
    if data.printerAddress is not None: config.printer_address = data.printerAddress
    if data.printerPaperWidth is not None: config.printer_paper_width = data.printerPaperWidth
    if data.drawerPin is not None: config.drawer_pin = data.drawerPin
    if data.idProvozovny is not None: config.id_provozovny = data.idProvozovny
    if data.idPokl is not None: config.id_pokl = data.idPokl
    if data.eetEnabled is not None: config.eet_enabled = data.eetEnabled
    if data.eetEnvironment is not None: config.eet_environment = data.eetEnvironment
    if data.eetAutoRenew is not None: config.eet_auto_renew = data.eetAutoRenew
    if data.customerDisplayTitle is not None: config.customer_display_title = data.customerDisplayTitle
    if data.customerDisplayAutoSleep is not None: config.customer_display_auto_sleep = data.customerDisplayAutoSleep
    if data.customerDisplayStandbyDelay is not None: config.customer_display_standby_delay = data.customerDisplayStandbyDelay
    if data.csobTerminalEnabled is not None: config.csob_terminal_enabled = data.csobTerminalEnabled
    if data.csobTerminalIp is not None: config.csob_terminal_ip = data.csobTerminalIp
    if data.csobTerminalPort is not None: config.csob_terminal_port = data.csobTerminalPort
    if data.csobTerminalId is not None: config.csob_terminal_id = data.csobTerminalId
    try:
        recovery_code = apply_security_settings(
            config, data.cashierPin, data.adminPin, data.lockScreenEnabled, data.adminPinEnabled
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if data.autoLockMinutes is not None: config.auto_lock_minutes = data.autoLockMinutes
    if data.directHardwarePrint is not None: config.direct_hardware_print = data.directHardwarePrint
    if data.autoPrintReceipt is not None: config.auto_print_receipt = data.autoPrintReceipt
    if data.presetGridColumns is not None: config.preset_grid_columns = data.presetGridColumns
    if data.presetDensity is not None: config.preset_density = data.presetDensity
    if data.presetButtonStyle is not None: config.preset_button_style = data.presetButtonStyle
    if data.defaultLanguage is not None: config.default_language = data.defaultLanguage
    if data.cartPosition is not None: config.cart_position = data.cartPosition
    if data.showPresetVat is not None: config.show_preset_vat = data.showPresetVat
    if data.enableB2bInvoicing is not None: config.enable_b2b_invoicing = data.enableB2bInvoicing
    if data.inventoryEnabled is not None: config.inventory_enabled = data.inventoryEnabled
    if data.pohodaExportEnabled is not None: config.pohoda_export_enabled = data.pohodaExportEnabled
    if data.priceCheckEnabled is not None: config.price_check_enabled = data.priceCheckEnabled
    if data.weightedItemsEnabled is not None: config.weighted_items_enabled = data.weightedItemsEnabled
    if data.defaultMarginCoefficient is not None: config.default_margin_coefficient = data.defaultMarginCoefficient
    # Receipt Overhaul Fields
    if data.receiptTopMargin is not None: config.receipt_top_margin = clamp_calibration("receiptTopMargin", data.receiptTopMargin, 1)
    if data.receiptBottomMargin is not None: config.receipt_bottom_margin = clamp_calibration("receiptBottomMargin", data.receiptBottomMargin, 3)
    if data.receiptCopies is not None: config.receipt_copies = data.receiptCopies
    if data.receiptFontSize is not None: config.receipt_font_size = data.receiptFontSize
    if data.receiptLineColumns is not None: config.receipt_line_columns = data.receiptLineColumns
    if data.receiptEncoding is not None: config.receipt_encoding = data.receiptEncoding
    if data.stripDiacritics is not None: config.strip_diacritics = data.stripDiacritics
    if data.receiptSeparatorStyle is not None: config.receipt_separator_style = data.receiptSeparatorStyle
    if data.receiptSeparatorSpacing is not None: config.receipt_separator_spacing = data.receiptSeparatorSpacing
    if data.receiptLineDotsA is not None: config.receipt_line_dots_a = clamp_calibration("receiptLineDotsA", data.receiptLineDotsA, 28)
    if data.receiptLineDotsB is not None: config.receipt_line_dots_b = clamp_calibration("receiptLineDotsB", data.receiptLineDotsB, 21)
    if data.receiptSeparatorDots is not None: config.receipt_separator_dots = clamp_calibration("receiptSeparatorDots", data.receiptSeparatorDots, 6)
    if data.receiptItemTextSize is not None: config.receipt_item_text_size = "tall" if data.receiptItemTextSize == "tall" else "normal"
    if data.receiptTitleStyle is not None: config.receipt_title_style = data.receiptTitleStyle
    if data.receiptBoldStoreName is not None: config.receipt_bold_store_name = data.receiptBoldStoreName
    if data.receiptBoldItemNames is not None: config.receipt_bold_item_names = data.receiptBoldItemNames
    if data.receiptBoldPrices is not None: config.receipt_bold_prices = data.receiptBoldPrices
    if data.receiptBoldTotal is not None: config.receipt_bold_total = data.receiptBoldTotal
    if data.receiptBoldFooter is not None: config.receipt_bold_footer = data.receiptBoldFooter
    if data.receiptShowStoreContact is not None: config.receipt_show_store_contact = data.receiptShowStoreContact
    if data.receiptStorePhone is not None: config.receipt_store_phone = data.receiptStorePhone
    if data.receiptStoreEmail is not None: config.receipt_store_email = data.receiptStoreEmail
    if data.receiptVatPayerStatus is not None: config.receipt_vat_payer_status = data.receiptVatPayerStatus
    if data.receiptItemDensity is not None: config.receipt_item_density = data.receiptItemDensity
    if data.receiptShowItemSku is not None: config.receipt_show_item_sku = data.receiptShowItemSku
    if data.receiptShowItemVat is not None: config.receipt_show_item_vat = data.receiptShowItemVat
    if data.receiptShowItemDiscount is not None: config.receipt_show_item_discount = data.receiptShowItemDiscount
    if data.receiptTaxMatrixStyle is not None: config.receipt_tax_matrix_style = data.receiptTaxMatrixStyle
    if data.receiptQrCodeType is not None: config.receipt_qr_code_type = data.receiptQrCodeType
    if data.receiptQrCodeUrl is not None: config.receipt_qr_code_url = data.receiptQrCodeUrl
    if data.receiptShowLogo is not None: config.receipt_show_logo = data.receiptShowLogo
    if data.receiptLogoBase64 is not None: config.receipt_logo_base64 = data.receiptLogoBase64
    if data.receiptCustomHeader is not None: config.receipt_custom_header = data.receiptCustomHeader
    if data.receiptFooterLines is not None: config.receipt_footer_lines = data.receiptFooterLines
    if data.receiptShowBranding is not None: config.receipt_show_branding = data.receiptShowBranding
    if data.receiptShowCashier is not None: config.receipt_show_cashier = data.receiptShowCashier
    if data.receiptShowBarcode is not None: config.receipt_show_barcode = data.receiptShowBarcode

    db.commit()
    db.refresh(config)

    result = {"status": "SUCCESS", "message": "Config stored in SQLite database successfully"}
    if recovery_code:
        result["recoveryCode"] = recovery_code
    return result


class PinVerifyRequest(BaseModel):
    pin: str


def _verify_or_count_failure(request: Request, ok: bool, detail: str):
    """Rate-limited PIN check shared by the verify endpoints."""
    if ok:
        return
    pin_rate_limiter.record_failed_attempt(client_ip(request))
    raise HTTPException(status_code=401, detail=detail)


@router.post("/verify-pin")
def verify_pin(request: Request, data: PinVerifyRequest, db: Session = Depends(get_db)):
    """Lock screen: the cashier PIN or the Admin PIN unlocks. No PIN set means nothing matches."""
    pin_rate_limiter.check_rate_limit(client_ip(request))
    config = db.query(StoreConfigModel).first()
    ok = bool(config) and (verify_pin_column(data.pin, config, "cashier_pin") or verify_pin_column(data.pin, config, "admin_pin"))
    _verify_or_count_failure(request, ok, "Nesprávný PIN kód")
    return {"status": "SUCCESS", "valid": True}


@router.post("/verify-admin-pin")
def verify_admin_pin(request: Request, data: PinVerifyRequest, db: Session = Depends(get_db)):
    """Admin mode: the Admin PIN, or the support master key if this machine's environment sets one."""
    pin_rate_limiter.check_rate_limit(client_ip(request))
    if master_key_matches(data.pin):
        return {"status": "SUCCESS", "valid": True, "is_master": True}
    config = db.query(StoreConfigModel).first()
    _verify_or_count_failure(request, bool(config) and verify_pin_column(data.pin, config, "admin_pin"), "Nesprávný Admin PIN kód")
    return {"status": "SUCCESS", "valid": True}


@router.get("/system/health")
def get_system_health():
    """Returns detailed diagnostic health metrics of backend server and database."""
    import os, datetime
    try:
        import psutil
    except ImportError:
        psutil = None
    from database import DB_PATH, check_db_integrity

    db_ok = check_db_integrity()
    wal_path = DB_PATH + "-wal"
    db_size = os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0
    wal_size = os.path.getsize(wal_path) if os.path.exists(wal_path) else 0

    cpu_usage = psutil.cpu_percent(interval=None) if hasattr(psutil, "cpu_percent") else 0
    ram = psutil.virtual_memory() if hasattr(psutil, "virtual_memory") else None
    disk = psutil.disk_usage(os.path.dirname(DB_PATH)) if hasattr(psutil, "disk_usage") else None

    return {
        "status": "HEALTHY" if db_ok else "DEGRADED",
        "timestamp": datetime.datetime.now().isoformat(),
        "cpu_percent": cpu_usage,
        "ram": {
            "total_mb": round(ram.total / (1024 * 1024)) if ram else 0,
            "used_mb": round(ram.used / (1024 * 1024)) if ram else 0,
            "percent": ram.percent if ram else 0
        },
        "disk": {
            "total_gb": round(disk.total / (1024 ** 3), 1) if disk else 0,
            "free_gb": round(disk.free / (1024 ** 3), 1) if disk else 0,
            "percent_used": disk.percent if disk else 0
        },
        "database": {
            "integrity": "ok" if db_ok else "corrupt",
            "db_size_bytes": db_size,
            "wal_size_bytes": wal_size
        }
    }


class RecoveryCodeRequest(BaseModel):
    code: str


@router.post("/recovery-code")
def issue_recovery_code(request: Request, data: PinVerifyRequest, db: Session = Depends(get_db)):
    """Replace the recovery code. Needs the Admin PIN (or the cashier PIN when no Admin PIN is set)."""
    pin_rate_limiter.check_rate_limit(client_ip(request))
    config = db.query(StoreConfigModel).first()
    if not config or not (pin_is_set(config.admin_pin) or pin_is_set(config.cashier_pin)):
        raise HTTPException(status_code=400, detail="Není nastaven žádný PIN.")
    guard = "admin_pin" if pin_is_set(config.admin_pin) else "cashier_pin"
    _verify_or_count_failure(request, master_key_matches(data.pin) or verify_pin_column(data.pin, config, guard), "Nesprávný PIN kód")
    code = new_recovery_code()
    config.recovery_code_hash = recovery_code_hash(code)
    db.commit()
    return {"status": "SUCCESS", "recoveryCode": code}


@router.post("/verify-recovery")
def verify_recovery(request: Request, data: RecoveryCodeRequest, db: Session = Depends(get_db)):
    """A correct recovery code clears both PINs and switches both locks off. The code is used up."""
    pin_rate_limiter.check_rate_limit(client_ip(request))
    config = db.query(StoreConfigModel).first()
    ok = bool(config) and recovery_code_matches(data.code, config.recovery_code_hash)
    _verify_or_count_failure(request, ok, "Neplatný záchranný kód.")
    config.cashier_pin = None
    config.admin_pin = None
    config.cashier_pin_length = None
    config.admin_pin_length = None
    config.lock_screen_enabled = False
    config.admin_pin_enabled = False
    config.recovery_code_hash = None
    db.commit()
    return {"status": "SUCCESS", "valid": True}


@router.get("/backup-status")
def get_system_backup_status():
    """Returns local database backup metrics, WAL metrics, and last backup timestamp."""
    from services.backup_service import get_backup_status
    return get_backup_status()


@router.post("/trigger-backup")
def trigger_manual_backup():
    """Manual 1-click snapshot trigger from Settings UI."""
    from services.backup_service import create_database_backup
    res = create_database_backup()
    if res.get("status") == "ERROR":
        raise HTTPException(status_code=500, detail=res.get("message"))
    return res


