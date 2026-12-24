import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from sqlalchemy.orm import Session, selectinload, noload
from sqlalchemy import func, case, text
from typing import List, Optional, Any, Dict
import re
from database import get_db
from models import SaleModel, SaleItemModel, StoreConfigModel, EetAuditLogModel, ReceiptSequenceModel, InvoiceSequenceModel, PresetModel, StockMovementModel, CashMovementModel
from services.eet_service import CzechEETService, audit_message, eet_amount, was_refused
from services.store_identity import porad_cis_problem
from services.security_utils import parse_iso_timestamp, round_currency
from services.hardware_profile import get_hardware_profile
from services.pohoda_export import generate_pohoda_datapack_xml
from pydantic import BaseModel, field_validator

from datetime import datetime, timezone
from decimal import Decimal

router = APIRouter(prefix="/api/v1/sales", tags=["Sales Ledger"])
eet_service = CzechEETService()


def generate_next_receipt_number(db: Session, year: Optional[int] = None) -> str:
    """
    Atomically increments and retrieves the next receipt sequence number for the specified year.
    Returns format: YYYY-XXXXXXX (e.g. 2026-0000042)
    """
    if not year:
        year = datetime.now().year

    seq_obj = db.query(ReceiptSequenceModel).filter(ReceiptSequenceModel.year == year).with_for_update().first()
    if not seq_obj:
        year_prefix = f"{year}-"
        max_num = 0
        existing_sales = db.query(SaleModel.receipt_number).filter(SaleModel.receipt_number.like(f"{year_prefix}%")).all()
        for (rn,) in existing_sales:
            try:
                num = int(rn.split("-")[1])
                if num > max_num:
                    max_num = num
            except Exception:
                pass
        seq_obj = ReceiptSequenceModel(year=year, last_seq=max_num)
        db.add(seq_obj)
        db.flush()

    seq_obj.last_seq += 1
    next_num = seq_obj.last_seq
    db.flush()

    return f"{year}-{next_num:07d}"


def generate_next_invoice_number(db: Session, year: Optional[int] = None) -> str:
    """
    Atomically increments and retrieves the next B2B invoice sequence number for the specified year.
    Returns format: FA-YYYY-XXXXXXX (e.g. FA-2026-0000001)
    """
    if not year:
        year = datetime.now().year

    seq_obj = db.query(InvoiceSequenceModel).filter(InvoiceSequenceModel.year == year).with_for_update().first()
    if not seq_obj:
        year_prefix = f"FA-{year}-"
        max_num = 0
        existing_invoices = db.query(SaleModel.invoice_number).filter(SaleModel.invoice_number.like(f"{year_prefix}%")).all()
        for (inv_num,) in existing_invoices:
            try:
                num = int(inv_num.split("-")[2])
                if num > max_num:
                    max_num = num
            except Exception:
                pass
        seq_obj = InvoiceSequenceModel(year=year, last_seq=max_num)
        db.add(seq_obj)
        db.flush()

    seq_obj.last_seq += 1
    next_num = seq_obj.last_seq
    db.flush()

    return f"FA-{year}-{next_num:07d}"


class SaleItemSchema(BaseModel):
    id: Optional[str] = None
    name: str
    price: float
    quantity: float = 1.0
    vat: int = 21
    discount_percent: Optional[float] = 0.0
    discountPercent: Optional[float] = 0.0

    @field_validator("vat")
    @classmethod
    def validate_vat(cls, v: int) -> int:
        if v not in {0, 12, 21}:
            raise ValueError(f"Invalid VAT rate {v}. Statutory tiers are 0, 12, 21.")
        return v



class CreateSaleSchema(BaseModel):
    id: str
    receiptNumber: Optional[str] = ""
    timestamp: Optional[str] = None
    totalAmount: float
    cashRounding: float = 0.0
    cartDiscountPercent: float = 0.0
    paymentMethod: str
    splitDetails: Optional[dict] = None
    tenderedAmount: float = 0.0
    changeDue: float = 0.0
    taxSummary: dict
    items: List[SaleItemSchema]
    isRefund: Optional[bool] = False
    originalReceiptNumber: Optional[str] = None
    refundReason: Optional[str] = None
    refundStatus: Optional[str] = "NONE"
    refundedAmount: Optional[float] = 0.0
    # B2B Invoice Fields
    isInvoice: Optional[bool] = False
    customerIco: Optional[str] = None
    customerDic: Optional[str] = None
    customerName: Optional[str] = None
    customerAddress: Optional[str] = None


class UpdateRefundStatusSchema(BaseModel):
    refund_status: str
    refunded_amount: float


class SaleItemResponseSchema(BaseModel):
    id: int
    item_id: Optional[str] = None
    name: str
    price: float
    quantity: float = 1.0
    vat: int = 21
    discount_percent: float = 0.0

    model_config = {"from_attributes": True}


class SaleItemLookupResponseSchema(BaseModel):
    id: int
    item_id: Optional[str] = None
    name: str
    price: float
    quantity: float = 1.0
    vat: int = 21
    discount_percent: float = 0.0
    refunded_quantity: float = 0.0
    remaining_quantity: float = 1.0

    model_config = {"from_attributes": True}


class SaleResponseSchema(BaseModel):
    id: str
    receipt_number: str
    timestamp: datetime
    total_amount: float
    cart_discount_percent: Optional[float] = 0.0
    payment_method: str
    split_details: Optional[dict] = None
    tendered_amount: Optional[float] = 0.0
    change_due: Optional[float] = 0.0
    tax_summary: dict
    fik_code: Optional[str] = None
    bkp_code: Optional[str] = None
    pkp_code: Optional[str] = None
    eet_status: Optional[str] = "EVD_OK"
    eic_popl: Optional[str] = None
    id_provozovny: Optional[str] = "11"
    id_pokl: Optional[str] = "1"
    is_sent_to_eet: Optional[bool] = True
    is_refund: Optional[bool] = False
    original_receipt_number: Optional[str] = None
    refund_reason: Optional[str] = None
    refund_status: Optional[str] = "NONE"
    refunded_amount: Optional[float] = 0.0
    is_invoice: Optional[bool] = False
    invoice_number: Optional[str] = None
    customer_ico: Optional[str] = None
    customer_dic: Optional[str] = None
    customer_name: Optional[str] = None
    customer_address: Optional[str] = None
    items: List[SaleItemResponseSchema] = []

    model_config = {"from_attributes": True}


