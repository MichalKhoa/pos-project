import os
import re
import sys
import glob
import logging
import threading
import time
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger("pos-escpos")

# Re-entrant thread lock to prevent concurrent print jobs or drawer kicks from clashing on raw device streams
_hardware_printer_lock = threading.RLock()


def format_czk(amount: float) -> str:
    """Format currency consistently with 2 decimal places and Czech comma separator."""
    return f"{float(amount):.2f}".replace(".", ",") + " Kč"


def receipt_totals(sale_data: dict):
    """Return (exact, rounding, payable) for a receipt; mirror of receiptTotals() in src/utils/receiptAmounts.js.

    A cash sale arrives in two shapes: local (totalAmount whole koruna + cashRounding) or from the
    server (total_amount exact + cash_rounding). Either way the receipt shows the exact total, the
    rounding and what the customer pays. Card, QR and split are never rounded.
    """
    total = round(float(sale_data.get("totalAmount", sale_data.get("total_amount")) or 0), 2)
    method = str(sale_data.get("paymentMethod") or sale_data.get("payment_method") or "").lower()
    if method not in ("cash", "hotovost"):
        return (total, 0.0, total)
    payable = float(int(abs(total) + 0.5)) * (1 if total >= 0 else -1)
    stored = round(float(sale_data.get("cashRounding", sale_data.get("cash_rounding")) or 0), 2)
    exact = round(total - stored, 2) if total == int(total) and stored != 0 else total
    return (exact, round(payable - exact, 2), payable)


def compute_item_line_totals(items: list, cart_discount_percent: float = 0) -> list:
    """Per-item printed gross, Decimal HALF_UP like sales.py's recalculate_sale_totals.

    Each line's own discount first, then the cart discount applied proportionally to every
    line (the same `cart_factor` the server uses), so the printed lines sum to the printed total.
    """
    item_grosses = []
    for item in items:
        price = float(item.get('price', 0) or 0)
        qty = float(item.get('quantity', 1))
        discount = float(item.get('discountPercent') or item.get('discount_percent') or 0)
        item_grosses.append(round_currency(price * qty * (1 - discount / 100)))

    raw_subtotal = round_currency(sum(item_grosses))
    cart_factor = 1.0
    if cart_discount_percent and raw_subtotal:
        cart_discount_amount = round_currency(raw_subtotal * cart_discount_percent / 100)
        final_grand_total = round_currency(raw_subtotal - cart_discount_amount)
        cart_factor = final_grand_total / raw_subtotal

    return [round_currency(g * cart_factor) for g in item_grosses]