class SaleLookupResponseSchema(BaseModel):
    id: str
    receipt_number: str
    timestamp: datetime
    total_amount: float
    cart_discount_percent: Optional[float] = 0.0
    payment_method: str
    split_details: Optional[dict] = None
    tendered_amount: Optional[float] = 0.0
    change_due: Optional[float] = 0.0
    tax_summary: dict
    fik_code: Optional[str] = None
    bkp_code: Optional[str] = None
    pkp_code: Optional[str] = None
    eet_status: Optional[str] = "EVD_OK"
    eic_popl: Optional[str] = None
    id_provozovny: Optional[str] = "11"
    id_pokl: Optional[str] = "1"
    is_sent_to_eet: Optional[bool] = True
    is_refund: Optional[bool] = False
    original_receipt_number: Optional[str] = None
    refund_reason: Optional[str] = None
    refund_status: Optional[str] = "NONE"
    refunded_amount: Optional[float] = 0.0
    items: List[SaleItemLookupResponseSchema] = []

    model_config = {"from_attributes": True}


from collections import OrderedDict
import threading
import time

class BoundedTTLIdempotencyCache:
    """Thread-safe bounded LRU cache with TTL eviction for idempotency keys."""
    def __init__(self, max_size: int = 1000, ttl_seconds: float = 300.0):
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cache = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[dict]:
        with self._lock:
            if key not in self._cache:
                return None
            res, expire_time = self._cache[key]
            if time.time() > expire_time:
                del self._cache[key]
                return None
            self._cache.move_to_end(key)
            return res

    def set(self, key: str, value: dict):
        with self._lock:
            now = time.time()
            if len(self._cache) >= self.max_size:
                expired_keys = [k for k, (_, exp) in self._cache.items() if now > exp]
                for k in expired_keys:
                    del self._cache[k]
                while len(self._cache) >= self.max_size:
                    self._cache.popitem(last=False)
            self._cache[key] = (value, now + self.ttl_seconds)

    def clear(self):
        with self._lock:
            self._cache.clear()

idempotency_cache = BoundedTTLIdempotencyCache(max_size=1000, ttl_seconds=300.0)


class BoundedTTLReceiptCache:
    """Thread-safe bounded LRU cache with TTL eviction for receipt lookups and sales."""
    def __init__(self, max_size: Optional[int] = None, ttl_seconds: float = 600.0):
        if max_size is None:
            try:
                hw = get_hardware_profile()
                max_size = hw.lru_receipt_cache_size
            except Exception:
                max_size = 1000
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cache = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            if key not in self._cache:
                return None
            res, expire_time = self._cache[key]
            if time.time() > expire_time:
                del self._cache[key]
                return None
            self._cache.move_to_end(key)
            return res

    def set(self, key: str, value: Any):
        with self._lock:
            now = time.time()
            if key in self._cache:
                self._cache[key] = (value, now + self.ttl_seconds)
                self._cache.move_to_end(key)
                return

            if len(self._cache) >= self.max_size:
                expired_keys = [k for k, (_, exp) in self._cache.items() if now > exp]
                for k in expired_keys:
                    del self._cache[k]
                while len(self._cache) >= self.max_size:
                    self._cache.popitem(last=False)
            self._cache[key] = (value, now + self.ttl_seconds)

    def delete(self, key: str):
        with self._lock:
            self._cache.pop(key, None)

    def invalidate(self, *keys):
        with self._lock:
            for k in keys:
                if not k:
                    continue
                k_str = str(k).strip()
                self._cache.pop(k_str, None)
                self._cache.pop(k_str.lower(), None)
                self._cache.pop(f"receipt:{k_str.lower()}", None)
                self._cache.pop(f"id:{k_str}", None)

    def clear(self):
        with self._lock:
            self._cache.clear()

    def inspect(self) -> dict:
        with self._lock:
            now = time.time()
            valid_keys = [k for k, (_, exp) in self._cache.items() if exp > now]
            return {
                "max_size": self.max_size,
                "ttl_seconds": self.ttl_seconds,
                "current_size": len(self._cache),
                "active_items": len(valid_keys),
                "keys": list(self._cache.keys())
            }


class MonthlyStatsCache:
    """Thread-safe cache for get_daily_sales_stats aggregated by month."""
    def __init__(self, max_size: int = 120):
        self.max_size = max_size
        self._immutable_cache = {}  # past months: YYYY-MM -> stats dict
        self._current_cache = {}    # current / future months: YYYY-MM -> stats dict
        self._lock = threading.Lock()

    def get(self, month: str) -> Optional[dict]:
        with self._lock:
            if month in self._immutable_cache:
                return self._immutable_cache[month]
            if month in self._current_cache:
                return self._current_cache[month]
            return None

    def set(self, month: str, value: dict, is_immutable: bool = False):
        with self._lock:
            if is_immutable:
                if len(self._immutable_cache) >= self.max_size:
                    first_key = next(iter(self._immutable_cache))
                    del self._immutable_cache[first_key]
                self._immutable_cache[month] = value
            else:
                self._current_cache[month] = value

    def invalidate_current(self):
        with self._lock:
            self._current_cache.clear()

    def clear(self):
        with self._lock:
            self._immutable_cache.clear()
            self._current_cache.clear()

    def inspect(self) -> dict:
        with self._lock:
            return {
                "immutable_months": list(self._immutable_cache.keys()),
                "current_months": list(self._current_cache.keys()),
                "total_entries": len(self._immutable_cache) + len(self._current_cache)
            }


receipt_cache = BoundedTTLReceiptCache()
monthly_stats_cache = MonthlyStatsCache(max_size=120)


def invalidate_sales_caches(
    sale_id: Optional[str] = None,
    receipt_number: Optional[str] = None,
    original_receipt_number: Optional[str] = None,
    clear_all: bool = False
):
    """Helper to invalidate receipt and monthly stats caches."""
    if clear_all:
        receipt_cache.clear()
        monthly_stats_cache.clear()
        return

    keys = []
    if sale_id:
        keys.append(sale_id)
    if receipt_number:
        keys.append(receipt_number)
    if original_receipt_number:
        keys.append(original_receipt_number)
    if keys:
        receipt_cache.invalidate(*keys)

    monthly_stats_cache.invalidate_current()


def get_sales_cache_stats() -> dict:
    """Helper for inspecting in-memory sales caches."""
    return {
        "receipt_cache": receipt_cache.inspect(),
        "monthly_stats_cache": monthly_stats_cache.inspect()
    }


@router.get("/", response_model=List[SaleResponseSchema])
def get_sales_history(
    response: Response,
    limit: Optional[int] = 50,
    offset: int = 0,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    payment_method: Optional[str] = None,
    search: Optional[str] = None,
    doc_type: Optional[str] = None,
    export_all: bool = False,
    include_items: bool = True,
    db: Session = Depends(get_db)
):
    """
    Fetch sales ledger history with pagination, date, payment-method, doc-type, and text search.
    Default limit is 50, capped at 500 unless export_all=True.
    Sets X-Total-Count response header with total matched sales count.
    """
    if include_items:
        query = db.query(SaleModel).options(selectinload(SaleModel.items))
    else:
        query = db.query(SaleModel).options(noload(SaleModel.items))

    if from_date:
        dt_from = parse_iso_timestamp(from_date)
        query = query.filter(SaleModel.timestamp >= dt_from)

    if to_date:
        dt_to = parse_iso_timestamp(to_date)
        query = query.filter(SaleModel.timestamp <= dt_to)

    if payment_method and payment_method != "all":
        query = query.filter(SaleModel.payment_method == payment_method.lower())

    if doc_type == "sales":
        query = query.filter(SaleModel.is_refund == False)
    elif doc_type == "refunds":
        query = query.filter(SaleModel.is_refund == True)

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            (SaleModel.receipt_number.ilike(term)) |
            (SaleModel.original_receipt_number.ilike(term)) |
            (SaleModel.id.ilike(term)) |
            (SaleModel.items.any(SaleItemModel.name.ilike(term)))
        )

    total_count = query.count()
    response.headers["X-Total-Count"] = str(total_count)

    query = query.order_by(SaleModel.timestamp.desc())

    if offset > 0:
        query = query.offset(offset)

    if export_all:
        if limit is not None and limit > 0:
            query = query.limit(limit)
    else:
        effective_limit = min(limit or 50, 500)
        query = query.limit(effective_limit)

    return query.all()