def with_printer_reconnect(max_retries: int = 3, delay_seconds: float = 1.0):
    """Decorator that automatically retries printer connection with exponential backoff on USB/Serial hardware hiccups."""
    def decorator(func):
        def wrapper(*args, **kwargs):
            last_err = None
            current_delay = delay_seconds
            for attempt in range(1, max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except (PermissionError, FileNotFoundError, OSError, Exception) as e:
                    last_err = e
                    logger.warning(f"Printer connection attempt {attempt}/{max_retries} failed: {e}. Retrying in {current_delay}s...")
                    time.sleep(current_delay)
                    current_delay *= 2.0
            logger.error(f"Printer auto-reconnect failed after {max_retries} attempts: {last_err}")
            raise last_err
        return wrapper
    return decorator


from services.printer_discovery import detect_connected_printers
from services.security_utils import round_currency


def get_receipt_separator(style: str, width: int) -> str:
    """Builds a horizontal receipt separator line according to chosen aesthetic style."""
    if style == "double":
        return "=" * width
    elif style == "dotted":
        return "." * width
    elif style == "solid":
        return "_" * width
    elif style == "stars":
        return ("* " * ((width // 2) + 1))[:width]
    elif style == "wavy":
        return ("~ " * ((width // 2) + 1))[:width]
    return "-" * width


def print_receipt_logo(printer, logo_base64: str, is_58mm: bool):
    """Prints monochrome raster store logo via python-escpos image command."""
    if not logo_base64 or not hasattr(printer, 'image'):
        return

    # PRN-H3: Cap logo base64 size before decode to prevent OOM
    MAX_LOGO_B64_SIZE = 2 * 1024 * 1024  # 2MB max string length
    if len(logo_base64) > MAX_LOGO_B64_SIZE:
        logger.warning(
            f"Receipt logo base64 payload exceeds size limit ({len(logo_base64)} > {MAX_LOGO_B64_SIZE} bytes), skipping logo"
        )
        return

    try:
        import base64
        import io
        from PIL import Image, ImageOps

        raw_b64 = logo_base64.split(",", 1)[1] if "," in logo_base64 else logo_base64
        img_bytes = base64.b64decode(raw_b64)
        pil_img = Image.open(io.BytesIO(img_bytes))

        # Handle transparency: composite onto white background
        if pil_img.mode in ('RGBA', 'LA') or (pil_img.mode == 'P' and 'transparency' in pil_img.info):
            alpha = pil_img.convert('RGBA')
            bg = Image.new('RGBA', alpha.size, (255, 255, 255, 255))
            bg.paste(alpha, mask=alpha.split()[3])
            pil_img = bg.convert('RGB')
        else:
            pil_img = pil_img.convert('RGB')

        max_dots = 320 if is_58mm else 420
        if pil_img.width > max_dots:
            scale = max_dots / pil_img.width
            new_h = max(1, int(pil_img.height * scale))
            pil_img = pil_img.resize((max_dots, new_h), Image.Resampling.LANCZOS)

        # D7: auto-contrast plus a flat threshold instead of Floyd-Steinberg dithering,
        # which turns clean line-art logos into speckled noise.
        gray_img = ImageOps.autocontrast(pil_img.convert('L'))
        bw_img = gray_img.point(lambda p: 255 if p > 128 else 0, mode='1')
        printer.set(align='center')
        printer.image(bw_img, center=True)
    except Exception as img_err:
        logger.warning(f"Failed to print receipt logo image: {img_err}")


def _local_dt(ts) -> datetime:
    """Local time for an ISO string or datetime. A naive value is UTC: the server stores datetime.utcnow()."""
    dt = ts if isinstance(ts, datetime) else datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone()


# Letters that NFKD cannot reduce to ASCII and that would otherwise vanish in strip mode.
_ASCII_FALLBACK = str.maketrans({"×": "x", "Đ": "D", "đ": "d", "═": "=", "–": "-", "—": "-",
                                 "„": '"', "“": '"', "”": '"', "‚": "'", "‘": "'", "’": "'", "€": "EUR"})


def _to_ascii(text: str) -> str:
    import unicodedata
    return unicodedata.normalize('NFKD', text.translate(_ASCII_FALLBACK)).encode('ASCII', 'ignore').decode('ascii')


def write_receipt_text(printer, text: str, strip_diacritics: bool = False, encoding: str = "CP852"):
    """
    Safely writes Czech text to ESC/POS thermal printer with CP852/CP1250 encoding,
    falling back to ASCII transliteration if strip_diacritics is enabled or if unencodable.
    """
    if not text:
        return
    if strip_diacritics:
        printer.text(_to_ascii(text))
        return

    try:
        printer.text(text)
    except Exception:
        try:
            raw_bytes = text.encode(encoding, errors='replace')
            if hasattr(printer, '_raw'):
                printer._raw(raw_bytes)
            else:
                printer.text(raw_bytes.decode(encoding, errors='replace'))
        except Exception:
            printer.text(_to_ascii(text))


def set_escpos_font(printer, font: str = 'b', bold: bool = False, double_height: bool = False, double_width: bool = False, align: str = 'left'):
    """
    Directly sets character font, styling, and alignment using universal ESC/POS hardware bytes.
    Ensures Font B (9x17 dots compact) is explicitly selected via both ESC ! and ESC M,
    preventing library-level fallback to Font A and preventing text overflow.
    """
    if not printer:
        return
    try:
        is_font_b = (str(font).lower() == 'b')
        # ESC ! n (Select print mode: bit 0: Font B, bit 3: Bold, bit 4: Double Height, bit 5: Double Width)
        mode = 0x01 if is_font_b else 0x00
        if bold:
            mode |= 0x08
        if double_height:
            mode |= 0x10
        if double_width:
            mode |= 0x20
        raw = b'\x1b!' + bytes([mode])

        # ESC M n (Select character font directly: 1 for Font B, 0 for Font A)
        raw += b'\x1bM\x01' if is_font_b else b'\x1bM\x00'

        # ESC E n (Emphasized/Bold mode)
        raw += b'\x1bE\x01' if bold else b'\x1bE\x00'

        # ESC a n (Alignment: 0: left, 1: center, 2: right)
        align_code = 0x01 if align == 'center' else (0x02 if align == 'right' else 0x00)
        raw += b'\x1ba' + bytes([align_code])

        # GS ! n (Select character size: bits 0-2 height, bits 4-6 width)
        # Ensures printers that ignore ESC ! size bits still render crisp double-height/width text.
        size_byte = (0x10 if double_width else 0x00) | (0x01 if double_height else 0x00)
        raw += b'\x1d!' + bytes([size_byte])

        if hasattr(printer, '_raw'):
            printer._raw(raw)
        else:
            printer.set(align=align, font=font, bold=bold, double_height=double_height, double_width=double_width)
    except Exception:
        try:
            printer.set(align=align, font=font, bold=bold, double_height=double_height, double_width=double_width)
        except Exception:
            pass


def receipt_columns(line_width: int, kind: str) -> tuple:
    """
    Column widths for a receipt table, computed from the line width. Columns plus gaps fill the line.
      retail    -> (name, qty, price)            two gaps
      invoice   -> (name, qty, vat, price)       three gaps; vat is 0 on narrow lines (no column, two gaps)
      tax_recap -> (rate, net, tax, gross)       three gaps; gross is 0 on narrow lines (no column, two gaps)
    """
    lw = int(line_width)
    if kind == "retail":
        qty_w, price_w = (5, 10) if lw <= 32 else ((6, 11) if lw <= 42 else (7, 13))
        return (lw - 2 - qty_w - price_w, qty_w, price_w)
    if kind == "invoice":
        if lw <= 35:
            qty_w, vat_w, price_w = 5, 0, 11
        elif lw <= 48:
            qty_w, vat_w, price_w = 5, 5, (15 if lw >= 48 else 12)
        else:
            qty_w, vat_w, price_w = 6, 6, 15
        gaps = 3 if vat_w else 2
        return (lw - gaps - qty_w - vat_w - price_w, qty_w, vat_w, price_w)
    if kind == "tax_recap":
        rate_w = 6 if lw <= 42 else (8 if lw < 64 else 10)
        if lw <= 35:
            rest = lw - rate_w - 2
            net_w = rest // 2
            return (rate_w, net_w, rest - net_w, 0)
        rest = lw - rate_w - 3
        net_w = rest // 3 if lw > 64 else min(16, rest // 3)
        return (rate_w, net_w, net_w, rest - 2 * net_w)
    raise ValueError(f"unknown column kind: {kind}")


def wrap_text(text: str, width: int) -> list:
    """
    Wrap text at word boundaries into lines of at most `width` characters. Words longer than
    `width` are split. Leading spaces of a line are kept as an indent on every wrapped line.
    """
    lines = []
    width = max(1, int(width))
    for raw in str(text).splitlines():
        body = raw.strip()
        if not body:
            continue
        if len(raw.rstrip()) <= width:  # fits: keep the text exactly as written
            lines.append(raw.rstrip())
            continue
        indent = raw[:len(raw) - len(raw.lstrip(' '))]
        if len(indent) >= width:
            indent = ""
        room = width - len(indent)
        current = ""
        for word in body.split():
            while len(word) > room:
                if current:
                    lines.append(indent + current)
                    current = ""
                lines.append(indent + word[:room])
                word = word[room:]
            if not current:
                current = word
            elif len(current) + 1 + len(word) <= room:
                current += " " + word
            else:
                lines.append(indent + current)
                current = word
        if current:
            lines.append(indent + current)
    return lines


def label_value_rows(label: str, value: str, width: int) -> list:
    """Label on the left, value on the right, one line; two lines when they do not fit together."""
    label, value = str(label), str(value)
    if len(label) + len(value) + 1 <= width:
        return [label + " " * (width - len(label) - len(value)) + value]
    return (wrap_text(label, width) or [""]) + [value.rjust(width)]  # never cut an amount


def format_item_row(name: str, qty_text: str, price_text: str, widths: tuple, line_width: int,
                    vat_text: str = "", vat_w: int = 0) -> list:
    """
    One item row as a list of (left, right) pairs; the printed line is left + right.
    A long name wraps over full lines. Quantity, optional VAT and price stay on the last line,
    right aligned. A value wider than its column takes room from the name column.
    `widths` is (name, qty, price); `vat_w` adds a VAT column between quantity and price.
    """
    _, qty_w, price_w = widths
    qty_w, price_w = max(qty_w, len(qty_text)), max(price_w, len(price_text))
    vat_w = max(vat_w, len(vat_text)) if vat_w else 0
    gaps = 3 if vat_w else 2
    name_w = line_width - gaps - qty_w - vat_w - price_w
    right = f" {qty_text:^{qty_w}}" + (f" {vat_text:^{vat_w}}" if vat_w else "") + f" {price_text:>{price_w}}"
    if name_w < 8:  # no room next to the numbers: name lines, then the numbers on their own line
        rows = [(line, "") for line in wrap_text(name, line_width)]
        rows.append(("", right.strip().rjust(line_width)))
        return rows
    lines = wrap_text(name, line_width) or [""]
    if len(lines[-1]) <= name_w:
        last = lines.pop()
        return [(line, "") for line in lines] + [(f"{last:<{name_w}}", right)]
    return [(line, "") for line in lines] + [(" " * name_w, right)]


def write_wrapped(printer, text: str, width: int, strip_diacritics: bool = False, encoding: str = "CP852"):
    """Write text wrapped to `width`, one printed line per wrapped line."""
    for line in wrap_text(text, width):
        write_receipt_text(printer, f"{line}\n", strip_diacritics, encoding)


def write_label_value(printer, label: str, value: str, width: int, strip_diacritics: bool = False, encoding: str = "CP852"):
    """Write a label and a right aligned value as one line of `width` (two lines when too long)."""
    for line in label_value_rows(label, value, width):
        write_receipt_text(printer, f"{line}\n", strip_diacritics, encoding)


# D11: line pitch in dots (ESC 3 n), slightly tighter than the printer's 1/6-inch default (~34 dots).
# Hardware calibration knobs: tune against a real printer in Phase 6, do not inline them.
LINE_DOTS_FONT_A = 32
LINE_DOTS_FONT_B = 21

# Character cell height in dots; a tall (double height) item row adds one cell to the line pitch
# so it never overlaps the line above, also on printers that keep ESC 3 n for tall text.
FONT_HEIGHT_DOTS = {'a': 24, 'b': 17}

# D4: extra feed (ESC J n, in dots) around each separator, per the receiptSeparatorSpacing setting.
SEPARATOR_SPACING_DOTS = {"compact": 0, "standard": 6, "spacious": 16}

# Settings > Receipt calibration ranges (inclusive), in printer dots or feed lines.
# The constants above stay the defaults; ReceiptSection.jsx uses the same ranges.
RECEIPT_CALIBRATION_RANGES = {
    "receiptLineDotsA": (20, 60),
    "receiptLineDotsB": (16, 50),
    "receiptSeparatorDots": (0, 40),
    "receiptTopMargin": (0, 10),
    "receiptBottomMargin": (0, 10),
}


def clamp_calibration(key: str, value, default: int) -> int:
    """Clamp a calibration value to its range; a missing or invalid value gives the default."""
    low, high = RECEIPT_CALIBRATION_RANGES[key]
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, n))


def receipt_line_dots(store_config: dict, font: str) -> int:
    """ESC 3 n pitch for the receipt font, from the calibration setting or the D11 default."""
    if str(font).lower() == 'b':
        return clamp_calibration("receiptLineDotsB", store_config.get("receiptLineDotsB"), LINE_DOTS_FONT_B)
    return clamp_calibration("receiptLineDotsA", store_config.get("receiptLineDotsA"), LINE_DOTS_FONT_A)


def receipt_separator_dots(store_config: dict) -> int:
    """Extra feed after separators: the calibrated dots, else the receiptSeparatorSpacing preset."""
    preset = SEPARATOR_SPACING_DOTS.get(store_config.get("receiptSeparatorSpacing", "standard"), 6)
    if store_config.get("receiptSeparatorDots") is None:
        return preset
    return clamp_calibration("receiptSeparatorDots", store_config.get("receiptSeparatorDots"), preset)


# D6: CODE128 at width 2 no longer fits the 58mm print area past this many characters.
# Hardware calibration knob: tune against a real printer in Phase 6.
BARCODE_58MM_WIDTH2_CHAR_LIMIT = 14


def set_line_spacing(printer, font: str = 'a', dots: int = None):
    """ESC 3 n: set the line pitch for the given font (D11), or the calibrated dots."""
    if hasattr(printer, '_raw'):
        if dots is None:
            dots = LINE_DOTS_FONT_B if str(font).lower() == 'b' else LINE_DOTS_FONT_A
        try:
            printer._raw(b'\x1b3' + bytes([dots]))
        except Exception:
            pass


def print_separator(printer, line: str, spacing="standard"):
    """Print one rule line with symmetric extra feed: a preset name (D4) or a calibrated dot count."""
    dots = spacing if isinstance(spacing, int) else SEPARATOR_SPACING_DOTS.get(spacing, 6)
    if dots and hasattr(printer, '_raw'):
        try:
            printer._raw(b'\x1bJ' + bytes([dots]))
        except Exception:
            pass
    printer.text(line + "\n")
    if dots and hasattr(printer, '_raw'):
        try:
            printer._raw(b'\x1bJ' + bytes([dots]))
        except Exception:
            pass


def reverse_print(printer, on: bool):
    """GS B n: toggle white-on-black reverse printing (D8, refund titles)."""
    if hasattr(printer, '_raw'):
        try:
            printer._raw(b'\x1dB' + bytes([1 if on else 0]))
        except Exception:
            pass


def print_ruler(printer, line_width: int, store_config: dict = None):
    """Print a numbered column ruler in Font A then Font B, with `|` at `line_width` (D15)."""
    ruler = ("1234567890" * 7)[:64]
    for font in ('a', 'b'):
        set_escpos_font(printer, font=font, bold=False, align='left')
        # D11: each font's own pitch, calibrated like the receipt when a store config is given
        set_line_spacing(printer, font, receipt_line_dots(store_config, font) if store_config is not None else None)
        marked = ruler[:line_width] + "|" + ruler[line_width:]
        printer.text(marked + "\n")
    set_escpos_font(printer, font='a', bold=False, align='left')


# Control sequences the receipt writes: (ESC|GS) command plus its fixed-size arguments.
# Shared by the debug preview below and by backend/tests/escpos_helpers.py.
_ESCPOS_CONTROL = re.compile(
    rb"\x1b[!MEatJ3dV-]."  # one argument byte; 'p' (drawer pulse) is 3 bytes, handled below
    rb"|\x1b[2@=]"          # no argument
    rb"|\x1bp..."           # drawer pulse: m t1 t2
    rb"|\x1d!."              # GS ! character size
    rb"|\x1d[VhwfHBLW]\x41?.?"  # GS V / h / w / f / H / B: one or two argument bytes
    rb"|\x1d\(k.{3}[\x00-\xff]*?(?=\x1d\(k|\Z)",  # native QR blocks
    re.DOTALL,
)


def _strip_escpos_barcode(data: bytes) -> bytes:
    """Remove `GS k m n d1..dn` barcode blocks (variable length, so not a fixed regex)."""
    out = bytearray()
    i = 0
    while i < len(data):
        if data[i:i + 2] == b"\x1dk" and i + 3 < len(data):
            n = data[i + 3]
            i += 4 + n
            continue
        out.append(data[i])
        i += 1
    return bytes(out)


def decode_escpos_preview(data: bytes, encoding: str = "cp852") -> list:
    """Decode raw ESC/POS bytes to text lines with control sequences removed (debug preview)."""
    raw = _ESCPOS_CONTROL.sub(b"", _strip_escpos_barcode(data))
    return raw.decode(encoding, errors="replace").split("\n")


def begin_job(printer, encoding: str = "CP852", font: str = "a", line_dots: int = None):
    """Reset the printer (ESC @), select the codepage, then set the line pitch for the font (D11)."""
    if hasattr(printer, '_raw'):
        try:
            printer._raw(b'\x1b@')
        except Exception:
            pass
    try:
        if hasattr(printer, 'charcode'):
            printer.charcode(encoding if encoding in ['CP852', 'CP1250'] else 'CP852')
    except Exception:
        pass
    set_line_spacing(printer, font, line_dots)


def end_job(printer):
    """Restore the standard line pitch, then reset the printer (ESC @), after the cut."""
    if hasattr(printer, '_raw'):
        try:
            printer._raw(b'\x1b2')  # restore standard 1/6-inch line pitch
        except Exception:
            pass
        try:
            printer._raw(b'\x1b@')
        except Exception:
            pass


def kick_drawer(printer, pin: int = 2):
    """Kick the cash drawer on the configured pin (2 or 5)."""
    try:
        printer.cashdraw(5 if pin == 5 else 2)
    except Exception:
        pass


def drawer_pin_from(store_config: dict) -> int:
    """Read the configured drawer pin (2 or 5, default 2); coerces so '5' from config matches too."""
    try:
        return 5 if int(store_config.get("drawerPin", 2)) == 5 else 2
    except (ValueError, TypeError):
        return 2


def build_spayd_payload(iban: str, amount: float, receipt_num: str, store_name: str) -> str:
    """Build a Czech SPAYD QR payload. AM is the absolute amount; MSG is ASCII upper case without '*'."""
    msg = _to_ascii(store_name).upper().replace('*', '').strip()[:30]
    return f"SPD*1.0*ACC:{iban}*AM:{abs(amount):.2f}*CC:CZK*X-VS:{receipt_num}*MSG:{msg}"


class Win32SpoolerRawFallback:
    """
    Direct win32print spooler driver fallback when python-escpos profile/capabilities fail.
    Implements the minimal ESC/POS interface needed by ESCPOSPrinterService:
    open(), close(), _raw(), text(), charcode(), cut(), cashdraw(), set()
    """
    def __init__(self, printer_name: str):
        self.printer_name = printer_name
        self.handle = None
        self._encoding = 'cp852'

    def open(self, job_name: str = "VoltFlow_POS_Job"):
        import win32print
        self.handle = win32print.OpenPrinter(self.printer_name)
        win32print.StartDocPrinter(self.handle, 1, (job_name, None, "RAW"))
        win32print.StartPagePrinter(self.handle)

    def close(self):
        if self.handle:
            import win32print
            try:
                win32print.EndPagePrinter(self.handle)
                win32print.EndDocPrinter(self.handle)
            finally:
                win32print.ClosePrinter(self.handle)
                self.handle = None

    def _raw(self, msg: bytes):
        if self.handle:
            import win32print
            win32print.WritePrinter(self.handle, msg)

    def text(self, txt: str):
        if not txt:
            return
        try:
            raw = txt.encode(self._encoding, errors='replace')
        except Exception:
            raw = txt.encode('ascii', errors='replace')
        self._raw(raw)

    def charcode(self, code: str = 'CP852'):
        # ESC t n: slot 18 = CP852, slot 45 = CP1250 (same slots python-escpos uses on the normal path)
        n = 45 if code == 'CP1250' else 18
        self._raw(b'\x1bt' + bytes([n]))
        self._encoding = 'cp1250' if code == 'CP1250' else 'cp852'

    def cut(self, mode: str = 'PART', **kwargs):
        # GS V 66 0 (Feed and partial cut)
        self._raw(b'\x1b\x64\x03\x1d\x56\x01')

    def cashdraw(self, pin: int):
        # ESC p m t1 t2
        if pin == 2:
            self._raw(b'\x1b\x70\x00\x19\xfa')
        else:
            self._raw(b'\x1b\x70\x01\x19\xfa')

    def set(self, align: str = 'left', font: str = 'a', bold: bool = False, double_height: bool = False, double_width: bool = False, **kwargs):
        align_code = 0x01 if align == 'center' else (0x02 if align == 'right' else 0x00)
        mode = (0x01 if str(font).lower() == 'b' else 0x00) | (0x08 if bold else 0x00) | (0x10 if double_height else 0x00) | (0x20 if double_width else 0x00)
        self._raw(b'\x1ba' + bytes([align_code]) + b'\x1b!' + bytes([mode]))


class ESCPOSPrinterService:
    """
    Thermal ESC/POS Hardware Printer Service.
    Supports USB (/dev/usb/lp0), Serial (COM / /dev/ttyUSB0), Win32 (Windows Spooler), or Network IP (9100).
    """

    def __init__(self, interface_type: str = "DUMMY", address: str = "/dev/usb/lp0"):
        self.interface_type = interface_type.upper()
        self.address = address

    def _is_simulated(self) -> bool:
        """Returns True when hardware I/O must be skipped (dummy interface, test env, or unittest)."""
        if self.interface_type in ["DUMMY", "SIMULATED", "VIRTUAL", "NONE", "BROWSER"]:
            return True
        if os.environ.get("POS_SIMULATE_PRINT") == "1" or os.environ.get("TESTING") == "1":
            return True
        if "unittest" in sys.modules and not os.environ.get("FORCE_HARDWARE_PRINT"):
            return True
        return False

    def _get_printer_device(self, job_name: str = "VoltFlow_POS_Job"):
        """
        Resolves, instantiates, and opens the physical ESC/POS hardware printer device.
        Handles Windows spooler selection (preferring online default POS printers),
        USB direct devices, Network IP (port 9100), and Serial COM ports.
        Returns opened printer device or None if in dummy/test mode or device unavailable.
        """
        if self._is_simulated():
            return None

        printer = None
        try:
            if os.name == 'nt' and (self.interface_type in ["WIN32", "USB"] or self.address.startswith('/dev/')):
                try:
                    from paths import resolve_escpos_capabilities
                    resolve_escpos_capabilities()
                except Exception:
                    pass
                target_name = self.address

                try:
                    import win32print
                    installed_printers = [
                        p[2] for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)
                    ]

                    def _is_offline(pname: str) -> bool:
                        try:
                            h = win32print.OpenPrinter(pname)
                            info = win32print.GetPrinter(h, 2)
                            win32print.ClosePrinter(h)
                            return bool(info.get('Attributes', 0) & win32print.PRINTER_ATTRIBUTE_WORK_OFFLINE)
                        except Exception:
                            return False

                    default_printer = ""
                    try:
                        default_printer = win32print.GetDefaultPrinter()
                    except Exception:
                        pass

                    pos_keywords = ["EPSON", "RECEIPT", "POS", "THERMAL", "TICKETING", "TM-T", "TSP", "STAR"]

                    # If target_name is missing, default Linux path, or not in installed printers:
                    if not target_name or target_name.startswith('/dev/') or target_name not in installed_printers:
                        # 1. Check if Windows default printer is an online POS printer
                        if default_printer and default_printer in installed_printers:
                            is_default_pos = any(kw in default_printer.upper() for kw in pos_keywords)
                            if is_default_pos and not _is_offline(default_printer):
                                target_name = default_printer

                        # 2. If not resolved yet, search for online POS printer
                        if not target_name or target_name.startswith('/dev/') or target_name not in installed_printers:
                            pos_printers = [p for p in installed_printers if any(kw in p.upper() for kw in pos_keywords)]
                            online_pos = [p for p in pos_printers if not _is_offline(p)]
                            if online_pos:
                                if default_printer in online_pos:
                                    target_name = default_printer
                                else:
                                    target_name = online_pos[0]
                            elif pos_printers:
                                target_name = default_printer if default_printer in pos_printers else pos_printers[0]
                            elif default_printer and default_printer in installed_printers:
                                target_name = default_printer
                            elif installed_printers:
                                target_name = installed_printers[0]
                            else:
                                target_name = ""
                    else:
                        # Explicitly specified target_name exists in installed_printers
                        if _is_offline(target_name):
                            logger.warning(f"Configured printer '{target_name}' is currently OFFLINE in Windows.")
                            if default_printer and default_printer in installed_printers and not _is_offline(default_printer):
                                if any(kw in default_printer.upper() for kw in pos_keywords):
                                    logger.info(f"Falling back to online default POS printer '{default_printer}'.")
                                    target_name = default_printer

                except Exception as enum_err:
                    logger.warning(f"Could not enumerate Windows printers: {enum_err}")

                if target_name:
                    logger.info(f"Connecting to Win32Raw printer: '{target_name}'")
                    try:
                        from escpos.printer import Win32Raw
                        printer = Win32Raw(target_name)
                    except Exception as raw_init_err:
                        logger.warning(f"Win32Raw init failed ({raw_init_err}), falling back to direct Win32 spooler raw driver.")
                        printer = Win32SpoolerRawFallback(target_name)
                else:
                    return None

            elif self.interface_type == "USB":
                from escpos.printer import Usb, File
                if os.path.exists(self.address):
                    printer = File(self.address)
                else:
                    printer = Usb(0x04b8, 0x0e15, 0)
            elif self.interface_type == "NETWORK" and self.address:
                from escpos.printer import Network
                printer = Network(self.address, port=9100, timeout=3.0)
            elif self.interface_type == "SERIAL" and self.address:
                from escpos.printer import Serial
                printer = Serial(self.address, baudrate=9600)
        except Exception as conn_err:
            logger.info(f"Physical ESC/POS printer hardware offline ({conn_err}), using print simulation fallback.")
            return None

        if printer:
            try:
                if hasattr(printer, 'open'):
                    printer.open(job_name)
            except Exception as open_err:
                logger.warning(f"Failed to open printer device ({open_err}), falling back to simulation.")
                return None

        return printer

    def print_receipt(self, sale_data: dict, store_config: dict, open_drawer: bool = True) -> dict:
        """
        Prints a formatted 58mm or 80mm thermal receipt using python-escpos.
        If physical printer is not connected, logs receipt output cleanly to console.
        Returns a dict: {"success": True, "physical": True/False, "status": "PRINTED"/"SIMULATED"}
        """
        with _hardware_printer_lock:
            return self._do_print_receipt(sale_data, store_config, open_drawer)

    def preview_receipt(self, sale_data: dict, store_config: dict) -> dict:
        """
        Debug tool: render the exact ESC/POS output for the given sale/settings against a
        Dummy printer, with no hardware touched, and return it as decoded text lines.
        """
        from escpos.printer import Dummy

        dummy = Dummy()
        original_get_device = self._get_printer_device
        self._get_printer_device = lambda *args, **kwargs: dummy
        try:
            # A Dummy device never touches hardware, so this never needs the
            # lock that serializes real print/drawer/ruler/summary jobs.
            result = self._do_print_receipt(sale_data, store_config, open_drawer=False)
        finally:
            self._get_printer_device = original_get_device

        if not result.get("success", True):
            return {"success": False, "error": result.get("error", "Preview failed"), "lines": []}

        encoding = str(store_config.get("receiptEncoding", "CP852")).lower()
        lines = decode_escpos_preview(dummy.output, encoding)
        return {"success": True, "lines": lines}

    def _do_print_receipt(self, sale_data: dict, store_config: dict, open_drawer: bool = True) -> dict:
        paper_width = str(store_config.get("printerPaperWidth", store_config.get("printer_paper_width", "80"))).upper()
        is_a4 = paper_width == "A4"
        is_58mm = not is_a4 and paper_width in ["58", "48"]

        font_size_mode = str(store_config.get("receiptFontSize", store_config.get("receipt_font_size", "standard"))).lower()
        is_compact = font_size_mode == "compact"
        base_font = 'b' if is_compact else 'a'

        configured_cols = store_config.get("receiptLineColumns") or store_config.get("receipt_line_columns")
        if configured_cols:
            try:
                configured_cols = int(configured_cols)
            except (ValueError, TypeError):
                configured_cols = None

        if is_a4:
            line_width = 80
        elif is_58mm:
            if is_compact:
                line_width = configured_cols if configured_cols and configured_cols in [35, 42] else 42
            else:
                line_width = configured_cols if configured_cols and configured_cols in [28, 30, 32] else 32
        else:
            # 80mm thermal roll (576 dots total printable width):
            # Font A (12x24 dots): exactly 48 columns (576 / 12 = 48)
            # Font B (9x17 dots): exactly 64 columns (576 / 9 = 64)
            if is_compact:
                line_width = configured_cols if configured_cols and configured_cols in [56, 64] else 64
            else:
                line_width = configured_cols if configured_cols and configured_cols in [40, 42, 48] else 48

        sec_line_width = line_width
        font_items = base_font

        print_mm = "Formát A4" if is_a4 else ("48mm (58mm rola)" if is_58mm else "72mm (80mm rola)")
        logger.info(f"Printing {print_mm} receipt #{sale_data.get('receiptNumber')} ({line_width} cols, font: {'compact' if is_compact else 'standard'}) via {self.interface_type}")

        try:
            # Customization Settings
            sep_style = store_config.get("receiptSeparatorStyle", "dashed")
            sep_spacing = receipt_separator_dots(store_config)
            line_dots = receipt_line_dots(store_config, base_font)
            item_tall = store_config.get("receiptItemTextSize") == "tall"
            separator = get_receipt_separator(sep_style, sec_line_width)
            dash_line = get_receipt_separator("dashed", sec_line_width)
            double_line = get_receipt_separator("double", sec_line_width)
            item_dash_line = get_receipt_separator("dashed", line_width)

            top_margin = clamp_calibration("receiptTopMargin", store_config.get("receiptTopMargin"), 0)
            bottom_margin = clamp_calibration("receiptBottomMargin", store_config.get("receiptBottomMargin"), 1)
            copies = max(1, min(2, int(store_config.get("receiptCopies", 1))))
            encoding = store_config.get("receiptEncoding", "CP852")
            strip_diacritics = bool(store_config.get("stripDiacritics", False))
            drawer_pin = drawer_pin_from(store_config)

            bold_store = bool(store_config.get("receiptBoldStoreName", True))
            bold_items = bool(store_config.get("receiptBoldItemNames", True))
            bold_prices = bool(store_config.get("receiptBoldPrices", True))
            bold_total = bool(store_config.get("receiptBoldTotal", True))
            bold_footer = bool(store_config.get("receiptBoldFooter", False))

            title_style = store_config.get("receiptTitleStyle", "banner")
            show_contacts = bool(store_config.get("receiptShowStoreContact", True))
            item_density = store_config.get("receiptItemDensity", "standard")
            show_sku = bool(store_config.get("receiptShowItemSku", False))
            show_vat = bool(store_config.get("receiptShowItemVat", True))
            show_disc = bool(store_config.get("receiptShowItemDiscount", True))
            tax_matrix_style = store_config.get("receiptTaxMatrixStyle", "detailed")
            qr_type = store_config.get("receiptQrCodeType", "none")
            show_logo = bool(store_config.get("receiptShowLogo", False))
            logo_base64 = str(store_config.get("receiptLogoBase64", "") or "").strip()
            show_branding = bool(store_config.get("receiptShowBranding", False))
            show_cashier = bool(store_config.get("receiptShowCashier", False))
            show_barcode = bool(store_config.get("receiptShowBarcode", store_config.get("receipt_show_barcode", True)))
            custom_header = str(store_config.get("receiptCustomHeader") or store_config.get("receipt_custom_header") or "").strip()

            # 1. Attempt physical ESC/POS Hardware Connection if interface is configured
            printer = self._get_printer_device(f"VoltFlow_POS_Receipt_{sale_data.get('receiptNumber')}")

            if printer:
                try:
                    # Job start: ESC @ reset, then codepage and line pitch
                    begin_job(printer, encoding, base_font, line_dots)

                    is_refund = bool(sale_data.get("isRefund") or sale_data.get("is_refund") or (sale_data.get("totalAmount") is not None and sale_data.get("totalAmount") < 0))
                    receipt_num = str(sale_data.get("receiptNumber", ""))
                    orig_num = str(sale_data.get("originalReceiptNumber") or sale_data.get("original_receipt_number") or "")
                    refund_reason = str(sale_data.get("refundReason") or sale_data.get("refund_reason") or "")
                    pm = str(sale_data.get('paymentMethod', '')).upper()
                    cart_discount_pct = float(sale_data.get("cartDiscountPercent", sale_data.get("cart_discount_percent", 0)) or 0)
                    line_totals = compute_item_line_totals(sale_data.get('items', []), cart_discount_pct)

                    for copy_idx in range(copies):
                        # Top Margin Feed
                        for _ in range(top_margin):
                            printer.text("\n")

                        # 2-Copy Indicator Header
                        if copies == 2:
                            set_escpos_font(printer, font=base_font, bold=True, align='center')
                            if copy_idx == 0:
                                write_wrapped(printer, "*** ÚČTENKA PRO ZÁKAZNÍKA (Kopie 1/2) ***", line_width, strip_diacritics, encoding)
                            else:
                                write_wrapped(printer, "*** KOPIE PRO OBCHODNÍKA (Kopie 2/2) ***", line_width, strip_diacritics, encoding)
                            print_separator(printer, dash_line, sep_spacing)

                        # Store Logo (if enabled)
                        if show_logo and logo_base64:
                            print_receipt_logo(printer, logo_base64, is_58mm)

                        # Store Header: double height, and double width too when it fits half the line (D1, D14)
                        display_name_val = str(store_config.get('storeDisplayName') or store_config.get('store_display_name') or '').strip()
                        legal_name_val = str(store_config.get('storeName') or store_config.get('store_name') or 'VoltFlow POS').strip()
                        store_name_val = display_name_val or legal_name_val
                        name_half_fits = len(store_name_val) <= line_width // 2
                        set_line_spacing(printer, base_font, line_dots + FONT_HEIGHT_DOTS[base_font])
                        set_escpos_font(printer, font=base_font, bold=bold_store, align='center',
                                        double_height=True, double_width=name_half_fits)
                        write_wrapped(printer, store_name_val, (line_width // 2) if name_half_fits else line_width,
                                      strip_diacritics, encoding)
                        set_line_spacing(printer, base_font, line_dots)

                        set_escpos_font(printer, font=base_font, bold=False, align='center')
                        if store_config.get('street'):
                            write_wrapped(printer, str(store_config.get('street')), line_width, strip_diacritics, encoding)
                        if store_config.get('city'):
                            write_wrapped(printer, str(store_config.get('city')), line_width, strip_diacritics, encoding)
                        if display_name_val and legal_name_val and legal_name_val != display_name_val:
                            write_wrapped(printer, legal_name_val, line_width, strip_diacritics, encoding)

                        vat_status = store_config.get("receiptVatPayerStatus", "payer")
                        is_payer = vat_status == "payer"
                        vat_badge = "Plátce DPH" if is_payer else "Neplátce DPH"
                        ico_str = store_config.get('ico') or ''
                        dic_str = store_config.get('dic') or ''
                        # Audit M7: an empty field prints nothing, not "DIČ: " with no value
                        seller_ids = " | ".join(p for p in (ico_str and f"IČO: {ico_str}", dic_str and f"DIČ: {dic_str}") if p)
                        if seller_ids:
                            write_wrapped(printer, seller_ids, line_width, strip_diacritics, encoding)
                            write_wrapped(printer, f"({vat_badge})", line_width, strip_diacritics, encoding)

                        # Optional Store Contacts
                        if show_contacts:
                            contacts = []
                            if store_config.get("receiptStorePhone"):
                                contacts.append(f"Tel: {store_config.get('receiptStorePhone')}")
                            if store_config.get("receiptStoreEmail"):
                                contacts.append(f"Email: {store_config.get('receiptStoreEmail')}")
                            if contacts:
                                write_wrapped(printer, " | ".join(contacts), line_width, strip_diacritics, encoding)

                        # The register is named by id_pokl, the value EET receives (decision 7)
                        prov_no = store_config.get('idProvozovny') or ''
                        pokl_no = store_config.get('idPokl') or ''
                        register_ids = " | ".join(p for p in (prov_no and f"Provozovna: {prov_no}", pokl_no and f"Pokladna: {pokl_no}") if p)
                        if register_ids:
                            write_wrapped(printer, register_ids, line_width, strip_diacritics, encoding)

                        if custom_header:
                            set_escpos_font(printer, font=base_font, bold=True, align='center')
                            write_wrapped(printer, custom_header, line_width, strip_diacritics, encoding)
                            set_escpos_font(printer, font=base_font, bold=False, align='center')

                        set_escpos_font(printer, font=base_font, bold=False, align='center')

                        # Document Title & Timestamp
                        is_inv = bool(sale_data.get("isInvoice") or sale_data.get("is_invoice") or sale_data.get("invoice_number"))
                        inv_num_val = sale_data.get("invoiceNumber") or sale_data.get("invoice_number") or ""

                        # D2: the title block below always draws its own rule, except "minimal" (no rule at all).
                        if not is_inv and title_style == "minimal":
                            print_separator(printer, separator, sep_spacing)

                        if is_inv:
                            # ==================== FORMAL B2B INVOICE THERMAL LAYOUT ====================
                            if is_refund:
                                inv_title = f"OPRAVNÝ DAŇOVÝ DOKLAD č. {inv_num_val or receipt_num}" if is_payer else f"OPRAVNÁ FAKTURA č. {inv_num_val or receipt_num}"
                            else:
                                inv_title = f"FAKTURA - DAŇOVÝ DOKLAD č. {inv_num_val or receipt_num}" if is_payer else f"FAKTURA č. {inv_num_val or receipt_num}"
                            set_escpos_font(printer, font=base_font, bold=True, align='center')
                            print_separator(printer, separator, sep_spacing)
                            write_wrapped(printer, inv_title, line_width, strip_diacritics, encoding)
                            print_separator(printer, separator, sep_spacing)

                            # DODAVATEL Box
                            set_escpos_font(printer, font=base_font, bold=True, align='left')
                            write_receipt_text(printer, "DODAVATEL:\n", strip_diacritics, encoding)
                            set_escpos_font(printer, font=base_font, bold=False, align='left')
                            s_name = store_config.get('storeName', 'VoltFlow POS')
                            write_wrapped(printer, f" {s_name}", line_width, strip_diacritics, encoding)
                            s_street = store_config.get('street', '')
                            s_city = store_config.get('city', '')
                            if s_street or s_city:
                                write_wrapped(printer, f" {s_street}, {s_city}", line_width, strip_diacritics, encoding)
                            if seller_ids:
                                write_wrapped(printer, f" {seller_ids}", line_width, strip_diacritics, encoding)
                                write_wrapped(printer, f" ({vat_badge})", line_width, strip_diacritics, encoding)
                            write_wrapped(printer, " Zapsán v živnostenském rejstříku", line_width, strip_diacritics, encoding)
                            raw_iban = (store_config.get('bankAccountIban') or store_config.get('bank_account_iban') or '').strip()
                            if raw_iban:
                                write_wrapped(printer, f" Účet/IBAN: {raw_iban}", line_width, strip_diacritics, encoding)

                            print_separator(printer, dash_line, sep_spacing)

                            # ODBĚRATEL Box
                            set_escpos_font(printer, font=base_font, bold=True, align='left')
                            write_receipt_text(printer, "ODBĚRATEL:\n", strip_diacritics, encoding)
                            set_escpos_font(printer, font=base_font, bold=False, align='left')
                            c_name = sale_data.get("customerName") or sale_data.get("customer_name") or "Firemní zákazník"
                            c_addr = sale_data.get("customerAddress") or sale_data.get("customer_address") or ""
                            c_ico = sale_data.get("customerIco") or sale_data.get("customer_ico") or ""
                            c_dic = sale_data.get("customerDic") or sale_data.get("customer_dic") or ""
                            write_wrapped(printer, f" {c_name}", line_width, strip_diacritics, encoding)
                            if c_addr:
                                write_wrapped(printer, f" {c_addr}", line_width, strip_diacritics, encoding)
                            id_line = f" IČO: {c_ico}"
                            if c_dic:
                                id_line += f" | DIČ: {c_dic}"
                            write_wrapped(printer, f"{id_line}", line_width, strip_diacritics, encoding)

                            print_separator(printer, dash_line, sep_spacing)

                            # Invoice Dates & Metadata
                            set_escpos_font(printer, font=base_font, bold=False, align='left')
                            vs_num = "".join(filter(str.isdigit, str(inv_num_val or receipt_num))) or receipt_num
                            write_label_value(printer, "Evidenční číslo:", receipt_num, line_width, strip_diacritics, encoding)
                            write_label_value(printer, "Variabilní symbol:", vs_num, line_width, strip_diacritics, encoding)

                            ts_val = str(sale_data.get("timestamp", ""))
                            if ts_val:
                                try:
                                    dt = _local_dt(ts_val)
                                    formatted_ts = dt.strftime("%d.%m.%Y %H:%M:%S")
                                    duzp_str = dt.strftime("%d.%m.%Y")
                                except Exception:
                                    formatted_ts = ts_val[:19].replace('T', ' ')
                                    duzp_str = formatted_ts[:10]
                            else:
                                formatted_ts = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
                                duzp_str = datetime.now().strftime("%d.%m.%Y")

                            write_label_value(printer, "Datum vystavení:", formatted_ts, line_width, strip_diacritics, encoding)
                            write_label_value(printer, "DUZP:", duzp_str, line_width, strip_diacritics, encoding)

                            pm_label = "HOTOVOST" if pm in ["CASH", "HOTOVOST"] else ("KARTA" if pm in ["CARD", "KARTA"] else ("KOMBINOVANÁ" if pm in ["SPLIT"] else "PŘEVOD"))
                            write_label_value(printer, "Forma úhrady:", f'{pm_label} (Uhrazeno)', line_width, strip_diacritics, encoding)

                            if is_refund and orig_num:
                                write_label_value(printer, "Původní faktura:", f'#{orig_num}', line_width, strip_diacritics, encoding)
                            if is_refund and refund_reason:
                                write_wrapped(printer, f"Důvod opravy: {refund_reason}", line_width, strip_diacritics, encoding)

                            print_separator(printer, separator, sep_spacing)

                            # Itemized Line Items for Invoice
                            inv_name_w, inv_qty_w, inv_vat_w, inv_price_w = receipt_columns(line_width, "invoice")
                            inv_vat_w = inv_vat_w if is_payer else 0
                            set_escpos_font(printer, font=base_font, bold=True, align='left')
                            inv_head = f"{'Položka':<{inv_name_w}} {'Ks':^{inv_qty_w}} "
                            if inv_vat_w:
                                inv_head += f"{'DPH':^{inv_vat_w}} "
                            write_receipt_text(printer, inv_head + f"{'Celk.':>{inv_price_w}}\n", strip_diacritics, encoding)
                            print_separator(printer, dash_line, sep_spacing)

                            for idx, item in enumerate(sale_data.get('items', [])):
                                qty = float(item.get('quantity', 1))
                                vat_rate = float(item.get('vat', 21))
                                tot_inc = line_totals[idx]
                                name_raw = str(item.get('name', 'Položka'))
                                unit_val = item.get('unit') or ('kg' if (item.get('is_weighted') or item.get('isWeighted')) else 'ks')
                                is_weighted = bool(item.get('is_weighted') or item.get('isWeighted') or (qty % 1 != 0) or (unit_val in ['kg', 'g']))
                                qty_str = f"{qty:.3f}{unit_val}" if is_weighted else (f"{int(qty)}" if qty % 1 == 0 else f"{qty:.2f}")
                                rows = format_item_row(name_raw, qty_str, f"{tot_inc:.2f}", (inv_name_w, inv_qty_w, inv_price_w),
                                                       line_width, f"{vat_rate:.0f}%", inv_vat_w)
                                if item_tall:
                                    set_line_spacing(printer, base_font, line_dots + FONT_HEIGHT_DOTS[base_font])
                                for left, right in rows:
                                    set_escpos_font(printer, font=base_font, bold=bold_items, double_height=item_tall, align='left')
                                    write_receipt_text(printer, left, strip_diacritics, encoding)
                                    set_escpos_font(printer, font=base_font, bold=bold_prices, double_height=item_tall, align='left')
                                    write_receipt_text(printer, right + "\n", strip_diacritics, encoding)
                                if item_tall:
                                    set_line_spacing(printer, base_font, line_dots)

                            set_escpos_font(printer, font=base_font, bold=False, align='left')

                        else:
                            # ==================== RETAIL RECEIPT LAYOUT ====================
                            if is_refund:
                                raw_title = f"STORNO DOKLAD č. {receipt_num}"
                            else:
                                raw_title = f"DAŇOVÝ DOKLAD č. {receipt_num}" if is_payer else f"ÚČTENKA č. {receipt_num}"
                            set_escpos_font(printer, font=base_font, bold=True, align='center')
                            if is_refund:  # D8: print the refund title in reverse (white on black)
                                reverse_print(printer, True)

                            if title_style == "framed":
                                box_line = "+" + "-" * (line_width - 2) + "+"
                                print_separator(printer, box_line, sep_spacing)
                                for title_line in wrap_text(raw_title, line_width - 2):
                                    write_receipt_text(printer, f"|{title_line.center(line_width - 2)}|\n", strip_diacritics, encoding)
                                print_separator(printer, box_line, sep_spacing)
                            elif title_style == "banner":
                                print_separator(printer, dash_line, sep_spacing)
                                if len(raw_title) + 6 <= line_width:
                                    write_receipt_text(printer, f"== {raw_title} ==\n", strip_diacritics, encoding)
                                else:  # no room for the decoration
                                    write_wrapped(printer, raw_title, line_width, strip_diacritics, encoding)
                                print_separator(printer, dash_line, sep_spacing)
                            elif title_style == "classic":
                                print_separator(printer, dash_line, sep_spacing)
                                write_wrapped(printer, raw_title, line_width, strip_diacritics, encoding)
                                print_separator(printer, dash_line, sep_spacing)
                            else:  # minimal
                                write_wrapped(printer, raw_title, line_width, strip_diacritics, encoding)

                            if is_refund:
                                reverse_print(printer, False)
                            set_escpos_font(printer, font=base_font, bold=False, align='center')
                            if is_refund and orig_num:
                                set_escpos_font(printer, font=base_font, bold=True, align='center')
                                write_wrapped(printer, f"Původní doklad: #{orig_num}", line_width, strip_diacritics, encoding)
                                set_escpos_font(printer, font=base_font, bold=False, align='center')
                            if is_refund and refund_reason:
                                write_wrapped(printer, f"Důvod: {refund_reason}", line_width, strip_diacritics, encoding)

                            ts_val = str(sale_data.get("timestamp", ""))
                            if ts_val:
                                try:
                                    formatted_ts = _local_dt(ts_val).strftime("%d.%m.%Y %H:%M:%S")
                                except Exception:
                                    formatted_ts = ts_val[:19].replace('T', ' ')
                            else:
                                formatted_ts = datetime.now().strftime("%d.%m.%Y %H:%M:%S")

                            set_escpos_font(printer, font=base_font, bold=False, align='left')
                            write_label_value(printer, "Datum a čas:", formatted_ts, line_width, strip_diacritics, encoding)

                            if show_cashier:
                                cashier_name = sale_data.get("cashier") or sale_data.get("cashierName") or "Pokladní"
                                write_label_value(printer, "Obsluha:", cashier_name, line_width, strip_diacritics, encoding)

                            set_escpos_font(printer, font=base_font, bold=False, align='center')
                            print_separator(printer, separator, sep_spacing)

                            # Items Table Header
                            name_w, qty_w, price_w = receipt_columns(line_width, "retail")

                            set_escpos_font(printer, font=base_font, bold=True, align='left')
                            write_receipt_text(printer, f"{'Položka':<{name_w}} {'Ks':^{qty_w}} {'Cena':>{price_w}}\n", strip_diacritics, encoding)
                            print_separator(printer, dash_line, sep_spacing)

                            # Line Items
                            for idx, item in enumerate(sale_data.get('items', [])):
                                qty = float(item.get('quantity', 1))
                                disc = float(item.get('discountPercent') or item.get('discount_percent') or 0)
                                tot = line_totals[idx]
                                tot_str = format_czk(tot)
                                name_raw = str(item.get('name', 'Položka'))
                                unit_val = item.get('unit') or ('kg' if (item.get('is_weighted') or item.get('isWeighted')) else 'ks')
                                is_weighted = bool(item.get('is_weighted') or item.get('isWeighted') or (qty % 1 != 0) or (unit_val in ['kg', 'g']))
                                qty_formatted = f"{qty:.3f}{unit_val}" if is_weighted else (f"{int(qty)}" if qty % 1 == 0 else f"{qty:.2f}")

                                if item_tall:
                                    set_line_spacing(printer, base_font, line_dots + FONT_HEIGHT_DOTS[base_font])
                                for left, right in format_item_row(name_raw, qty_formatted, tot_str, (name_w, qty_w, price_w), line_width):
                                    set_escpos_font(printer, font=base_font, bold=bold_items, double_height=item_tall, align='left')
                                    write_receipt_text(printer, left, strip_diacritics, encoding)
                                    set_escpos_font(printer, font=base_font, bold=bold_prices, double_height=item_tall, align='left')
                                    write_receipt_text(printer, right + "\n", strip_diacritics, encoding)
                                if item_tall:
                                    set_line_spacing(printer, base_font, line_dots)

                                # Sub-details in base_font (normal, indented)
                                set_escpos_font(printer, font=base_font, bold=False, align='left')
                                if show_sku and (item.get('barcode') or item.get('sku')):
                                    write_wrapped(printer, f"  Kód: {item.get('barcode') or item.get('sku')}", line_width, strip_diacritics, encoding)
                                # D3: qty × unit price whenever qty is not 1 (unconditional, as the old
                                # weighted-only line was); discount and DPH fold onto the same line,
                                # right-aligned, only in standard density.
                                detail_left = ""
                                if is_weighted or qty != 1:
                                    qty_disp = f"{qty:.3f} {unit_val}" if is_weighted else (f"{int(qty)}" if qty % 1 == 0 else f"{qty:.2f}")
                                    unit_price_str = format_czk(float(item.get('price', 0)))
                                    detail_left = f"  {qty_disp} × {unit_price_str}"
                                detail_right = ""
                                if item_density == "standard":
                                    if show_disc and disc > 0:
                                        detail_left += f" (-{disc:.0f}%)"
                                    if show_vat and is_payer:
                                        detail_right = f"DPH {item.get('vat', 21)}%"
                                if detail_left or detail_right:
                                    if detail_right and len(detail_left) + 1 + len(detail_right) < line_width:
                                        pad = line_width - len(detail_right)
                                        write_receipt_text(printer, f"{detail_left:<{pad}}{detail_right}\n", strip_diacritics, encoding)
                                    else:
                                        # no room to share the line: each part gets its own, never exceeding line_width
                                        if detail_left:
                                            write_receipt_text(printer, f"{detail_left}\n", strip_diacritics, encoding)
                                        if detail_right:
                                            write_receipt_text(printer, f"{detail_right:>{line_width}}\n", strip_diacritics, encoding)

                            set_escpos_font(printer, font=base_font, bold=False, align='left')

                        # ==================== HIGH-CONTRAST TOTAL BANNER ====================
                        set_escpos_font(printer, font=base_font, bold=False, align='left')
                        print_separator(printer, double_line, sep_spacing)

                        exact_total, cash_rounding, tot_val_num = receipt_totals(sale_data)
                        if cash_rounding != 0:
                            write_label_value(printer, "Mezisoučet:", format_czk(exact_total), line_width, strip_diacritics, encoding)
                            write_label_value(printer, "Zaokrouhlení:", ('+' if cash_rounding > 0 else '') + format_czk(cash_rounding), line_width, strip_diacritics, encoding)
                        tot_val_str = format_czk(tot_val_num)
                        tot_label = "CELKEM K VRÁCENÍ:" if is_refund else "CELKEM K ÚHRADĚ:"

                        # Unified crisp bold total: double height, and double width when it still fits (D1, D14)
                        total_half_fits = len(tot_label) + len(tot_val_str) + 1 <= line_width // 2
                        total_width = (line_width // 2) if total_half_fits else line_width
                        set_line_spacing(printer, base_font, line_dots + FONT_HEIGHT_DOTS[base_font])
                        set_escpos_font(printer, font=base_font, bold=bold_total, align='left',
                                        double_height=True, double_width=total_half_fits)
                        write_label_value(printer, tot_label, tot_val_str, total_width, strip_diacritics, encoding)
                        set_line_spacing(printer, base_font, line_dots)

                        set_escpos_font(printer, font=base_font, bold=False, align='left')
                        print_separator(printer, double_line, sep_spacing)

                        # ==================== PAYMENT & CASH DETAILS ====================
                        set_escpos_font(printer, font=base_font, bold=False, align='left')

                        pm_label = "HOTOVOST" if pm in ["CASH", "HOTOVOST"] else ("KARTA" if pm in ["CARD", "KARTA"] else ("KOMBINOVANÁ" if pm in ["SPLIT"] else "QR PLATBA"))
                        write_label_value(printer, "Způsob úhrady:", pm_label, line_width, strip_diacritics, encoding)

                        if pm in ["CASH", "HOTOVOST"]:
                            tend = float(sale_data.get("tenderedAmount") or sale_data.get("tendered_amount") or 0)
                            chg = float(sale_data.get("changeDue") or sale_data.get("change_due") or 0)
                            # A refund has no tendered cash; a reprint has no stored tendered amount.
                            if not is_refund and tend > 0:
                                write_label_value(printer, "Přijatá hotovost:", format_czk(tend), line_width, strip_diacritics, encoding)
                                write_label_value(printer, "Vrácená hotovost:", format_czk(chg), line_width, strip_diacritics, encoding)
                        elif pm == "SPLIT" and sale_data.get("splitDetails"):
                            split = sale_data.get("splitDetails")
                            c_part = float(split.get('cash') or 0)
                            k_part = float(split.get('card') or 0)
                            write_label_value(printer, "- Uhrazeno Hotově:", format_czk(c_part), line_width, strip_diacritics, encoding)
                            write_label_value(printer, "- Uhrazeno Kartou:", format_czk(k_part), line_width, strip_diacritics, encoding)

                        # ==================== REKAPITULACE DPH ====================
                        tax_summary = sale_data.get("taxSummary") or sale_data.get("tax_summary")
                        if tax_matrix_style != "none" and tax_summary and isinstance(tax_summary, dict) and is_payer:
                            set_escpos_font(printer, font=base_font, bold=False, align='left')
                            print_separator(printer, separator, sep_spacing)
                            set_escpos_font(printer, font=base_font, bold=True, align='left')
                            write_receipt_text(printer, "REKAPITULACE DPH:\n", strip_diacritics, encoding)
                            set_escpos_font(printer, font=base_font, bold=False, align='left')

                            rate_w, net_w, tax_w, gross_w = receipt_columns(line_width, "tax_recap")
                            head = f"{'Sazba':<{rate_w}} {'Základ':>{net_w}} {'Daň':>{tax_w}}"
                            if gross_w:
                                head += f" {'Celkem':>{gross_w}}"
                            write_receipt_text(printer, head + "\n", strip_diacritics, encoding)
                            print_separator(printer, dash_line, sep_spacing)
                            for t in tax_summary.values():
                                cells = [f"{float(t.get(key, 0)):.2f}".replace(".", ",") for key in ("net", "tax", "gross")[:3 if gross_w else 2]]
                                widths_ = (net_w, tax_w, gross_w)
                                if all(len(c) + 4 <= w for c, w in zip(cells, widths_)):
                                    cells = [f"{c} Kč" for c in cells]  # room for the currency, otherwise the bare number
                                row = f"{str(t.get('rate')) + '%':<{rate_w}}" + "".join(f" {c:>{w}}" for c, w in zip(cells, widths_))
                                write_receipt_text(printer, row + "\n", strip_diacritics, encoding)

                        # ==================== FISCAL EET BLOCK ====================
                        fik = sale_data.get("fik") or sale_data.get("fik_code")
                        bkp = sale_data.get("bkp") or sale_data.get("bkp_code")
                        pkp = sale_data.get("pkp") or sale_data.get("pkp_code")
                        if store_config.get("eetEnabled") and (fik or bkp or pkp):
                            set_escpos_font(printer, font=base_font, bold=False, align='center')
                            print_separator(printer, separator, sep_spacing)
                            set_escpos_font(printer, font=base_font, bold=True, align='center')
                            eet_title = "EET 2.0" if fik else "EET: čeká na odeslání"
                            write_wrapped(printer, eet_title, line_width, strip_diacritics, encoding)
                            set_escpos_font(printer, font=base_font, bold=False, align='left')
                            if fik:
                                write_wrapped(printer, "FIK:", line_width, strip_diacritics, encoding)
                                write_wrapped(printer, f"  {fik}", line_width, strip_diacritics, encoding)
                            if bkp:
                                write_wrapped(printer, "BKP:", line_width, strip_diacritics, encoding)
                                write_wrapped(printer, f"  {bkp}", line_width, strip_diacritics, encoding)
                            if pkp and not fik:
                                write_wrapped(printer, f"PKP: {pkp[:32]}...", line_width, strip_diacritics, encoding)

                        # ==================== QR CODE ====================
                        # D6: module size 4 (58mm) / 5 (80mm), up from the previous fixed 3. Not yet
                        # checked against a real printable-width budget; confirm it isn't clipped in Phase 6.
                        raw_iban = (store_config.get('bankAccountIban') or store_config.get('bank_account_iban') or '').replace(' ', '').upper()
                        store_name = store_config.get('storeName') or store_config.get('store_name') or 'VoltFlow POS'
                        if qr_type == "spayd" and raw_iban and raw_iban != 'CZ6508000000001234567890' and not is_refund:
                            tot_czk = float(sale_data.get('totalAmount', 0))
                            spayd_payload = build_spayd_payload(raw_iban, tot_czk, receipt_num, store_name)
                            set_escpos_font(printer, font=base_font, bold=False, align='center')
                            print_separator(printer, separator, sep_spacing)
                            set_escpos_font(printer, font=base_font, bold=True, align='center')
                            write_wrapped(printer, "QR PLATBA (PŘEVOD NA ÚČET)", line_width, strip_diacritics, encoding)
                            try:
                                if hasattr(printer, 'qr'):
                                    printer.qr(spayd_payload, size=(4 if is_58mm else 5), native=True)
                            except Exception as qr_err:
                                logger.warning(f"ESC/POS QR print note: {qr_err}")
                        elif qr_type == "url":
                            qr_url = store_config.get("receiptQrCodeUrl") or store_config.get("receipt_qr_code_url")
                            if qr_url:
                                set_escpos_font(printer, font=base_font, bold=False, align='center')
                                print_separator(printer, separator, sep_spacing)
                                set_escpos_font(printer, font=base_font, bold=True, align='center')
                                write_wrapped(printer, "ELEKTRONICKÁ ÚČTENKA", line_width, strip_diacritics, encoding)
                                try:
                                    if hasattr(printer, 'qr'):
                                        printer.qr(qr_url, size=(4 if is_58mm else 5))
                                except Exception as qr_err:
                                    logger.warning(f"ESC/POS QR print note: {qr_err}")

                        # ==================== BARCODE ====================
                        if show_barcode and receipt_num:
                            set_escpos_font(printer, font=base_font, bold=False, align='center')
                            print_separator(printer, separator, sep_spacing)
                            set_escpos_font(printer, font=base_font, bold=False, align='center')
                            try:
                                if hasattr(printer, 'barcode'):
                                    bc_width = 1 if (is_58mm and len(receipt_num) > BARCODE_58MM_WIDTH2_CHAR_LIMIT) else 2
                                    printer.barcode("{B" + receipt_num, 'CODE128', height=46, width=bc_width, pos='BELOW', align_ct=True)
                                else:
                                    write_wrapped(printer, f"||| {receipt_num} |||", line_width, strip_diacritics, encoding)
                            except Exception as bc_err:
                                logger.warning(f"ESC/POS Barcode print note: {bc_err}")
                                try:
                                    write_wrapped(printer, f"||| {receipt_num} |||", line_width, strip_diacritics, encoding)
                                except Exception:
                                    pass

                        # ==================== FOOTER & BRANDING ====================
                        set_escpos_font(printer, font=base_font, bold=False, align='center')
                        print_separator(printer, separator, sep_spacing)
                        if not show_barcode:
                            printer.text("\n")
                        footer_raw = store_config.get('receiptFooterLines') or store_config.get('receiptFooter') or "Děkujeme za Váš nákup!"
                        set_escpos_font(printer, font=base_font, bold=bold_footer, align='center')
                        for f_line in footer_raw.splitlines():
                            if f_line.strip():
                                write_wrapped(printer, f_line.strip(), line_width, strip_diacritics, encoding)

                        if show_branding:
                            set_escpos_font(printer, font=base_font, bold=False, align='center')
                            write_wrapped(printer, "Vystaveno v pokladním systému VoltFlow POS", line_width, strip_diacritics, encoding)

                        # Bottom feed before the cutter
                        for _ in range(bottom_margin):
                            printer.text("\n")

                        # Partial cut between copies or full cut at end
                        try:
                            if copy_idx < copies - 1:
                                printer.cut(mode='PART')
                            else:
                                if pm in ["CASH", "HOTOVOST", "SPLIT"] and open_drawer:
                                    kick_drawer(printer, drawer_pin)
                                # Use partial cut with minimal feed (GS V 65 2) or standard cut
                                try:
                                    if hasattr(printer, '_raw'):
                                        printer._raw(b'\x1dV\x41\x02')
                                    else:
                                        printer.cut()
                                except Exception:
                                    printer.cut()
                        except Exception:
                            pass

                    return {"success": True, "physical": True, "status": "PRINTED"}
                except Exception as print_exec_err:
                    logger.error(f"Error during ESC/POS print execution: {print_exec_err}")
                    return {"success": False, "physical": False, "status": "ERROR", "error": str(print_exec_err)}
                finally:
                    # Always reset (ESC @), even on error: an exception mid-job could otherwise leave the
                    # printer stuck in reverse-print mode (GS B) or the tightened line pitch (D8, D11).
                    end_job(printer)
                    try:
                        if hasattr(printer, 'close'):
                            printer.close()
                    except Exception:
                        pass

            # Simulation fallback when physical printer is not connected
            print(separator)
            print(f"--- PHYSICAL ESC/POS {paper_width}mm PRINT SIMULATION ---")
            if show_logo and logo_base64:
                print("[LOGO: Store Graphical Logo]")
            print(f"Store: {store_config.get('storeName')}")
            print(f"Receipt #: {sale_data.get('receiptNumber')}")
            print(f"Paper Width: {paper_width} mm ({line_width} chars/line)")
            print(f"Font Mode: {'compact (Font B)' if is_compact else 'standard (Font A)'}")
            print(f"Top Margin: {top_margin} lines | Bottom Margin: {bottom_margin} lines")
            print(f"Separator Style: {sep_style} | Title Style: {title_style}")
            print(f"Total Amount: {sale_data.get('totalAmount')} Kč")
            print(f"Payment Method: {sale_data.get('paymentMethod')}")
            print(separator)
            return {"success": True, "physical": False, "status": "SIMULATED"}

        except Exception as e:
            logger.error(f"Failed to print thermal receipt: {e}")
            return {"success": False, "physical": False, "status": "ERROR", "error": str(e)}

    def print_daily_summary(self, summary_data: dict, store_config: dict, open_drawer: bool = True) -> dict:
        """
        Prints a concise daily summary slip on thermal receipt paper
        and optionally kicks open the cash drawer for cash counting.
        """
        with _hardware_printer_lock:
            return self._do_print_daily_summary(summary_data, store_config, open_drawer)

    def _do_print_daily_summary(self, summary_data: dict, store_config: dict, open_drawer: bool = True) -> dict:
        paper_width = str(store_config.get("printerPaperWidth", store_config.get("printer_paper_width", "80"))).upper()
        is_58mm = paper_width in ["58", "48"]
        line_width = 32 if is_58mm else 48
        separator = "=" * line_width
        dash_line = "-" * line_width

        logger.info(f"Printing daily summary slip via {self.interface_type}")

        try:
            printer = self._get_printer_device("VoltFlow_POS_Daily_Summary")
            if printer:
                try:
                    # Job start: reset, codepage and the calibrated line pitch. The slip body used to sit
                    # inside an `except: pass` after charcode, so nothing printed (issue #0026).
                    begin_job(printer, store_config.get("receiptEncoding", "CP852"), "a", receipt_line_dots(store_config, "a"))

                    # Store Header
                    printer.set(align='center', font='a', width=1, height=1)
                    printer.text(f"{store_config.get('storeName', 'VoltFlow POS')}\n")
                    if store_config.get("street"):
                        printer.text(f"{store_config.get('street')}\n")
                    if store_config.get("city"):
                        printer.text(f"{store_config.get('city')}\n")
                    if store_config.get("ico"):
                        printer.text(f"ICO: {store_config.get('ico')}\n")

                    printer.text(f"{separator}\n")
                    printer.set(align='center', bold=True)
                    printer.text("DENNI PREHLED TRZEB / TONG KET\n")
                    printer.set(align='center', bold=False)
                    date_str = summary_data.get("date", datetime.now().strftime("%d.%m.%Y"))
                    time_str = summary_data.get("time", datetime.now().strftime("%H:%M"))
                    printer.text(f"Datum: {date_str}  Cas: {time_str}\n")
                    printer.text(f"{separator}\n")

                    # Grand Total
                    total_rev = float(summary_data.get("totalRevenue", 0.0))
                    printer.set(align='left', font='a', double_height=True)  # width/height need custom_size in python-escpos 3
                    printer.text(f"CELKEM: {total_rev:,.2f} Kc\n".replace(",", " "))
                    printer.set(align='left', font='a', normal_textsize=True)
                    printer.text(f"{dash_line}\n")

                    # Cash & Card Breakdown
                    cash_amt = float(summary_data.get("cashAmount", 0.0))
                    card_amt = float(summary_data.get("cardAmount", 0.0))
                    count = int(summary_data.get("salesCount", 0))

                    printer.text(f"Hotovost v pokladne: {cash_amt:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Platby kartou:       {card_amt:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Pocet uctenek:       {count}\n")
                    printer.text(f"{dash_line}\n")

                    # Cash Drawer Message & Cut
                    if open_drawer:
                        printer.text("Zasuvka otevrena pro prepocet.\n")
                    printer.text(f"{separator}\n\n\n")

                    printer.cut()
                    if open_drawer:
                        kick_drawer(printer, drawer_pin_from(store_config))

                    return {"success": True, "physical": True, "status": "PRINTED"}
                except Exception as print_err:
                    logger.warning(f"Error during physical daily summary print: {print_err}")
                    # A failure on a real printer is an error, not a simulation (same as receipts)
                    return {"success": False, "physical": False, "status": "ERROR", "error": str(print_err)}
                finally:
                    end_job(printer)  # restore the line pitch and reset, also after an error
                    try:
                        if hasattr(printer, 'close'):
                            printer.close()
                    except Exception:
                        pass

            # Simulation fallback
            total_rev = float(summary_data.get("totalRevenue", 0.0))
            cash_amt = float(summary_data.get("cashAmount", 0.0))
            card_amt = float(summary_data.get("cardAmount", 0.0))
            count = int(summary_data.get("salesCount", 0))

            print(separator)
            print("--- PHYSICAL ESC/POS DAILY SUMMARY SIMULATION ---")
            print(f"Store: {store_config.get('storeName', 'VoltFlow POS')}")
            print("DENNI PREHLED TRZEB")
            print(f"Total: {total_rev:.2f} Kc | Cash: {cash_amt:.2f} Kc | Card: {card_amt:.2f} Kc")
            print(f"Count: {count}")
            if open_drawer:
                print("--- CASH DRAWER OPEN SIGNAL SIMULATED ---")
            print(separator)

            return {"success": True, "physical": False, "status": "SIMULATED"}

        except Exception as e:
            logger.error(f"Failed to print daily summary: {e}")
            return {"success": False, "physical": False, "status": "ERROR", "error": str(e)}

    def print_cash_movement_slip(self, movement_data: dict, store_config: dict) -> dict:
        """Prints a physical 58mm/80mm thermal receipt for a cash drawer movement (Float In, Payout, Safe Drop)."""
        with _hardware_printer_lock:
            return self._do_print_cash_movement_slip(movement_data, store_config)

    def _do_print_cash_movement_slip(self, movement_data: dict, store_config: dict) -> dict:
        paper_width = str(store_config.get("printerPaperWidth", store_config.get("printer_paper_width", "80"))).upper()
        is_58mm = paper_width in ["58", "48"]
        line_width = 32 if is_58mm else 48
        separator = "=" * line_width
        dash_line = "-" * line_width

        m_type = str(movement_data.get("movement_type", "FLOAT_IN")).upper()
        amount = float(movement_data.get("amount", 0.0))
        reason = str(movement_data.get("reason", "") or "").strip()
        created_at = movement_data.get("created_at") or datetime.now().strftime("%d.%m.%Y %H:%M")
        shift_num = movement_data.get("shift_number", 1)

        type_labels = {
            "FLOAT_IN": "VKLAD DO POKLADNY",
            "PAYOUT": "VYBER Z POKLADNY (VYDAJ)",
            "SAFE_DROP": "ODVOD DO TREZORU"
        }
        type_title = type_labels.get(m_type, "POHYB HOTOVOSTI")

        logger.info(f"Printing cash movement slip ({m_type}: {amount:.2f} Kc) via {self.interface_type}")

        try:
            printer = self._get_printer_device("VoltFlow_POS_Cash_Movement")
            if printer:
                try:
                    # Job start: reset, codepage and the calibrated line pitch. The slip body used to sit
                    # inside an `except: pass` after charcode, so nothing printed (issue #0026).
                    begin_job(printer, store_config.get("receiptEncoding", "CP852"), "a", receipt_line_dots(store_config, "a"))

                    printer.set(align='center', font='a', width=1, height=1)
                    printer.text(f"{store_config.get('storeName', 'VoltFlow POS')}\n")
                    if store_config.get("street"):
                        printer.text(f"{store_config.get('street')}\n")
                    if store_config.get("city"):
                        printer.text(f"{store_config.get('city')}\n")
                    if store_config.get("ico"):
                        printer.text(f"ICO: {store_config.get('ico')}\n")

                    printer.text(f"{separator}\n")
                    printer.set(align='center', bold=True)
                    printer.text(f"{type_title}\n")
                    printer.set(align='center', bold=False)
                    printer.text(f"Smena c.: {shift_num}   Cas: {created_at}\n")
                    printer.text(f"{dash_line}\n")

                    sign_char = "+" if m_type == "FLOAT_IN" else "-"
                    printer.set(align='center', font='a', double_width=True, double_height=True, bold=True)
                    printer.text(f"{sign_char} {amount:,.2f} Kc\n".replace(",", " "))

                    printer.set(align='left', font='a', normal_textsize=True, bold=False)
                    if reason:
                        printer.text(f"Duvod: {reason}\n")
                    printer.text(f"{dash_line}\n")
                    printer.text("Podpis pokladnika:\n\n\n")
                    printer.text("...............................\n")
                    printer.text(f"{separator}\n\n\n")

                    printer.cut()
                    return {"success": True, "physical": True, "status": "PRINTED"}
                except Exception as print_err:
                    logger.warning(f"Error printing cash movement slip: {print_err}")
                    # A failure on a real printer is an error, not a simulation (same as receipts)
                    return {"success": False, "physical": False, "status": "ERROR", "error": str(print_err)}
                finally:
                    end_job(printer)  # restore the line pitch and reset, also after an error
                    try:
                        if hasattr(printer, 'close'):
                            printer.close()
                    except Exception:
                        pass

            # Simulation fallback
            print(separator)
            print(f"--- PHYSICAL ESC/POS CASH MOVEMENT SLIP ({type_title}) ---")
            print(f"Store: {store_config.get('storeName', 'VoltFlow POS')}")
            print(f"Amount: {amount:,.2f} Kc | Reason: {reason}")
            print(f"Shift: {shift_num} | Time: {created_at}")
            print(separator)
            return {"success": True, "physical": False, "status": "SIMULATED"}
        except Exception as e:
            logger.error(f"Failed to print cash movement slip: {e}")
            return {"success": False, "physical": False, "status": "ERROR", "error": str(e)}

    def print_z_report(self, z_report_data: dict, store_config: dict, open_drawer: bool = True) -> dict:
        """Prints official Z-Report thermal closing slip and optionally kicks open the cash drawer."""
        with _hardware_printer_lock:
            return self._do_print_z_report(z_report_data, store_config, open_drawer)

    def _do_print_z_report(self, z_report_data: dict, store_config: dict, open_drawer: bool = True) -> dict:
        paper_width = str(store_config.get("printerPaperWidth", store_config.get("printer_paper_width", "80"))).upper()
        is_58mm = paper_width in ["58", "48"]
        line_width = 32 if is_58mm else 48
        separator = "=" * line_width
        dash_line = "-" * line_width

        shift = z_report_data.get("shift", {})
        z_seq = z_report_data.get("z_seq", shift.get("z_seq", 1))
        shift_num = z_report_data.get("shift_number", shift.get("shift_number", 1))
        opened_at = shift.get("opened_at", "")
        closed_at = shift.get("closed_at", datetime.now().strftime("%d.%m.%Y %H:%M"))

        opening_cash = float(shift.get("opening_cash", 0.0))
        cash_sales = float(shift.get("total_cash_sales", 0.0))
        cash_rounding = float(shift.get("cash_rounding_total", 0.0))
        cash_refunds = float(shift.get("total_cash_refunds", 0.0))
        float_in = float(shift.get("float_in", 0.0))
        payouts = float(shift.get("payouts", 0.0))
        safe_drops = float(shift.get("safe_drops", 0.0))
        expected_cash = float(shift.get("expected_cash", 0.0))
        actual_cash = float(shift.get("actual_cash", 0.0))
        discrepancy = float(shift.get("discrepancy", 0.0))

        total_rev = float(z_report_data.get("total_revenue", 0.0))
        card_sales = float(z_report_data.get("card_sales", 0.0))
        qr_sales = float(z_report_data.get("qr_sales", 0.0))
        receipts_count = int(z_report_data.get("receipts_count", 0))

        logger.info(f"Printing Z-Report #{z_seq} (Shift #{shift_num}) via {self.interface_type}")

        try:
            printer = self._get_printer_device(f"VoltFlow_POS_Z_Report_{z_seq}")
            if printer:
                try:
                    # Job start: reset, codepage and the calibrated line pitch. The slip body used to sit
                    # inside an `except: pass` after charcode, so nothing printed (issue #0026).
                    begin_job(printer, store_config.get("receiptEncoding", "CP852"), "a", receipt_line_dots(store_config, "a"))

                    printer.set(align='center', font='a', width=1, height=1)
                    printer.text(f"{store_config.get('storeName', 'VoltFlow POS')}\n")
                    if store_config.get("street"):
                        printer.text(f"{store_config.get('street')}\n")
                    if store_config.get("city"):
                        printer.text(f"{store_config.get('city')}\n")
                    if store_config.get("ico"):
                        printer.text(f"ICO: {store_config.get('ico')}\n")

                    printer.text(f"{separator}\n")
                    printer.set(align='center', font='a', double_width=True, bold=True)
                    printer.text("DENNI Z-UZAVERKA\n")
                    printer.set(align='center', font='a', normal_textsize=True, bold=False)
                    printer.text(f"Z-Uzaverka c.: {z_seq:04d}   Smena c.: {shift_num}\n")
                    printer.text(f"Otevreno: {opened_at}\n")
                    printer.text(f"Uzavreno: {closed_at}\n")
                    printer.text(f"{separator}\n")

                    printer.set(align='center', bold=True)
                    printer.text("SOUHRN TRZEB SMENY\n")
                    printer.set(align='left', bold=False)
                    printer.text(f"Trzba celkem:       {total_rev:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Hotovost:           {cash_sales:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Platby kartou:      {card_sales:,.2f} Kc\n".replace(",", " "))
                    if qr_sales:
                        printer.text(f"QR platby:          {qr_sales:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Pocet uctenek:      {receipts_count}\n")
                    printer.text(f"{dash_line}\n")

                    printer.set(align='center', bold=True)
                    printer.text("STAV POKLADNY / ZASUVKY\n")
                    printer.set(align='left', bold=False)
                    printer.text(f"Pocatecni hotovost: {opening_cash:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Trzba hotovost (+): {cash_sales:,.2f} Kc\n".replace(",", " "))
                    if cash_rounding:
                        printer.text(f"  z toho zaokrouhl.: {cash_rounding:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Vratky hotovost (-):{cash_refunds:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Vklady (+):         {float_in:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Vybery (-):         {payouts:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Odvody trezor (-):  {safe_drops:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"{dash_line}\n")

                    printer.set(align='left', bold=True)
                    printer.text(f"Ocekavana hotovost: {expected_cash:,.2f} Kc\n".replace(",", " "))
                    printer.text(f"Skutecna hotovost:  {actual_cash:,.2f} Kc\n".replace(",", " "))

                    disc_label = "V PORADKU" if abs(discrepancy) < 0.01 else ("PREBYTEK" if discrepancy > 0 else "MANKO")
                    printer.text(f"Rozdil ({disc_label}): {discrepancy:,.2f} Kc\n".replace(",", " "))
                    printer.set(align='left', bold=False)
                    printer.text(f"{separator}\n")

                    notes = z_report_data.get("notes") or shift.get("notes")
                    if notes:
                        printer.text(f"Poznamka: {notes}\n{dash_line}\n")

                    printer.text("Podpis pokladnika / vedouciho:\n\n\n")
                    printer.text("...............................\n")
                    printer.text(f"{separator}\n\n\n")

                    printer.cut()
                    if open_drawer:
                        kick_drawer(printer, drawer_pin_from(store_config))

                    return {"success": True, "physical": True, "status": "PRINTED"}
                except Exception as print_err:
                    logger.warning(f"Error printing Z-Report: {print_err}")
                    # A failure on a real printer is an error, not a simulation (same as receipts)
                    return {"success": False, "physical": False, "status": "ERROR", "error": str(print_err)}
                finally:
                    end_job(printer)  # restore the line pitch and reset, also after an error
                    try:
                        if hasattr(printer, 'close'):
                            printer.close()
                    except Exception:
                        pass

            # Simulation fallback
            print(separator)
            print(f"--- PHYSICAL ESC/POS Z-REPORT #{z_seq:04d} SIMULATION ---")
            print(f"Store: {store_config.get('storeName', 'VoltFlow POS')}")
            print(f"Expected: {expected_cash:,.2f} Kc | Actual: {actual_cash:,.2f} Kc | Discrepancy: {discrepancy:,.2f} Kc")
            print(f"Total Revenue: {total_rev:,.2f} Kc | Sales count: {receipts_count}")
            if open_drawer:
                print("--- CASH DRAWER OPEN SIGNAL SIMULATED ---")
            print(separator)

            return {"success": True, "physical": False, "status": "SIMULATED"}
        except Exception as e:
            logger.error(f"Failed to print Z-Report: {e}")
            return {"success": False, "physical": False, "status": "ERROR", "error": str(e)}


    def open_cash_drawer(self, store_config: dict = None) -> dict:
        """
        Sends pulse signal to thermal printer cash drawer RJ11/RJ12 port to kick the drawer open.
        """
        with _hardware_printer_lock:
            return self._do_open_cash_drawer(store_config)

    def _do_open_cash_drawer(self, store_config: dict = None) -> dict:
        logger.info(f"Opening cash drawer via printer interface {self.interface_type}")
        drawer_pin = drawer_pin_from(store_config or {})
        try:
            printer = self._get_printer_device("VoltFlow_POS_Drawer_Kick")
            if printer:
                try:
                    kick_drawer(printer, drawer_pin)
                    return {"success": True, "physical": True, "status": "OPENED"}
                except Exception as kick_err:
                    logger.warning(f"Cash drawer kick warning: {kick_err}")
                finally:
                    try:
                        if hasattr(printer, 'close'):
                            printer.close()
                    except Exception:
                        pass

            # Direct Windows spooler pulse fallback if escpos device was unavailable
            if os.name == 'nt' and not self._is_simulated():
                try:
                    import win32print
                    target_name = self.address
                    if not target_name or target_name.startswith('/dev/'):
                        try:
                            target_name = win32print.GetDefaultPrinter()
                        except Exception:
                            target_name = ""
                    if not target_name:
                        try:
                            installed = [p[2] for p in win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)]
                            pos_prn = [p for p in installed if any(k in p.upper() for k in ["EPSON", "RECEIPT", "POS", "THERMAL", "TM-T", "STAR"])]
                            if pos_prn:
                                target_name = pos_prn[0]
                        except Exception:
                            pass
                    if target_name:
                        logger.info(f"Opening cash drawer via direct win32print raw pulse to '{target_name}'")
                        h = win32print.OpenPrinter(target_name)
                        try:
                            win32print.StartDocPrinter(h, 1, ("VoltFlow_POS_Drawer_Kick", None, "RAW"))
                            win32print.StartPagePrinter(h)
                            win32print.WritePrinter(h, b'\x1b\x70' + bytes([1 if drawer_pin == 5 else 0]) + b'\x19\xfa')
                            win32print.EndPagePrinter(h)
                            win32print.EndDocPrinter(h)
                            return {"success": True, "physical": True, "status": "OPENED"}
                        finally:
                            win32print.ClosePrinter(h)
                except Exception as direct_kick_err:
                    logger.warning(f"Direct win32print drawer kick failed: {direct_kick_err}")

            print("--- CASH DRAWER OPEN SIGNAL SIMULATED ---")
            return {"success": True, "physical": False, "status": "SIMULATED"}
        except Exception as err:
            logger.error(f"Failed to open cash drawer: {err}")
            return {"success": False, "physical": False, "status": "ERROR", "error": str(err)}

    def print_ruler(self, store_config: dict) -> dict:
        """Prints a numbered column ruler in Font A and Font B so the real column count can be read off (D15)."""
        with _hardware_printer_lock:
            return self._do_print_ruler(store_config)

    def _do_print_ruler(self, store_config: dict) -> dict:
        paper_width = str(store_config.get("printerPaperWidth", store_config.get("printer_paper_width", "80"))).upper()
        is_58mm = paper_width in ["58", "48"]
        configured_cols = store_config.get("receiptLineColumns") or store_config.get("receipt_line_columns")
        try:
            configured_cols = int(configured_cols)
        except (ValueError, TypeError):
            configured_cols = 42 if is_58mm else 48

        try:
            printer = self._get_printer_device("VoltFlow_POS_Ruler")
            if printer:
                try:
                    begin_job(printer, store_config.get("receiptEncoding", "CP852"))
                    print_ruler(printer, configured_cols, store_config)
                    printer.cut()
                    end_job(printer)
                    return {"success": True, "physical": True, "status": "PRINTED"}
                finally:
                    try:
                        if hasattr(printer, 'close'):
                            printer.close()
                    except Exception:
                        pass

            print(f"--- COLUMN RULER SIMULATION ({configured_cols} cols) ---")
            return {"success": True, "physical": False, "status": "SIMULATED"}
        except Exception as err:
            logger.error(f"Failed to print ruler: {err}")
            return {"success": False, "physical": False, "status": "ERROR", "error": str(err)}

    def print_barcode_label(self, item_data: dict, store_config: dict, copies: int = 1, validity_date: Optional[str] = None) -> dict:
        """
        Prints one or more physical ESC/POS thermal barcode shelf labels.
        Each label contains store name, item name, price, native hardware barcode, and code text.
        """
        with _hardware_printer_lock:
            return self._do_print_barcode_label(item_data, store_config, copies, validity_date)

    def _do_print_barcode_label(self, item_data: dict, store_config: dict, copies: int = 1, validity_date: Optional[str] = None) -> dict:
        copies = max(1, min(100, int(copies or 1)))
        store_name = store_config.get("storeName", store_config.get("store_name", "VoltFlow POS"))
        item_name = item_data.get("name", "Položka")
        price = float(item_data.get("price", 0.0))
        vat = item_data.get("vat", 21)
        barcode_val = str(item_data.get("barcode") or item_data.get("id") or "").strip()
        unit = item_data.get("unit") or ("kg" if (item_data.get("is_weighted") or item_data.get("isWeighted")) else "ks")
        is_weighted = bool(item_data.get("is_weighted") or item_data.get("isWeighted") or unit in ["kg", "g"])

        # Determine date of price validity: Platnost od: DD.MM.YYYY
        val_date_raw = validity_date or item_data.get("validityDate") or item_data.get("validity_date")
        if val_date_raw:
            try:
                if "." in str(val_date_raw) and len(str(val_date_raw).split(".")) == 3:
                    validity_str = str(val_date_raw).strip()
                else:
                    dt = datetime.fromisoformat(str(val_date_raw).replace("Z", "+00:00"))
                    validity_str = dt.strftime("%d.%m.%Y")
            except Exception:
                validity_str = str(val_date_raw).strip()
        else:
            validity_str = datetime.now().strftime("%d.%m.%Y")

        logger.info(f"Printing {copies} barcode label(s) for '{item_name}' (barcode: {barcode_val}) via {self.interface_type}")

        try:
            printer = self._get_printer_device("VoltFlow_POS_Label_Print")

            if printer:
                try:

                    for _ in range(copies):
                        printer.set(align='center', font='a')
                        if store_name:
                            printer.text(f"{store_name}\n")
                        
                        # Product Name bold
                        printer.set(align='center', bold=True, double_height=True, double_width=False)
                        printer.text(f"{item_name}\n")

                        # Price prominent
                        printer.set(align='center', bold=True, double_height=True, double_width=True)
                        printer.text(f"{price:.2f} Kč\n")

                        # Unit and weighted price reference
                        printer.set(align='center', font='b')
                        printer.text(f"1 {unit}\n")
                        if is_weighted:
                            printer.text(f"Cena za 1 kg: {price:.2f} Kč\n")

                        # Barcode
                        printer.set(align='center')
                        if barcode_val:
                            # Use EAN13 if 12 or 13 digits, else CODE128
                            if barcode_val.isdigit() and len(barcode_val) in [12, 13]:
                                btype = 'EAN13'
                            else:
                                btype = 'CODE128'
                            try:
                                printer.barcode(barcode_val, btype, height=64, width=2, pos='BELOW', font='A')
                            except Exception as bc_err:
                                logger.warning(f"Native barcode command failed: {bc_err}, falling back to text")
                                printer.text(f"* {barcode_val} *\n")
                        
                        printer.set(align='center', font='b')
                        printer.text(f"DPH {vat}%\n")
                        printer.text(f"Platnost od: {validity_str}\n")
                        printer.text("\n\n")
                        printer.cut()

                    return {"success": True, "physical": True, "status": "PRINTED", "copies": copies, "validityDate": validity_str, "unit": unit, "isWeighted": is_weighted}
                finally:
                    try:
                        if hasattr(printer, 'close'):
                            printer.close()
                    except Exception:
                        pass

            sim_str = f"--- BARCODE LABEL SIMULATED: {item_name} | {price:.2f} Kč | 1 {unit}"
            if is_weighted:
                sim_str += f" | Cena za 1 kg: {price:.2f} Kč"
            sim_str += f" | Platnost od: {validity_str} | {barcode_val} (x{copies}) ---"
            print(sim_str)
            return {"success": True, "physical": False, "status": "SIMULATED", "copies": copies, "validityDate": validity_str, "unit": unit, "isWeighted": is_weighted}
        except Exception as err:
            logger.error(f"Failed to print barcode label: {err}")
            return {"success": False, "physical": False, "status": "ERROR", "error": str(err)}

    def print_write_off_protocol(self, protocol_data: dict, store_config: dict) -> dict:
        """
        Prints a formal stock write-off & liquidation protocol slip (§ 25 ZoÚ / § 77, 78 ZDPH).
        Includes protocol number, date, responsible person, reason, item table, tax deductible status,
        and employee signature line.
        """
        with _hardware_printer_lock:
            return self._do_print_write_off_protocol(protocol_data, store_config)

    def _do_print_write_off_protocol(self, protocol_data: dict, store_config: dict) -> dict:
        paper_width = str(store_config.get("printerPaperWidth", store_config.get("printer_paper_width", "80"))).upper()
        is_58mm = paper_width in ["58", "48"]
        line_width = 32 if is_58mm else 48
        name_width = 16 if is_58mm else 26

        sep_line = "-" * line_width
        double_line = "=" * line_width
        encoding = store_config.get("receiptEncoding", "CP852")
        strip_diacritics = bool(store_config.get("stripDiacritics", False))

        store_name = store_config.get("storeName") or store_config.get("store_name") or "VoltFlow POS"
        store_ico = store_config.get("ico") or ""
        protocol_num = protocol_data.get("protocol_number") or protocol_data.get("protocolNumber") or "ODP-XXXX"
        reason = protocol_data.get("reason", "EXSPIRACE")
        reason_labels = {
            "EXSPIRACE": "Exspirace (Projité zboží)",
            "ZKAZA": "Zkáza / Poškození",
            "ROZBITI": "Rozbití při manipulaci",
            "KRADEZ": "Krádež / Nezjištěné manko",
            "OTHER": "Jiné důvody"
        }
        reason_desc = reason_labels.get(reason, reason)
        person = protocol_data.get("responsible_person") or protocol_data.get("responsiblePerson") or "Obsluha pokladny"
        is_deductible = bool(protocol_data.get("is_tax_deductible", protocol_data.get("isTaxDeductible", True)))
        vat_adjust = bool(protocol_data.get("vat_adjustment_required", protocol_data.get("vatAdjustmentRequired", False)))
        total_cost = float(protocol_data.get("total_cost_value", protocol_data.get("totalCostValue", 0.0)))
        total_retail = float(protocol_data.get("total_retail_value", protocol_data.get("totalRetailValue", 0.0)))
        items = protocol_data.get("items", [])

        ts_raw = protocol_data.get("timestamp")
        try:
            ts = _local_dt(ts_raw) if isinstance(ts_raw, (str, datetime)) else datetime.now()
            date_str = ts.strftime("%d.%m.%Y %H:%M")
        except Exception:
            date_str = str(ts_raw or "")

        logger.info(f"Printing write-off protocol slip {protocol_num} via {self.interface_type}")

        printer = self._get_printer_device(f"VoltFlow_POS_WriteOff_{protocol_num}")

        if printer:
            try:
                try:
                    if hasattr(printer, 'charcode'):
                        printer.charcode(encoding if encoding in ['CP852', 'CP1250'] else 'CP852')
                except Exception:
                    pass

                # Header
                printer.set(align='center', font='a', bold=True)
                write_receipt_text(printer, f"{store_name}\n", strip_diacritics, encoding)
                if store_ico:
                    printer.set(align='center', font='b')
                    write_receipt_text(printer, f"IČO: {store_ico}\n", strip_diacritics, encoding)

                printer.text(double_line + "\n")
                printer.set(align='center', bold=True, double_height=True)
                write_receipt_text(printer, "PROTOKOL O LIKVIDACI\n", strip_diacritics, encoding)
                printer.set(align='center', bold=True)
                write_receipt_text(printer, "A ODPISU ZÁSOB (§ 25 ZoÚ)\n", strip_diacritics, encoding)
                printer.set(align='center', font='a', bold=True)
                write_receipt_text(printer, f"Číslo dokladu: {protocol_num}\n", strip_diacritics, encoding)
                printer.text(sep_line + "\n")

                # Meta details
                printer.set(align='left', font='a')
                write_receipt_text(printer, f"Datum: {date_str}\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"Důvod: {reason_desc}\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"Odpovědná osoba: {person}\n", strip_diacritics, encoding)

                # Items table header
                printer.text(sep_line + "\n")
                if is_58mm:
                    printer.set(align='left', font='b', bold=True)
                    write_receipt_text(printer, f"{'POLOŽKA':<16}{'MN.':>6}{'CENA':>10}\n", strip_diacritics, encoding)
                else:
                    printer.set(align='left', font='a', bold=True)
                    write_receipt_text(printer, f"{'POLOŽKA':<24}{'MNOŽSTVÍ':>10}{'NÁKUP CELK.':>14}\n", strip_diacritics, encoding)
                printer.text(sep_line + "\n")

                # Items rows
                printer.set(align='left', font='b' if is_58mm else 'a')
                for it in items:
                    p_name = (it.get("preset_name") or it.get("presetName") or "Položka")[:name_width]
                    qty = float(it.get("quantity", 0))
                    unit = it.get("unit", "ks")
                    cost_tot = float(it.get("total_cost", it.get("totalCost", 0)))
                    qty_str = f"{qty:g} {unit}"
                    cost_str = f"{cost_tot:.2f} Kč"

                    if is_58mm:
                        line = f"{p_name:<16}{qty_str:>6}{cost_str:>10}\n"
                    else:
                        line = f"{p_name:<24}{qty_str:>10}{cost_str:>14}\n"
                    write_receipt_text(printer, line, strip_diacritics, encoding)

                printer.text(sep_line + "\n")

                # Totals & Accounting evaluation
                printer.set(align='left', font='a', bold=True)
                write_receipt_text(printer, f"Nákupní hodnota celkem: {total_cost:.2f} Kč\n", strip_diacritics, encoding)
                printer.set(align='left', font='b')
                write_receipt_text(printer, f"Prodejní hodnota s DPH: {total_retail:.2f} Kč\n", strip_diacritics, encoding)
                printer.text(sep_line + "\n")

                # Tax evaluation notice
                printer.set(align='left', font='a', bold=True)
                if is_deductible:
                    write_receipt_text(printer, "DAŇOVÝ REŽIM: DAŇOVĚ UZNATELNÝ\n", strip_diacritics, encoding)
                    printer.set(align='left', font='b')
                    write_receipt_text(printer, "(Přirozený úbytek v normě dle § 25 odst. 2 ZoÚ)\n", strip_diacritics, encoding)
                else:
                    write_receipt_text(printer, "DAŇOVÝ REŽIM: NEDAŇOVÝ ODPIS / MANKO\n", strip_diacritics, encoding)
                    printer.set(align='left', font='b')
                    if vat_adjust:
                        write_receipt_text(printer, "⚠️ Nutná korekce odpočtu DPH dle § 77/78 ZDPH!\n", strip_diacritics, encoding)

                printer.text(double_line + "\n")
                printer.set(align='left', font='b')
                write_receipt_text(printer, "\n\nPodpis odpovědné osoby: ........................\n\n", strip_diacritics, encoding)
                write_receipt_text(printer, "Schválil (vedoucí prodejny): ....................\n\n", strip_diacritics, encoding)

                printer.text("\n\n")
                printer.cut()

                return {
                    "success": True,
                    "physical": True,
                    "status": "PRINTED",
                    "protocol_number": protocol_num
                }
            finally:
                try:
                    if hasattr(printer, 'close'):
                        printer.close()
                except Exception:
                    pass

        # Simulation fallback
        sim_str = f"=== WRITE-OFF PROTOCOL SIMULATED: {protocol_num} | {reason_desc} | Nákup: {total_cost:.2f} Kč | Deductible: {is_deductible} ==="
        print(sim_str)
        return {
            "success": True,
            "physical": False,
            "status": "SIMULATED",
            "protocol_number": protocol_num
        }

    def print_inventory_protocol(self, protocol_data: dict, store_config: dict) -> dict:
        """
        Prints a formal physical stock inventory protocol slip (§ 29, 30 ZoÚ).
        Includes protocol number, date, responsible person, item discrepancy list,
        surplus/shortage summary, and employee signature lines.
        """
        with _hardware_printer_lock:
            return self._do_print_inventory_protocol(protocol_data, store_config)

    def _do_print_inventory_protocol(self, protocol_data: dict, store_config: dict) -> dict:
        paper_width = str(store_config.get("printerPaperWidth", store_config.get("printer_paper_width", "80"))).upper()
        is_58mm = paper_width in ["58", "48"]
        line_width = 32 if is_58mm else 48
        name_width = 16 if is_58mm else 24

        sep_line = "-" * line_width
        double_line = "=" * line_width
        encoding = store_config.get("receiptEncoding", "CP852")
        strip_diacritics = bool(store_config.get("stripDiacritics", False))

        store_name = store_config.get("storeName") or store_config.get("store_name") or "VoltFlow POS"
        store_ico = store_config.get("ico") or ""
        protocol_num = protocol_data.get("protocol_number") or protocol_data.get("protocolNumber") or "INV-XXXX"
        person = protocol_data.get("responsible_person") or protocol_data.get("responsiblePerson") or "Komise / Vedoucí prodejny"
        total_items = protocol_data.get("total_items_counted", 0)
        total_surplus = float(protocol_data.get("total_surplus_value", protocol_data.get("totalSurplusValue", 0.0)))
        total_shortage = float(protocol_data.get("total_shortage_value", protocol_data.get("totalShortageValue", 0.0)))
        net_diff = total_surplus - total_shortage
        items = protocol_data.get("items", [])

        ts_raw = protocol_data.get("timestamp")
        try:
            ts = _local_dt(ts_raw) if isinstance(ts_raw, (str, datetime)) else datetime.now()
            date_str = ts.strftime("%d.%m.%Y %H:%M")
        except Exception:
            date_str = str(ts_raw or "")

        logger.info(f"Printing inventory audit protocol slip {protocol_num} via {self.interface_type}")

        printer = self._get_printer_device(f"VoltFlow_Inventory_{protocol_num}")

        if printer:
            try:
                if hasattr(printer, 'charcode'):
                    printer.charcode(encoding if encoding in ['CP852', 'CP1250'] else 'CP852')
            except Exception:
                pass

            try:
                printer.set(align='center', font='a', width=1, height=1, bold=True)
                write_receipt_text(printer, f"{store_name}\n", strip_diacritics, encoding)
                if store_ico:
                    printer.set(align='center', font='a', width=1, height=1, bold=False)
                    write_receipt_text(printer, f"IČO: {store_ico}\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"{double_line}\n", strip_diacritics, encoding)

                printer.set(align='center', font='a', width=2, height=1, bold=True)
                write_receipt_text(printer, "PROTOKOL O INVENTUŘE\n", strip_diacritics, encoding)
                printer.set(align='center', font='a', width=1, height=1, bold=False)
                write_receipt_text(printer, f"č. {protocol_num} (§ 29, 30 ZoÚ)\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"{double_line}\n", strip_diacritics, encoding)

                printer.set(align='left', font='a', width=1, height=1, bold=False)
                write_receipt_text(printer, f"Datum a čas:  {date_str}\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"Odpov. osoba: {person}\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"Položek celk: {total_items}\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"{sep_line}\n", strip_diacritics, encoding)

                for it in items:
                    p_name = it.get("preset_name") or it.get("presetName") or "Neznámá"
                    diff = float(it.get("difference", 0.0))
                    phys = float(it.get("physical_quantity", it.get("physicalQuantity", 0.0)))
                    sys_q = float(it.get("system_quantity", it.get("systemQuantity", 0.0)))
                    unit = it.get("unit", "ks")
                    cost_imp = float(it.get("total_cost_impact", it.get("totalCostImpact", 0.0)))

                    diff_str = f"+{diff:.1f}" if diff > 0 else f"{diff:.1f}"
                    printer.set(align='left', font='a', bold=True)
                    write_receipt_text(printer, f"{p_name[:name_width]}\n", strip_diacritics, encoding)
                    printer.set(align='left', font='a', bold=False)
                    line_detail = f"  Evid:{sys_q:.1f} Fyz:{phys:.1f} Diff:{diff_str}{unit} ({cost_imp:+.2f} Kc)\n"
                    write_receipt_text(printer, line_detail, strip_diacritics, encoding)

                write_receipt_text(printer, f"{sep_line}\n", strip_diacritics, encoding)
                printer.set(align='left', font='a', bold=False)
                write_receipt_text(printer, f"Celkový přebytek:  +{total_surplus:.2f} Kč\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"Celkové manko:     -{total_shortage:.2f} Kč\n", strip_diacritics, encoding)
                printer.set(align='left', font='a', bold=True)
                write_receipt_text(printer, f"Čistá bilance:     {net_diff:+.2f} Kč\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"{double_line}\n\n", strip_diacritics, encoding)

                write_receipt_text(printer, "Podpis odpovědné osoby: ...................\n\n", strip_diacritics, encoding)
                printer.cut()
                return {
                    "success": True,
                    "physical": True,
                    "status": "PRINTED",
                    "protocol_number": protocol_num
                }
            finally:
                try:
                    if hasattr(printer, 'close'):
                        printer.close()
                except Exception:
                    pass

        sim_str = f"=== INVENTORY PROTOCOL SIMULATED: {protocol_num} | Položek: {total_items} | Přebytek: +{total_surplus:.2f} Kč | Manko: -{total_shortage:.2f} Kč ==="
        print(sim_str)
        return {
            "success": True,
            "physical": False,
            "status": "SIMULATED",
            "protocol_number": protocol_num
        }

    def print_tax_report(self, report_type: str, report_data: dict, store_config: dict) -> dict:
        """
        Prints thermal summary of DPFO (Příloha č. 1) or VAT statement (DPH Přehled)
        on 80mm or 58mm thermal receipt paper.
        """
        with _hardware_printer_lock:
            return self._do_print_tax_report(report_type, report_data, store_config)

    def _do_print_tax_report(self, report_type: str, report_data: dict, store_config: dict) -> dict:
        paper_width = str(store_config.get("printerPaperWidth", store_config.get("printer_paper_width", "80"))).upper()
        is_58mm = paper_width in ["58", "48"]
        line_width = 32 if is_58mm else 48
        sep_line = "-" * line_width
        double_line = "=" * line_width
        encoding = store_config.get("receiptEncoding", "CP852")
        strip_diacritics = bool(store_config.get("stripDiacritics", False))

        store_name = store_config.get("storeName") or store_config.get("store_name") or "VoltFlow POS"
        store_ico = store_config.get("ico") or ""
        store_dic = store_config.get("dic") or ""
        year = report_data.get("year", datetime.now().year)

        logger.info(f"Printing tax report '{report_type}' for year {year} via {self.interface_type}")

        printer = self._get_printer_device(f"VoltFlow_TaxReport_{report_type}_{year}")

        if printer:
            try:
                if hasattr(printer, 'charcode'):
                    printer.charcode(encoding if encoding in ['CP852', 'CP1250'] else 'CP852')
            except Exception:
                pass

            try:
                # Store Header
                printer.set(align='center', font='a', width=1, height=1, bold=True)
                write_receipt_text(printer, f"{store_name}\n", strip_diacritics, encoding)
                id_str = f"IČO: {store_ico}" + (f"  DIČ: {store_dic}" if store_dic else "")
                if id_str.strip():
                    printer.set(align='center', font='a', width=1, height=1, bold=False)
                    write_receipt_text(printer, f"{id_str}\n", strip_diacritics, encoding)
                write_receipt_text(printer, f"{double_line}\n", strip_diacritics, encoding)

                if report_type == "dpfo":
                    # DPFO Příloha č. 1 Slip
                    printer.set(align='center', font='a', width=1, height=1, bold=True)
                    write_receipt_text(printer, "VÝKAZ PRO DPFO - PŘÍLOHA 1\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"Zdaňovací období: ROK {year}\n", strip_diacritics, encoding)
                    printer.set(align='center', font='a', width=1, height=1, bold=False)
                    write_receipt_text(printer, "Druh činnosti: Maloobchod (§ 7)\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"{double_line}\n", strip_diacritics, encoding)

                    inc = float(report_data.get("taxable_income", 0.0))
                    exp = float(report_data.get("tax_deductible_expenses", 0.0))
                    base = float(report_data.get("net_tax_base", 0.0))
                    p_inv = float(report_data.get("inventory_purchases", 0.0))
                    p_op = float(report_data.get("operating_expenses", 0.0))

                    printer.set(align='left', font='a', width=1, height=1, bold=True)
                    write_receipt_text(printer, "1. PŘÍJMY A VÝDAJE (§ 7b ZDP):\n", strip_diacritics, encoding)
                    printer.set(align='left', font='a', width=1, height=1, bold=False)
                    write_receipt_text(printer, f" Zdanitelné příjmy:  {inc:>12.2f} Kč\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f" Uznatelné výdaje:   {exp:>12.2f} Kč\n", strip_diacritics, encoding)
                    if p_inv > 0:
                        write_receipt_text(printer, f"  - Nákup zásob:     {p_inv:>12.2f} Kč\n", strip_diacritics, encoding)
                    if p_op > 0:
                        write_receipt_text(printer, f"  - Provozní výdaje: {p_op:>12.2f} Kč\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"{sep_line}\n", strip_diacritics, encoding)
                    printer.set(align='left', font='a', width=1, height=1, bold=True)
                    write_receipt_text(printer, f" DÍLČÍ ZÁKLAD DANĚ:  {base:>12.2f} Kč\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"{sep_line}\n", strip_diacritics, encoding)

                    # Table D Inventory Rollback
                    b_inv = float(report_data.get("beginning_inventory", 0.0))
                    e_inv = float(report_data.get("ending_inventory", 0.0))
                    c_inv = float(report_data.get("inventory_change", 0.0))
                    w_inv = float(report_data.get("inventory_write_offs", 0.0))

                    write_receipt_text(printer, "2. TABULKA D - ZÁSOBY (§ 7b/1):\n", strip_diacritics, encoding)
                    printer.set(align='left', font='a', width=1, height=1, bold=False)
                    write_receipt_text(printer, f" Stav k 1.1.{year}:    {b_inv:>12.2f} Kč\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f" Stav k 31.12.{year}:  {e_inv:>12.2f} Kč\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f" Změna stavu zásob:  {c_inv:>+12.2f} Kč\n", strip_diacritics, encoding)
                    if w_inv > 0:
                        write_receipt_text(printer, f" Manka a škody:      {w_inv:>12.2f} Kč\n", strip_diacritics, encoding)

                else:
                    # VAT Overview Slip
                    period = report_data.get("period", "FULL_YEAR")
                    printer.set(align='center', font='a', width=1, height=1, bold=True)
                    write_receipt_text(printer, "PŘEHLED DPH (DPH PŘIZNÁNÍ)\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"Období: {period} / Rok {year}\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"{double_line}\n", strip_diacritics, encoding)

                    out_vat = report_data.get("output_vat", {})
                    in_vat = report_data.get("input_vat", {})
                    net_liab = float(report_data.get("net_vat_liability", 0.0))

                    r21 = out_vat.get("rate_21", {})
                    r12 = out_vat.get("rate_12", {})
                    r0 = out_vat.get("rate_0", {})
                    tot_out = float(out_vat.get("total_output_tax", 0.0))
                    tot_in = float(in_vat.get("total_input_tax", 0.0))

                    printer.set(align='left', font='a', width=1, height=1, bold=True)
                    write_receipt_text(printer, "1. DAŇ NA VÝSTUPU (TRŽBY):\n", strip_diacritics, encoding)
                    printer.set(align='left', font='a', width=1, height=1, bold=False)
                    write_receipt_text(printer, f" Základ 21%: {float(r21.get('base', 0)):>9.2f} | Daň: {float(r21.get('tax', 0)):>8.2f}\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f" Základ 12%: {float(r12.get('base', 0)):>9.2f} | Daň: {float(r12.get('tax', 0)):>8.2f}\n", strip_diacritics, encoding)
                    if float(r0.get('base', 0)) > 0:
                        write_receipt_text(printer, f" Osvobozeno 0%:       {float(r0.get('base', 0)):>12.2f} Kč\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"{sep_line}\n", strip_diacritics, encoding)
                    printer.set(align='left', font='a', width=1, height=1, bold=True)
                    write_receipt_text(printer, f" CELKEM VÝSTUP:      {tot_out:>12.2f} Kč\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"{sep_line}\n", strip_diacritics, encoding)

                    write_receipt_text(printer, "2. ODPOČET NA VSTUPU (NÁKUPY):\n", strip_diacritics, encoding)
                    printer.set(align='left', font='a', width=1, height=1, bold=False)
                    write_receipt_text(printer, f" Uplatněný odpočet:  {tot_in:>12.2f} Kč\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"{double_line}\n", strip_diacritics, encoding)

                    printer.set(align='left', font='a', width=1, height=1, bold=True)
                    liab_label = "VLASTNÍ DAŇOVÁ POVINNOST:" if net_liab >= 0 else "NADMĚRNÝ ODPOČET:"
                    write_receipt_text(printer, f"{liab_label}\n", strip_diacritics, encoding)
                    write_receipt_text(printer, f"  {abs(net_liab):>18.2f} Kč\n", strip_diacritics, encoding)

                write_receipt_text(printer, f"{double_line}\n", strip_diacritics, encoding)
                printer.set(align='center', font='a', width=1, height=1, bold=False)
                now_str = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
                write_receipt_text(printer, f"Vystaveno: {now_str}\n", strip_diacritics, encoding)
                write_receipt_text(printer, "Podpis / razítko: .................\n\n", strip_diacritics, encoding)
                printer.cut()
                return {
                    "success": True,
                    "physical": True,
                    "status": "PRINTED",
                    "report_type": report_type,
                    "year": year
                }
            finally:
                try:
                    if hasattr(printer, 'close'):
                        printer.close()
                except Exception:
                    pass

        sim_str = f"=== TAX REPORT SIMULATED ({report_type.upper()}) | Rok: {year} ==="
        print(sim_str)
        return {
            "success": True,
            "physical": False,
            "status": "SIMULATED",
            "report_type": report_type,
            "year": year
        }