@router.get("/export/pohoda")
def export_pohoda_xml(
    month: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Generate and download Stormware POHODA 2.0 XML dataPack export.
    Supports filtering by month ('YYYY-MM') or specific date bounds.
    """
    store_cfg = db.query(StoreConfigModel).first()
    if not (store_cfg and store_cfg.pohoda_export_enabled):
        raise HTTPException(status_code=404, detail="POHODA export is turned off")
    period_label = "period"
    start_dt = None
    end_dt = None

    if month and month.strip():
        m_str = month.strip()
        period_label = m_str
        try:
            parts = m_str.split("-")
            y, m = int(parts[0]), int(parts[1])
            start_dt = datetime(y, m, 1, 0, 0, 0)
            if m == 12:
                end_dt = datetime(y + 1, 1, 1, 0, 0, 0)
            else:
                end_dt = datetime(y, m + 1, 1, 0, 0, 0)
        except Exception:
            raise HTTPException(status_code=400, detail=f"Invalid month format '{month}'. Expected YYYY-MM.")
    else:
        if from_date and from_date.strip():
            raw_from = from_date.strip()
            if len(raw_from) == 10 and re.match(r"^\d{4}-\d{2}-\d{2}$", raw_from):
                y, m, d = [int(x) for x in raw_from.split("-")]
                start_dt = datetime(y, m, d, 0, 0, 0)
            else:
                parsed = parse_iso_timestamp(raw_from)
                start_dt = parsed.replace(tzinfo=None) if hasattr(parsed, "tzinfo") and parsed.tzinfo else parsed

        if to_date and to_date.strip():
            raw_to = to_date.strip()
            if len(raw_to) == 10 and re.match(r"^\d{4}-\d{2}-\d{2}$", raw_to):
                y, m, d = [int(x) for x in raw_to.split("-")]
                end_dt = datetime(y, m, d, 23, 59, 59, 999999)
            else:
                parsed = parse_iso_timestamp(raw_to)
                parsed_naive = parsed.replace(tzinfo=None) if hasattr(parsed, "tzinfo") and parsed.tzinfo else parsed
                if parsed_naive.hour == 0 and parsed_naive.minute == 0 and parsed_naive.second == 0:
                    end_dt = parsed_naive.replace(hour=23, minute=59, second=59, microsecond=999999)
                else:
                    end_dt = parsed_naive

        if from_date and to_date:
            period_label = f"{from_date[:10]}_{to_date[:10]}"
        elif from_date:
            period_label = f"from_{from_date[:10]}"
        elif to_date:
            period_label = f"to_{to_date[:10]}"
        else:
            now = datetime.now()
            period_label = now.strftime("%Y-%m")
            start_dt = datetime(now.year, now.month, 1, 0, 0, 0)
            if now.month == 12:
                end_dt = datetime(now.year + 1, 1, 1, 0, 0, 0)
            else:
                end_dt = datetime(now.year, now.month + 1, 1, 0, 0, 0)

    # Query Sales
    sales_query = db.query(SaleModel).options(selectinload(SaleModel.items))
    if start_dt:
        sales_query = sales_query.filter(SaleModel.timestamp >= start_dt)
    if end_dt:
        if month:
            sales_query = sales_query.filter(SaleModel.timestamp < end_dt)
        else:
            sales_query = sales_query.filter(SaleModel.timestamp <= end_dt)
    sales = sales_query.order_by(SaleModel.timestamp.asc()).all()

    # Query Cash Movements
    mov_query = db.query(CashMovementModel)
    if start_dt:
        mov_query = mov_query.filter(CashMovementModel.created_at >= start_dt)
    if end_dt:
        if month:
            mov_query = mov_query.filter(CashMovementModel.created_at < end_dt)
        else:
            mov_query = mov_query.filter(CashMovementModel.created_at <= end_dt)
    cash_movements = mov_query.order_by(CashMovementModel.created_at.asc()).all()

    # Query Store Config
    store_config = db.query(StoreConfigModel).first()

    xml_content = generate_pohoda_datapack_xml(
        sales=sales,
        cash_movements=cash_movements,
        store_config=store_config,
        period_label=period_label,
    )

    filename = f"pohoda_export_{month or period_label or 'period'}.xml"
    return Response(
        content=xml_content,
        media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.get("/next-receipt-number")
def get_next_receipt_number_preview(db: Session = Depends(get_db)):
    """Preview the next available receipt number sequence."""
    year = datetime.now().year
    seq_obj = db.query(ReceiptSequenceModel).filter(ReceiptSequenceModel.year == year).first()
    if seq_obj:
        next_num = seq_obj.last_seq + 1
    else:
        year_prefix = f"{year}-"
        max_num = 0
        existing_sales = db.query(SaleModel.receipt_number).filter(SaleModel.receipt_number.like(f"{year_prefix}%")).all()
        for (rn,) in existing_sales:
            try:
                num = int(rn.split("-")[1])
                if num > max_num:
                    max_num = num
            except Exception:
                pass
        next_num = max_num + 1

    return {"next_receipt_number": f"{year}-{next_num:07d}"}


@router.get("/stats/daily")
def get_daily_sales_stats(
    month: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Aggregate daily sales statistics (count, revenue, cash, card, refunds) grouped by date.
    Optimized for CalendarModal and high-level ledger overviews without downloading line items.
    """
    is_cacheable_monthly = bool(month and not from_date and not to_date)
    clean_month = month.strip() if month else ""
    if is_cacheable_monthly:
        cached = monthly_stats_cache.get(clean_month)
        if cached is not None:
            return cached

    date_col = func.date(SaleModel.timestamp)
    query = db.query(
        date_col.label("date"),
        func.count(SaleModel.id).label("count"),
        func.sum(SaleModel.total_amount).label("total_revenue"),
        func.sum(
            case((SaleModel.is_refund == False, case((SaleModel.payment_method == 'card', SaleModel.total_amount), else_=0.0)), else_=0.0)
        ).label("card_total"),
        func.sum(
            case((SaleModel.is_refund == False, case((SaleModel.payment_method != 'card', SaleModel.total_amount), else_=0.0)), else_=0.0)
        ).label("cash_total"),
        func.sum(
            case((SaleModel.is_refund == True, 1), else_=0)
        ).label("refund_count"),
        func.sum(
            case((SaleModel.is_refund == True, func.abs(SaleModel.total_amount)), else_=0.0)
        ).label("refund_total")
    )

    if month:
        try:
            parts = clean_month.split("-")
            y = int(parts[0])
            m = int(parts[1])
            start_dt = datetime(y, m, 1)
            end_dt = datetime(y + 1, 1, 1) if m == 12 else datetime(y, m + 1, 1)
            query = query.filter(SaleModel.timestamp >= start_dt, SaleModel.timestamp < end_dt)
        except Exception:
            query = query.filter(func.strftime('%Y-%m', SaleModel.timestamp) == month)

    if from_date:
        dt_from = parse_iso_timestamp(from_date)
        query = query.filter(SaleModel.timestamp >= dt_from)
    if to_date:
        dt_to = parse_iso_timestamp(to_date)
        query = query.filter(SaleModel.timestamp <= dt_to)

    rows = query.group_by(date_col).order_by(date_col).all()

    result = {}
    for r in rows:
        result[r.date] = {
            "count": r.count or 0,
            "totalRevenue": round_currency(r.total_revenue or 0.0),
            "cardTotal": round_currency(r.card_total or 0.0),
            "cashTotal": round_currency(r.cash_total or 0.0),
            "refundCount": r.refund_count or 0,
            "refundTotal": round_currency(r.refund_total or 0.0)
        }

    if is_cacheable_monthly:
        current_month = datetime.now().strftime("%Y-%m")
        monthly_stats_cache.set(clean_month, result, is_immutable=(clean_month < current_month))

    return result


@router.get("/stats/shift")
def get_shift_sales_stats(
    date_str: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Fast turnover aggregation for current shift/day.
    Optimized for ShiftStatsWidget without scanning full client sales history array.
    """
    if not date_str:
        date_str = datetime.now().strftime("%Y-%m-%d")

    res = db.query(
        func.count(SaleModel.id).label("count"),
        func.sum(SaleModel.total_amount).label("total_revenue"),
        func.sum(
            case((SaleModel.payment_method == 'cash', SaleModel.total_amount), else_=0.0)
        ).label("cash_total"),
        func.sum(
            case((SaleModel.payment_method == 'card', SaleModel.total_amount), else_=0.0)
        ).label("card_total")
    ).filter(func.date(SaleModel.timestamp) == date_str).first()

    return {
        "date": date_str,
        "todaySalesCount": res.count or 0 if res else 0,
        "todayRevenue": round_currency(res.total_revenue or 0.0) if res else 0.0,
        "todayCash": round_currency(res.cash_total or 0.0) if res else 0.0,
        "todayCard": round_currency(res.card_total or 0.0) if res else 0.0
    }


@router.get("/by-receipt/{receipt_number}", response_model=SaleLookupResponseSchema)
def get_sale_by_receipt_number(receipt_number: str, db: Session = Depends(get_db)):
    """
    Fetch sale transaction by receipt number (case-insensitive) with computed
    refunded and remaining refundable quantities per item line.
    """
    clean_receipt = receipt_number.strip()
    cache_key = f"receipt:{clean_receipt.lower()}"
    cached = receipt_cache.get(cache_key)
    if cached is not None:
        return cached

    sale = (
        db.query(SaleModel)
        .options(selectinload(SaleModel.items))
        .filter(func.lower(SaleModel.receipt_number) == clean_receipt.lower())
        .first()
    )
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found for given receipt number")

    # Query all refund transactions referencing this receipt number
    refund_sales = (
        db.query(SaleModel)
        .options(selectinload(SaleModel.items))
        .filter(
            SaleModel.is_refund == True,
            func.lower(SaleModel.original_receipt_number) == clean_receipt.lower()
        )
        .all()
    )

    # Accumulate refunded counts by item name and item_id
    # In STORNO sales, item names may have "STORNO: " prefix, and quantities are negative (e.g. -1)
    refunded_by_item_id = {}
    refunded_by_name = {}

    for ref in refund_sales:
        for ref_item in ref.items:
            qty_refunded = round(abs(ref_item.quantity), 3)
            if ref_item.item_id:
                refunded_by_item_id[ref_item.item_id] = round(refunded_by_item_id.get(ref_item.item_id, 0.0) + qty_refunded, 3)
            
            clean_name = ref_item.name
            if clean_name.startswith("STORNO: "):
                clean_name = clean_name[len("STORNO: "):]
            clean_name_key = clean_name.strip().lower()
            refunded_by_name[clean_name_key] = round(refunded_by_name.get(clean_name_key, 0.0) + qty_refunded, 3)

    # Compute refundable quantities per original item
    enhanced_items = []
    for item in sale.items:
        # Match refund count by item_id or normalized name
        refunded_qty = 0.0
        if item.item_id and item.item_id in refunded_by_item_id:
            refunded_qty = refunded_by_item_id[item.item_id]
        else:
            name_key = item.name.strip().lower()
            refunded_qty = refunded_by_name.get(name_key, 0.0)

        # Cap refunded_quantity at item's original quantity
        refunded_qty = round(min(item.quantity, max(0.0, refunded_qty)), 3)
        remaining_qty = round(max(0.0, item.quantity - refunded_qty), 3)

        enhanced_items.append({
            "id": item.id,
            "item_id": item.item_id,
            "name": item.name,
            "price": item.price,
            "quantity": item.quantity,
            "vat": item.vat,
            "discount_percent": item.discount_percent,
            "refunded_quantity": refunded_qty,
            "remaining_quantity": remaining_qty
        })

    sale_dict = {
        "id": sale.id,
        "receipt_number": sale.receipt_number,
        "timestamp": sale.timestamp,
        "total_amount": sale.total_amount,
        "cart_discount_percent": sale.cart_discount_percent,
        "payment_method": sale.payment_method,
        "split_details": sale.split_details,
        "tendered_amount": sale.tendered_amount,
        "change_due": sale.change_due,
        "tax_summary": sale.tax_summary,
        "fik_code": sale.fik_code,
        "bkp_code": sale.bkp_code,
        "pkp_code": sale.pkp_code,
        "eet_status": sale.eet_status,
        "eic_popl": sale.eic_popl,
        "id_provozovny": sale.id_provozovny,
        "id_pokl": sale.id_pokl,
        "is_sent_to_eet": sale.is_sent_to_eet,
        "is_refund": sale.is_refund,
        "original_receipt_number": sale.original_receipt_number,
        "refund_reason": sale.refund_reason,
        "refund_status": sale.refund_status,
        "refunded_amount": sale.refunded_amount,
        "items": enhanced_items
    }

    receipt_cache.set(cache_key, sale_dict)
    return sale_dict


@router.get("/{sale_id}", response_model=SaleResponseSchema)
def get_sale_by_id(sale_id: str, db: Session = Depends(get_db)):
    """Fetch single sales transaction by ID with full itemized line items."""
    clean_id = sale_id.strip()
    cache_key = f"id:{clean_id}"
    cached = receipt_cache.get(cache_key)
    if cached is not None:
        return cached

    sale = db.query(SaleModel).options(selectinload(SaleModel.items)).filter(SaleModel.id == clean_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    res = SaleResponseSchema.model_validate(sale)
    receipt_cache.set(cache_key, res)
    return res


def recalculate_sale_totals(sale: "CreateSaleSchema"):
    """
    FIN-C1: Server-side recomputation of totalAmount and taxSummary.
    Mirrors src/utils/tax.js calculateCartTotals exactly:
      gross-down VAT, per-item rounding, cartDiscountFactor applied per item.
    Works for refunds (negative qty) without special-casing.
    Returns (computed_total: float, computed_tax_summary: dict).
    """
    rc = round_currency

    # Step 1: per-item gross before cart discount
    item_grosses = []
    for item in sale.items:
        price = float(item.price or 0)
        qty = float(item.quantity if item.quantity is not None else 1)
        discount = float(item.discount_percent or item.discountPercent or 0)
        item_gross = rc(price * qty * (1 - discount / 100))
        item_grosses.append(item_gross)

    # Step 2: cart-level totals
    raw_subtotal = rc(sum(item_grosses))
    cart_disc_pct = float(sale.cartDiscountPercent or 0)
    cart_discount_amount = rc(raw_subtotal * cart_disc_pct / 100)
    final_grand_total = rc(raw_subtotal - cart_discount_amount)
    cart_factor = (final_grand_total / raw_subtotal) if raw_subtotal != 0 else 1.0

    # Step 3: per-item tax breakdown
    tax_summary: dict = {}
    for item, item_gross in zip(sale.items, item_grosses):
        rate = int(item.vat) if item.vat is not None else 21
        item_final_gross = rc(item_gross * cart_factor)

        if rate > 0:
            # Decimal division: float division rounds some ties the wrong way (F-028)
            net = rc(Decimal(str(item_final_gross)) / (1 + Decimal(rate) / 100))
            tax = rc(item_final_gross - net)
        else:
            net = item_final_gross
            tax = 0.0

        if rate not in tax_summary:
            tax_summary[rate] = {"rate": rate, "gross": 0.0, "net": 0.0, "tax": 0.0}
        tax_summary[rate]["gross"] = rc(tax_summary[rate]["gross"] + item_final_gross)
        tax_summary[rate]["net"] = rc(tax_summary[rate]["net"] + net)
        tax_summary[rate]["tax"] = rc(tax_summary[rate]["tax"] + tax)

    return final_grand_total, tax_summary


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_sale(request: Request, sale: CreateSaleSchema, db: Session = Depends(get_db)):
    """Save a completed sale, run EET fiscal signing, and persist line items."""
    idempotency_key = request.headers.get("X-Idempotency-Key") or request.headers.get("x-idempotency-key")
    if idempotency_key:
        cached_res = idempotency_cache.get(idempotency_key)
        if cached_res:
            return cached_res

    # Check if sale ID already exists
    existing = db.query(SaleModel).filter(SaleModel.id == sale.id).first()
    if existing:
        res = {"status": "ALREADY_EXISTS", "sale_id": existing.id, "receipt_number": existing.receipt_number}
        if idempotency_key:
            idempotency_cache.set(idempotency_key, res)
        return res

    # F-027: a zero quantity is never a real line; it means a client truncated a weight
    if any(float(i.quantity if i.quantity is not None else 1) == 0 for i in sale.items):
        raise HTTPException(status_code=422, detail={"code": "ZERO_QUANTITY"})

    # Ensure atomic receipt number assignment
    # Audit M1: a number EET would refuse (porad_cis rule) is replaced by the next one
    assigned_receipt_number = sale.receiptNumber
    if porad_cis_problem(assigned_receipt_number) or db.query(SaleModel).filter(SaleModel.receipt_number == assigned_receipt_number).first():
        assigned_receipt_number = generate_next_receipt_number(db)

    # Assign sequential B2B invoice number if B2B invoice requested or customer IČO provided
    is_invoice_req = bool(sale.isInvoice or (sale.customerIco and sale.customerIco.strip()))
    assigned_invoice_number = generate_next_invoice_number(db) if is_invoice_req else None

    # Retrieve store config
    config = db.query(StoreConfigModel).first()
    store_dict = {
        "storeName": config.store_name if config else "VoltFlow Store s.r.o.",
        "eic_popl": config.dic if config and config.dic else None,
        "dic": config.dic if config and config.dic else None,
        "id_jednotky": config.id_provozovny if config else "",
        "id_provozovny": config.id_provozovny if config else "",
        "id_pokl": config.id_pokl if config else "",
        "eet_cert_path": config.eet_cert_path if config else "",
        "eet_cert_password": config.get_decrypted_cert_password() if config else "",
        "eet_environment": config.eet_environment if config else "playground",
    }

    # FIN-C1: Server-side VAT recalculation — reject tampered totals, always store server values
    import logging as _logging
    _fin_log = _logging.getLogger(__name__)
    computed_total, computed_tax_summary = recalculate_sale_totals(sale)
    client_total = round_currency(sale.totalAmount)
    cash_rounding = 0.0
    if computed_total != client_total:
        # Cash is rounded to whole koruna at the till (F-001), and a cash refund goes back the
        # same way (a 3.50 sale paid as 4 is refunded as -4). Accept that, and only that:
        # a whole-number client total within 0.50 of the exact server total. The difference
        # is stored as cash_rounding; total_amount stays the exact FIN-C1 value.
        is_cash = (sale.paymentMethod or "").lower() in ("cash", "hotovost")
        diff = round_currency(client_total - computed_total)
        if (is_cash and client_total == float(round(client_total))
                and abs(diff) <= 0.5):
            cash_rounding = diff
        else:
            _fin_log.warning(
                "FIN-C1 total mismatch sale_id=%s client=%s server=%s",
                sale.id, client_total, computed_total
            )
            raise HTTPException(
                status_code=422,
                detail={
                    "code": "TOTAL_MISMATCH",
                    "client_total": client_total,
                    "server_total": computed_total,
                }
            )

    # F-027: refuse a paid sale that computes to 0 (money tendered, nothing recorded)
    if not sale.isRefund and computed_total == 0 and float(sale.tenderedAmount or 0) > 0:
        raise HTTPException(status_code=422, detail={"code": "ZERO_TOTAL"})

    # Audit C3: EET gets the timestamp as SQLite stores it (wall-clock fields, offset dropped) and
    # the paid amount: the same values the resend daemon rebuilds from the row, so every attempt
    # sends the same dat_trzby and celk_trzba.
    sale_ts = parse_iso_timestamp(sale.timestamp).replace(tzinfo=None)
    sale_payload = {
        "receiptNumber": assigned_receipt_number,
        "totalAmount": eet_amount(computed_total, cash_rounding),
        "timestamp": sale_ts,
    }
    eet_retry_count = 0
    if config and config.eet_enabled:
        # Audit H1: EET must never stop the sale from being saved. Any failure leaves the
        # sale queued as OFFLINE_PENDING with no fiscal codes; the resend daemon retries it.
        try:
            eet_res = eet_service.sign_and_submit_sale(sale_payload, store_dict, prvni_zaslani=True)
            # eet_retry_count counts real sends; a CERT: or CONFIG: refusal sent nothing. An exception
            # also means nothing was sent: send_sale_to_eet never raises once it posts.
            if not was_refused(eet_res):
                eet_retry_count = 1
        except Exception as exc:
            _fin_log.exception("EET submit failed for sale_id=%s, saved as OFFLINE_PENDING", sale.id)
            eet_res = {
                "fik": None,
                "bkp": None,
                "pkp": None,
                "eet_status": "OFFLINE_PENDING",
                "error": f"{type(exc).__name__}: {exc}",
            }
        eet_res["is_sent_to_eet"] = eet_res.get("eet_status") == "EVD_OK"
    else:
        eet_res = {
            "fik": None,
            "bkp": None,
            "pkp": None,
            "eet_status": "DISABLED",
            "is_sent_to_eet": True
        }

    from database import get_db, atomic_transaction

    with atomic_transaction(db):
        # Save to SQLite DB
        db_sale = SaleModel(
            id=sale.id,
            receipt_number=assigned_receipt_number,
            timestamp=sale_ts,
            total_amount=computed_total,           # FIN-C1: server-computed, never client
            cash_rounding=cash_rounding,           # cash only: client whole-koruna total minus exact total
            cart_discount_percent=sale.cartDiscountPercent,
            payment_method=sale.paymentMethod,
            split_details=sale.splitDetails,
            tendered_amount=round_currency(sale.tenderedAmount),
            change_due=round_currency(sale.changeDue),
            tax_summary=computed_tax_summary,      # FIN-C1: server-computed, never client
            fik_code=eet_res.get("fik"),
            bkp_code=eet_res.get("bkp"),
            pkp_code=eet_res.get("pkp"),
            eet_status=eet_res.get("eet_status", "EVD_OK"),
            eic_popl=store_dict["dic"],
            id_provozovny=store_dict["id_provozovny"],
            id_pokl=store_dict["id_pokl"],
            is_sent_to_eet=eet_res.get("is_sent_to_eet", True),
            eet_retry_count=eet_retry_count,
            is_refund=sale.isRefund,
            original_receipt_number=sale.originalReceiptNumber,
            refund_reason=sale.refundReason,
            refund_status=sale.refundStatus or "NONE",
            refunded_amount=round_currency(sale.refundedAmount or 0.0),
            is_invoice=is_invoice_req,
            invoice_number=assigned_invoice_number,
            customer_ico=(sale.customerIco or "").strip() or None,
            customer_dic=(sale.customerDic or "").strip() or None,
            customer_name=(sale.customerName or "").strip() or None,
            customer_address=(sale.customerAddress or "").strip() or None
        )

        db.add(db_sale)
        if config and config.eet_enabled:
            # Flush parent SaleModel first: SQLAlchemy has no ORM relationship between
            # SaleModel and EetAuditLogModel, so without flush() it can insert the audit
            # row first and trip PRAGMA foreign_keys=ON.
            db.flush()
            # Keeps the EET answer to the first send, so /offline-queue can show why a sale was rejected
            db.add(EetAuditLogModel(
                sale_id=sale.id,
                timestamp=datetime.now(timezone.utc),
                action="FIRST_SEND",
                status=db_sale.eet_status,
                bkp=db_sale.bkp_code,
                fik=db_sale.fik_code,
                error_message=audit_message(eet_res),
            ))

        # Save itemized rows & deduct inventory stock (only when inventory module is enabled)
        store_cfg = db.query(StoreConfigModel).first()
        inventory_enabled = bool(getattr(store_cfg, 'inventory_enabled', False)) if store_cfg else False
        from models import PresetModel
        for item in sale.items:
            db_item = SaleItemModel(
                sale_id=sale.id,
                item_id=item.id,
                name=item.name,
                price=round_currency(item.price),
                quantity=round(item.quantity, 3),
                vat=item.vat,
                discount_percent=item.discount_percent
            )
            db.add(db_item)

            # Deduct stock quantity if inventory module and product stock tracking are enabled
            if inventory_enabled and item.id:
                preset = db.query(PresetModel).filter(PresetModel.id == item.id).first()
                if preset and preset.track_stock:
                    db.execute(
                        text("UPDATE presets SET stock_quantity = ROUND(COALESCE(stock_quantity, 0.0) - :qty, 3) WHERE id = :id"),
                        {"qty": item.quantity, "id": item.id}
                    )
                    db.flush()
                    db.refresh(preset)
                    movement_type = 'RETURN' if sale.isRefund else 'SALE'
                    qty_delta = round(abs(item.quantity) if sale.isRefund else -abs(item.quantity), 3)
                    doc_ref = assigned_receipt_number or sale.receiptNumber
                    smov = StockMovementModel(
                        id=f"smov_{uuid.uuid4().hex[:12]}",
                        preset_id=preset.id,
                        movement_type=movement_type,
                        quantity_delta=qty_delta,
                        unit_cost=float(getattr(preset, 'cost_price', 0.0) or 0.0),
                        supplier_ico=None,
                        supplier_name=None,
                        document_ref=doc_ref,
                        note="Prodej na pokladně" if not sale.isRefund else (sale.refundReason or "Vratka zboží"),
                        timestamp=db_sale.timestamp
                    )
                    db.add(smov)

    db.refresh(db_sale)

    if sale.isRefund and sale.originalReceiptNumber:
        invalidate_sales_caches(original_receipt_number=sale.originalReceiptNumber)
    else:
        monthly_stats_cache.invalidate_current()

    res = {
        "status": "SUCCESS",
        "sale_id": db_sale.id,
        "receipt_number": db_sale.receipt_number,
        "is_invoice": db_sale.is_invoice,
        "invoice_number": db_sale.invoice_number,
        "customer_ico": db_sale.customer_ico,
        "customer_name": db_sale.customer_name,
        "fik": db_sale.fik_code,
        "bkp": db_sale.bkp_code,
        "pkp": db_sale.pkp_code,
        "eet_status": db_sale.eet_status
    }
    if idempotency_key:
        idempotency_cache.set(idempotency_key, res)
    return res


class UpdateRefundStatusSchema(BaseModel):
    refund_status: str
    refunded_amount: float
    restock: Optional[bool] = True


@router.put("/{sale_id}/refund-status")
def update_sale_refund_status(sale_id: str, data: UpdateRefundStatusSchema, db: Session = Depends(get_db)):
    """Update refund status and refunded amount of an existing sale, with optional item restocking."""
    sale = db.query(SaleModel).filter(SaleModel.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    
    sale.refund_status = data.refund_status
    sale.refunded_amount = data.refunded_amount

    # Auto-restock items if inventory module and restock are enabled (unless damaged/waste)
    store_cfg = db.query(StoreConfigModel).first()
    inventory_enabled = bool(getattr(store_cfg, 'inventory_enabled', False)) if store_cfg else False
    if inventory_enabled and data.restock:
        for item in sale.items:
            if item.item_id:
                preset = db.query(PresetModel).filter(PresetModel.id == item.item_id).first()
                if preset and preset.track_stock:
                    db.execute(
                        text("UPDATE presets SET stock_quantity = ROUND(COALESCE(stock_quantity, 0.0) + :qty, 3) WHERE id = :id"),
                        {"qty": item.quantity, "id": item.item_id}
                    )
                    db.flush()
                    db.refresh(preset)
                    smov = StockMovementModel(
                        id=f"smov_{uuid.uuid4().hex[:12]}",
                        preset_id=preset.id,
                        movement_type="RETURN",
                        quantity_delta=round(item.quantity, 3),
                        unit_cost=float(getattr(preset, 'cost_price', 0.0) or 0.0),
                        supplier_ico=None,
                        supplier_name=None,
                        document_ref=sale.receipt_number,
                        note=sale.refund_reason or "Vratka / storno dokladu",
                        timestamp=datetime.utcnow()
                    )
                    db.add(smov)

    rec_num = sale.receipt_number
    orig_rec_num = sale.original_receipt_number

    db.commit()

    invalidate_sales_caches(
        sale_id=sale_id,
        receipt_number=rec_num,
        original_receipt_number=orig_rec_num
    )

    return {"status": "UPDATED", "sale_id": sale_id}


def _verify_admin_sales_override(request: Request, db: Session):
    """Loopback callers only (anti-LAN attack); Admin PIN required when the Admin PIN switch is on."""
    from services.pin_auth import require_admin_pin
    client_host = request.client.host if request.client else ""
    is_loopback = client_host in ("127.0.0.1", "::1", "localhost", "testclient")
    if not is_loopback:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrativní mazání prodejů je zakázáno přes vzdálenou síť Wi-Fi/LAN. Povoleno pouze z lokální pokladny."
        )

    pin = request.headers.get("X-Admin-PIN") or request.headers.get("x-admin-pin")
    override_hdr = request.headers.get("X-Admin-Override", "")
    # In unit tests (testclient), allow X-Admin-Override: true as fallback
    if client_host == "testclient" and override_hdr.lower() == "true":
        return
    if not pin and override_hdr and override_hdr.lower() != "true":
        pin = override_hdr

    config = db.query(StoreConfigModel).first()
    require_admin_pin(request, config, pin, "Vyžadováno platné administrátorské oprávnění (správný PIN kód v X-Admin-PIN).")


@router.delete("/purge-all")
def purge_all_sales(request: Request, db: Session = Depends(get_db)):
    """Delete all sales transactions (Admin Mode - Protected)."""
    _verify_admin_sales_override(request, db)

    db.query(SaleItemModel).delete()
    db.query(SaleModel).delete()
    db.commit()

    invalidate_sales_caches(clear_all=True)

    return {"status": "DELETED_ALL"}


@router.delete("/{sale_id}")
def delete_sale(sale_id: str, request: Request, db: Session = Depends(get_db)):
    """Delete a single test sale transaction (Admin Mode - Protected)."""
    _verify_admin_sales_override(request, db)

    sale = db.query(SaleModel).filter(SaleModel.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    
    rec_num = sale.receipt_number
    orig_rec_num = sale.original_receipt_number

    db.delete(sale)
    db.commit()

    invalidate_sales_caches(
        sale_id=sale_id,
        receipt_number=rec_num,
        original_receipt_number=orig_rec_num
    )

    return {"status": "DELETED", "sale_id": sale_id}


@router.get("/{sale_id}/invoice-html")
def get_sale_invoice_html(sale_id: str, db: Session = Depends(get_db)):
    """Generate printable Czech A4 B2B Tax Invoice (Faktura - Daňový doklad) HTML."""
    from fastapi.responses import HTMLResponse
    sale = db.query(SaleModel).options(selectinload(SaleModel.items)).filter(SaleModel.id == sale_id).first()
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")

    config = db.query(StoreConfigModel).first()
    store_name = config.store_name if config else "VoltFlow Store s.r.o."
    store_ico = config.ico if config else ""
    store_dic = config.dic if config else ""
    store_street = config.street if config else ""
    store_city = config.city if config else ""
    store_iban = getattr(config, "bank_account_iban", "") or ""

    inv_num = sale.invoice_number or f"FA-{sale.receipt_number}"
    date_str = sale.timestamp.strftime("%d.%m.%Y") if sale.timestamp else ""
    time_str = sale.timestamp.strftime("%H:%M") if sale.timestamp else ""

    cust_name = sale.customer_name or "Koncový odběratel"
    cust_ico = sale.customer_ico or "-"
    cust_dic = sale.customer_dic or "-"
    cust_addr = sale.customer_address or "-"

    rows_html = ""
    for it in sale.items:
        vat_pct = it.vat
        unit_price_vat = float(it.price)  # Numeric(10,2)->Decimal after FIN-H1
        unit_price_base = round(unit_price_vat / (1 + vat_pct / 100), 2)
        total_base = round(unit_price_base * float(it.quantity), 2)
        total_with_vat = round(unit_price_vat * float(it.quantity), 2)
        rows_html += f"""
        <tr>
            <td style="padding: 8px; border-bottom: 1px solid #e2e8f0;">{it.name}</td>
            <td style="padding: 8px; text-align: center; border-bottom: 1px solid #e2e8f0;">{it.quantity}</td>
            <td style="padding: 8px; text-align: right; border-bottom: 1px solid #e2e8f0;">{unit_price_base:.2f} Kč</td>
            <td style="padding: 8px; text-align: center; border-bottom: 1px solid #e2e8f0;">{vat_pct} %</td>
            <td style="padding: 8px; text-align: right; border-bottom: 1px solid #e2e8f0;">{total_base:.2f} Kč</td>
            <td style="padding: 8px; text-align: right; border-bottom: 1px solid #e2e8f0; font-weight: bold;">{total_with_vat:.2f} Kč</td>
        </tr>
        """

    tax_html = ""
    if isinstance(sale.tax_summary, dict):
        for rate, vals in sale.tax_summary.items():
            if isinstance(vals, dict):
                b = vals.get("base", 0.0)
                v = vals.get("vat", 0.0)
                tot = vals.get("total", b + v)
                tax_html += f"""
                <tr>
                    <td style="padding: 4px 8px;">{rate} %</td>
                    <td style="padding: 4px 8px; text-align: right;">{b:.2f} Kč</td>
                    <td style="padding: 4px 8px; text-align: right;">{v:.2f} Kč</td>
                    <td style="padding: 4px 8px; text-align: right;">{tot:.2f} Kč</td>
                </tr>
                """

    html = f"""<!DOCTYPE html>
<html lang="cs">
<head>
    <meta charset="utf-8">
    <title>Faktura {inv_num}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; color: #1e293b; margin: 0; padding: 40px; background: #fff; }}
        @media print {{ body {{ padding: 0; }} .no-print {{ display: none; }} }}
        .header {{ display: flex; justify-content: space-between; border-bottom: 2px solid #3b82f6; padding-bottom: 20px; margin-bottom: 25px; }}
        .box-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 30px; margin-bottom: 30px; }}
        .party-box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 18px; }}
        .party-title {{ font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: #64748b; font-weight: 700; margin-bottom: 8px; }}
        .table {{ width: 100%; border-collapse: collapse; margin-bottom: 25px; }}
        .table th {{ background: #f1f5f9; padding: 10px 8px; text-align: left; font-size: 12px; color: #475569; border-bottom: 2px solid #cbd5e1; }}
        .total-box {{ display: flex; justify-content: flex-end; margin-top: 20px; }}
        .total-card {{ background: #eff6ff; border: 2px solid #bfdbfe; border-radius: 8px; padding: 16px 24px; text-align: right; min-width: 260px; }}
        .btn-print {{ background: #2563eb; color: #fff; border: none; padding: 10px 20px; border-radius: 6px; cursor: pointer; font-size: 14px; font-weight: 600; margin-bottom: 20px; }}
    </style>
</head>
<body>
    <div class="no-print" style="text-align: right;">
        <button class="btn-print" onclick="window.print()">🖨️ Tisknout fakturu (A4)</button>
    </div>
    <div class="header">
        <div>
            <h1 style="margin: 0 0 5px 0; font-size: 26px; color: #1e3a8a;">FAKTURA - DAŇOVÝ DOKLAD</h1>
            <div style="font-size: 16px; font-weight: 600; color: #475569;">číslo: {inv_num}</div>
            <div style="font-size: 13px; color: #64748b; margin-top: 4px;">Účtenka: #{sale.receipt_number}</div>
        </div>
        <div style="text-align: right; font-size: 13px; line-height: 1.6;">
            <div><strong>Datum vystavení:</strong> {date_str}</div>
            <div><strong>Datum zdanit. plnění (DUZP):</strong> {date_str}</div>
            <div><strong>Způsob platby:</strong> {sale.payment_method.upper()}</div>
        </div>
    </div>
    <div class="box-grid">
        <div class="party-box">
            <div class="party-title">Dodavatel</div>
            <div style="font-size: 16px; font-weight: 700; color: #0f172a; margin-bottom: 6px;">{store_name}</div>
            <div style="font-size: 13px; line-height: 1.5; color: #334155;">
                {store_street}<br>{store_city}<br>
                <strong>IČO:</strong> {store_ico} &nbsp;|&nbsp; <strong>DIČ:</strong> {store_dic}<br>
                <strong>IBAN / Účet:</strong> {store_iban}
            </div>
        </div>
        <div class="party-box">
            <div class="party-title">Odběratel (B2B)</div>
            <div style="font-size: 16px; font-weight: 700; color: #0f172a; margin-bottom: 6px;">{cust_name}</div>
            <div style="font-size: 13px; line-height: 1.5; color: #334155;">
                {cust_addr}<br>
                <strong>IČO:</strong> {cust_ico} &nbsp;|&nbsp; <strong>DIČ:</strong> {cust_dic}
            </div>
        </div>
    </div>
    <table class="table">
        <thead>
            <tr>
                <th>Položka</th>
                <th style="text-align: center;">Množství</th>
                <th style="text-align: right;">Cena bez DPH</th>
                <th style="text-align: center;">DPH</th>
                <th style="text-align: right;">Základ daně</th>
                <th style="text-align: right;">Celkem s DPH</th>
            </tr>
        </thead>
        <tbody>{rows_html}</tbody>
    </table>
    <div style="display: flex; justify-content: space-between; align-items: flex-start;">
        <div style="flex: 1; max-width: 380px;">
            <div style="font-size: 12px; font-weight: 700; text-transform: uppercase; color: #64748b; margin-bottom: 6px;">Rozpis DPH</div>
            <table style="width: 100%; font-size: 12px; border-collapse: collapse;">
                <tr style="border-bottom: 1px solid #cbd5e1; font-weight: 600; color: #475569;">
                    <td style="padding: 4px 8px;">Sazba</td>
                    <td style="padding: 4px 8px; text-align: right;">Základ</td>
                    <td style="padding: 4px 8px; text-align: right;">DPH</td>
                    <td style="padding: 4px 8px; text-align: right;">Celkem</td>
                </tr>
                {tax_html}
            </table>
        </div>
        <div class="total-card">
            <div style="font-size: 13px; color: #475569; margin-bottom: 4px;">Celkem k úhradě</div>
            <div style="font-size: 28px; font-weight: 800; color: #1e3a8a;">{sale.total_amount:.2f} Kč</div>
            <div style="font-size: 12px; color: #16a34a; font-weight: 600; margin-top: 4px;">Zaplaceno ({sale.payment_method.upper()})</div>
        </div>
    </div>
    <div style="margin-top: 40px; padding-top: 15px; border-top: 1px solid #e2e8f0; font-size: 11px; color: #94a3b8; display: flex; justify-content: space-between;">
        <div>Vystaveno systémem VoltFlow POS. Doklad splňuje náležitosti daňového dokladu dle § 29 zákona č. 235/2004 Sb.</div>
        <div>Vytištěno: {date_str} {time_str}</div>
    </div>
</body>
</html>
"""
    return HTMLResponse(content=html, status_code=200)


