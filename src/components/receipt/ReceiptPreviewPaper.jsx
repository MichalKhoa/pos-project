import React, { useMemo } from 'react';
import { Scissors } from 'lucide-react';
import { generateQrDataUrl } from '../../utils/qrCode.js';
import { generateBarcodeSVG } from '../../utils/barcodeGenerator.js';
import { formatReceiptMoney, receiptTotals, receiptLineTotals } from '../../utils/receiptAmounts.js';
import { parseSaleTimestamp } from '../../utils/dateUtils.js';
import { receiptLineDots, receiptSeparatorDots } from '../../utils/receiptCalibration.js';

export default function ReceiptPreviewPaper({
  saleData,
  storeConfig,
  resolvedItems,
  is58mm,
  width,
  style,
  copyIndex = 1,
  forceQrDemo = false
}) {
  const isRefund = saleData.isRefund || saleData.is_refund;
  const money = formatReceiptMoney;
  const totals = receiptTotals(saleData);
  const lineTotals = receiptLineTotals(resolvedItems, saleData.cartDiscountPercent ?? saleData.cart_discount_percent);
  const fik = saleData.fik || saleData.pok || saleData.fik_code;
  const bkp = saleData.bkp || saleData.bkp_code;
  const pkp = saleData.pkp || saleData.pkp_code;

  const stripDiacritics = Boolean(storeConfig?.stripDiacritics);
  const clean = (str) => {
    if (!str || !stripDiacritics) return str;
    return String(str).normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  };

  const topMargin = parseInt(storeConfig?.receiptTopMargin ?? 1, 10);
  const bottomMargin = parseInt(storeConfig?.receiptBottomMargin ?? 3, 10);
  const sepStyle = storeConfig?.receiptSeparatorStyle || 'dashed';
  const titleStyle = storeConfig?.receiptTitleStyle || 'banner';

  const boldStore = storeConfig?.receiptBoldStoreName !== false;
  const boldItems = storeConfig?.receiptBoldItemNames !== false;
  const boldPrices = storeConfig?.receiptBoldPrices !== false;
  const boldTotal = storeConfig?.receiptBoldTotal !== false;
  const boldFooter = Boolean(storeConfig?.receiptBoldFooter);

  const showContacts = storeConfig?.receiptShowStoreContact !== false;
  const itemDensity = storeConfig?.receiptItemDensity || 'standard';
  const showSku = Boolean(storeConfig?.receiptShowItemSku);
  const showVat = storeConfig?.receiptShowItemVat !== false;
  const showDisc = storeConfig?.receiptShowItemDiscount !== false;
  const taxMatrixStyle = storeConfig?.receiptTaxMatrixStyle || 'detailed';
  const qrType = storeConfig?.receiptQrCodeType || 'none';
  const showBranding = Boolean(storeConfig?.receiptShowBranding);
  const showCashier = Boolean(storeConfig?.receiptShowCashier);
  const showBarcode = storeConfig?.receiptShowBarcode !== false;
  const showLogo = Boolean(storeConfig?.receiptShowLogo);
  const logoBase64 = storeConfig?.receiptLogoBase64 || '';

  const displayName = clean((storeConfig?.storeDisplayName || '').trim());
  const legalName = clean((storeConfig?.storeName || '').trim());
  const customHeader = clean(storeConfig?.receiptCustomHeader || '');
  const vatStatus = storeConfig?.receiptVatPayerStatus || 'payer';
  const vatBadge = vatStatus === 'payer' ? 'Plátce DPH' : 'Neplátce DPH';
  // Audit M7: an empty IČO, DIČ or register ID prints nothing; the register is named by id_pokl
  const sellerIds = [storeConfig?.ico && `IČO: ${clean(storeConfig.ico)}`, storeConfig?.dic && `DIČ: ${clean(storeConfig.dic)}`]
    .filter(Boolean).join(' | ');
  const registerIds = [storeConfig?.idProvozovny && `Provozovna: ${clean(storeConfig.idProvozovny)}`, storeConfig?.idPokl && `Pokladna: ${clean(storeConfig.idPokl)}`]
    .filter(Boolean).join(' | ');
  const phone = storeConfig?.receiptStorePhone || '';
  const email = storeConfig?.receiptStoreEmail || '';
  const cashierName = clean(saleData.cashier || saleData.cashierName || 'Pokladní');

  // Calibration: separator feed and line pitch in printer dots, mapped so the defaults look as before
  // (separator presets 0/6/16 dots = 4/7/12 px; line height scales with the pitch).
  const sepMargin = `${4 + receiptSeparatorDots(storeConfig) * 0.5}px 0`;
  const { dots: lineDots, range: lineRange } = receiptLineDots(storeConfig);
  const itemTall = storeConfig?.receiptItemTextSize === 'tall';
  const tallStyle = itemTall ? { display: 'inline-block', transform: 'scaleY(2)', transformOrigin: 'top left', marginBottom: '1.2em' } : {};

  const renderSeparator = (key) => {
    if (sepStyle === 'double') {
      return <div key={key} style={{ borderTop: '3px double #000', margin: sepMargin }} />;
    } else if (sepStyle === 'dotted') {
      return <div key={key} style={{ borderTop: '1.5px dotted #000', margin: sepMargin }} />;
    } else if (sepStyle === 'solid') {
      return <div key={key} style={{ borderTop: '1.5px solid #000', margin: sepMargin }} />;
    } else if (sepStyle === 'stars') {
      return <div key={key} style={{ textAlign: 'center', fontSize: '8px', letterSpacing: '4px', margin: sepMargin }}>★ ★ ★ ★ ★ ★ ★</div>;
    } else if (sepStyle === 'wavy') {
      return <div key={key} style={{ textAlign: 'center', fontSize: '10px', letterSpacing: '2px', margin: sepMargin }}>~ ~ ~ ~ ~ ~ ~ ~ ~</div>;
    }
    return <div key={key} style={{ borderTop: '1px dashed #000', margin: sepMargin }} />;
  };

  // Receipt Barcode Data
  const receiptBarcodeData = useMemo(() => {
    if (!showBarcode || !saleData?.receiptNumber) return null;
    return generateBarcodeSVG(saleData.receiptNumber, {
      height: is58mm ? 36 : 46,
      barWidth: is58mm ? 1.5 : 1.8,
      quietZone: 8
    });
  }, [showBarcode, saleData?.receiptNumber, is58mm]);

  // Live QR Code Generation
  const qrCodeDataUrl = useMemo(() => {
    if (qrType === 'spayd') {
      const cleanIban = (storeConfig?.bankAccountIban || '').replace(/\s/g, '').toUpperCase();
      const validIban = (cleanIban && cleanIban !== 'CZ6508000000001234567890') ? cleanIban : (forceQrDemo ? 'CZ6508000000001234567890' : null);
      if (!validIban) return null;
      const storeMsg = (storeConfig?.storeName || 'VoltFlow POS').slice(0, 30);
      const spaydPayload = `SPD*1.0*ACC:${validIban}*AM:${(saleData.totalAmount || 0).toFixed(2)}*CC:CZK*X-VS:${saleData.receiptNumber || '1'}*MSG:${storeMsg}`;
      return generateQrDataUrl(spaydPayload, 140);
    } else if (qrType === 'url') {
      const targetUrl = storeConfig?.receiptQrCodeUrl || (forceQrDemo ? 'https://voltflow.pos' : '');
      if (targetUrl) {
        return generateQrDataUrl(targetUrl, 140);
      }
    }
    return null;
  }, [qrType, storeConfig?.bankAccountIban, storeConfig?.receiptQrCodeUrl, storeConfig?.storeName, saleData.totalAmount, saleData.receiptNumber, forceQrDemo]);

  // Multi-line footer
  const footerRaw = storeConfig?.receiptFooterLines || storeConfig?.receiptFooter || 'Děkujeme za váš nákup!';
  const footerLines = footerRaw.split('\n').filter(l => l.trim());

  const invNum = saleData.invoice_number || saleData.invoiceNumber;
  const isB2BInvoice = Boolean(saleData.is_invoice || saleData.isInvoice || invNum);
  const rawTitle = isRefund
    ? (isB2BInvoice ? `OPRAVNÝ DAŇOVÝ DOKLAD č. ${invNum || saleData.receiptNumber}` : `↩️ STORNO DOKLAD č. ${saleData.receiptNumber}`)
    : (isB2BInvoice
        ? `FAKTURA - DAŇOVÝ DOKLAD č. ${invNum || saleData.receiptNumber}`
        : `DAŇOVÝ DOKLAD č. ${saleData.receiptNumber}`);

  const paperWidth = width || (is58mm ? '280px' : '380px');
  const topFeedPadding = Math.max(8, topMargin * 16 + 8);
  const bottomFeedPadding = Math.max(12, bottomMargin * 18 + 14);

  const fontSizeMode = String(storeConfig?.receiptFontSize || storeConfig?.receipt_font_size || 'compact').toLowerCase();
  const isCompactFont = fontSizeMode !== 'standard';

  return (
    <div
      className={`receipt-paper printable-receipt ${is58mm ? 'paper-58mm' : 'paper-80mm'}`}
      style={{
        width: paperWidth,
        maxWidth: '100%',
        padding: `${topFeedPadding}px ${is58mm ? '12px' : '18px'} ${bottomFeedPadding}px ${is58mm ? '12px' : '18px'}`,
        fontSize: is58mm ? (isCompactFont ? '10px' : '12px') : (isCompactFont ? '11.5px' : '14px'),
        lineHeight: String((isCompactFont ? 1.2 : (is58mm ? 1.28 : 1.38)) * lineDots / lineRange.default),
        boxSizing: 'border-box',
        transition: 'all 0.2s ease-in-out',
        ...style
      }}
    >
      {/* 2-Copy Indicator */}
      {storeConfig?.receiptCopies == 2 && (
        <div style={{
          textAlign: 'center',
          fontSize: is58mm ? '10.4px' : '11.84px',
          fontWeight: '900',
          letterSpacing: '1px',
          marginBottom: '6px',
          color: copyIndex === 2 ? '#b45309' : '#475569',
          borderBottom: `1px dashed ${copyIndex === 2 ? '#f59e0b' : '#cbd5e1'}`,
          paddingBottom: '4px'
        }}>
          {copyIndex === 2 ? '*** KOPIE PRO OBCHODNÍKA (Kopie 2/2) ***' : '*** ÚČTENKA PRO ZÁKAZNÍKA (Kopie 1/2) ***'}
        </div>
      )}

      {isB2BInvoice ? (
        /* ==================== FORMAL B2B INVOICE LAYOUT ==================== */
        <div className="receipt-invoice-block">
          {/* Invoice Document Title Header */}
          <div style={{
            border: '2px solid #000',
            padding: '6px',
            textAlign: 'center',
            marginBottom: '8px',
            fontSize: is58mm ? '12px' : '14px',
            fontWeight: '900',
            color: isRefund ? '#dc2626' : '#000',
            background: 'rgba(0, 0, 0, 0.02)'
          }}>
            {clean(rawTitle)}
          </div>

          {/* Supplier & Buyer Structured Cards */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', marginBottom: '8px' }}>
            <div style={{ border: '1px solid #333', padding: '6px', borderRadius: '3px', background: '#fafafa', fontSize: is58mm ? '10px' : '11.5px', textAlign: 'left' }}>
              <div style={{ fontWeight: '900', borderBottom: '1px dashed #888', paddingBottom: '2px', marginBottom: '3px', textTransform: 'uppercase' }}>
                DODAVATEL:
              </div>
              <div style={{ fontWeight: '800', fontSize: is58mm ? '11px' : '12.5px' }}>{clean(storeConfig?.storeName || 'VoltFlow POS')}</div>
              <div style={{ color: '#444' }}>{[clean(storeConfig?.street), clean(storeConfig?.city)].filter(Boolean).join(', ')}</div>
              <div style={{ fontWeight: '700', marginTop: '2px' }}>
                {sellerIds && `${sellerIds} (${vatBadge})`}
              </div>
              <div style={{ fontSize: is58mm ? '9px' : '10px', color: '#666' }}>Zapsán v živnostenském rejstříku</div>
              {storeConfig?.bankAccountIban && (
                <div style={{ marginTop: '2px' }}>Účet/IBAN: <strong>{clean(storeConfig.bankAccountIban)}</strong></div>
              )}
            </div>

            <div style={{ border: '1px solid #333', padding: '6px', borderRadius: '3px', background: '#fafafa', fontSize: is58mm ? '10px' : '11.5px', textAlign: 'left' }}>
              <div style={{ fontWeight: '900', borderBottom: '1px dashed #888', paddingBottom: '2px', marginBottom: '3px', textTransform: 'uppercase' }}>
                ODBĚRATEL:
              </div>
              <div style={{ fontWeight: '800', fontSize: is58mm ? '11px' : '12.5px' }}>
                {clean(saleData.customer_name || saleData.customerName || 'Firemní zákazník')}
              </div>
              {(saleData.customer_address || saleData.customerAddress) && (
                <div style={{ color: '#444' }}>{clean(saleData.customer_address || saleData.customerAddress)}</div>
              )}
              <div style={{ display: 'flex', gap: '8px', fontWeight: '700', marginTop: '2px' }}>
                <div>IČO: <strong>{saleData.customer_ico || saleData.customerIco}</strong></div>
                {(saleData.customer_dic || saleData.customerDic) && (
                  <div>DIČ: <strong>{saleData.customer_dic || saleData.customerDic}</strong></div>
                )}
              </div>
            </div>
          </div>

          {/* Invoice Dates & Identifiers */}
          <div style={{
            fontSize: is58mm ? '9.5px' : '11px',
            margin: '6px 0',
            borderTop: '1px dashed #888',
            borderBottom: '1px dashed #888',
            padding: '4px 0',
            display: 'flex',
            flexDirection: 'column',
            gap: '2px'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Evidenční číslo:</span>
              <strong>{saleData.receiptNumber}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Variabilní symbol:</span>
              <strong>{(invNum || saleData.receiptNumber).toString().replace(/\D/g, '') || saleData.receiptNumber}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Datum vystavení:</span>
              <span>{parseSaleTimestamp(saleData.timestamp).toLocaleString('cs-CZ')}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Datum zdanit. plnění (DUZP):</span>
              <strong>{parseSaleTimestamp(saleData.timestamp).toLocaleDateString('cs-CZ')}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Forma úhrady:</span>
              <strong style={{ color: '#059669' }}>
                {saleData.paymentMethod === 'cash' ? 'HOTOVOST' : saleData.paymentMethod === 'card' ? 'KARTA' : saleData.paymentMethod === 'split' ? 'KOMBINOVANÁ' : 'PŘEVOD'} (Uhrazeno)
              </strong>
            </div>
            {isRefund && (saleData.originalReceiptNumber || saleData.original_receipt_number) && (
              <div style={{ display: 'flex', justifyContent: 'space-between', color: '#dc2626', fontWeight: '700' }}>
                <span>Původní doklad:</span>
                <span>#{saleData.originalReceiptNumber || saleData.original_receipt_number}</span>
              </div>
            )}
            {isRefund && (saleData.refundReason || saleData.refund_reason) && (
              <div style={{ color: '#444', fontStyle: 'italic' }}>
                Důvod opravy: {saleData.refundReason || saleData.refund_reason}
              </div>
            )}
          </div>

          {/* Itemized Table with Price bez DPH and VAT % */}
          <table className="receipt-table" style={{ tableLayout: 'fixed', width: '100%', fontSize: is58mm ? '9.5px' : '11px', marginTop: '6px' }}>
            <thead>
              <tr style={{ borderBottom: '1.5px solid #000', textAlign: 'left', fontWeight: '800' }}>
                <th style={{ width: is58mm ? '40%' : '44%' }}>Položka</th>
                <th style={{ width: '14%', textAlign: 'center' }}>Ks</th>
                <th style={{ width: '22%', textAlign: 'right' }}>b. DPH</th>
                <th style={{ width: '10%', textAlign: 'center' }}>DPH</th>
                <th style={{ width: '20%', textAlign: 'right' }}>Celk.</th>
              </tr>
            </thead>
            <tbody>
              {resolvedItems.map((item, idx) => {
                const itemDisc = item.discountPercent || 0;
                const vatRate = item.vat !== undefined ? item.vat : 21;
                const totInc = lineTotals[idx];
                // Unit price after line and cart discount, so unit x quantity matches the line total
                const priceEx = (item.quantity ? totInc / item.quantity : 0) / (1 + vatRate / 100);
                const isWeighted = item.unit === 'kg' || item.unit === 'g' || item.isWeighted || item.is_weighted || (typeof item.quantity === 'number' && item.quantity % 1 !== 0);
                const unitStr = item.unit || (isWeighted ? 'kg' : 'ks');
                const qtyFormatted = isWeighted ? Number(Number(item.quantity).toFixed(3)).toString() : item.quantity;

                return (
                  <tr key={idx} style={{ borderBottom: '1px dashed #ddd' }}>
                    <td style={{ wordBreak: 'break-word', padding: '3px 0' }}>
                      <div style={{ fontWeight: '700' }}>{clean(item.name)}</div>
                      {itemDisc > 0 && <span style={{ color: '#dc2626', fontSize: '9px' }}>(-{itemDisc}%)</span>}
                    </td>
                    <td style={{ textAlign: 'center', padding: '3px 0' }}>{qtyFormatted}{isWeighted ? ' ' + unitStr : ''}</td>
                    <td style={{ textAlign: 'right', fontFamily: 'monospace', padding: '3px 0' }}>{priceEx.toFixed(2)}</td>
                    <td style={{ textAlign: 'center', fontFamily: 'monospace', padding: '3px 0' }}>{vatRate}%</td>
                    <td style={{ textAlign: 'right', fontWeight: '700', fontFamily: 'monospace', padding: '3px 0' }}>{totInc.toFixed(2)} Kč</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : (
        /* ==================== STANDARD RETAIL RECEIPT LAYOUT ==================== */
        <>
          <div className="receipt-header" style={{ textAlign: 'center' }}>
            {showLogo && logoBase64 && (
              <div style={{ textAlign: 'center', marginBottom: '8px' }}>
                <img
                  src={logoBase64}
                  alt="Store Logo"
                  style={{
                    maxWidth: is58mm ? '160px' : '220px',
                    maxHeight: '75px',
                    objectFit: 'contain',
                    filter: 'grayscale(100%) contrast(140%)',
                    margin: '0 auto',
                    display: 'block'
                  }}
                />
              </div>
            )}
            <div
              className="receipt-store-name"
              style={{
                fontSize: is58mm ? (isCompactFont ? '16px' : '18.4px') : (isCompactFont ? '19.2px' : '22.4px'),
                fontWeight: boldStore ? '900' : '400',
                letterSpacing: boldStore ? '0.5px' : 'normal',
                textShadow: boldStore ? '0.35px 0 0 currentColor' : 'none'
              }}
            >
              {displayName || legalName || 'VoltFlow POS'}
            </div>

            <div style={{ fontSize: is58mm ? '11.84px' : '13.44px', color: '#444' }}>{clean(storeConfig?.street)}</div>
            <div style={{ fontSize: is58mm ? '11.84px' : '13.44px', color: '#444' }}>{clean(storeConfig?.city)}</div>
            {displayName && legalName && legalName !== displayName && (
              <div className="receipt-legal-name" style={{ fontSize: is58mm ? '10.88px' : '12.16px', color: '#555', marginTop: '2px' }}>
                {legalName}
              </div>
            )}
            <div style={{ marginTop: '2px', fontSize: is58mm ? '11.2px' : '12.8px', fontWeight: '700' }}>
              {sellerIds && `${sellerIds} (${vatBadge})`}
            </div>
            {showContacts && (phone || email) && (
              <div style={{ fontSize: is58mm ? '10.88px' : '12.16px', color: '#555', marginTop: '1px' }}>
                {[phone && `Tel: ${phone}`, email && `Email: ${email}`].filter(Boolean).join(' • ')}
              </div>
            )}
            {registerIds && (
              <div style={{ fontSize: is58mm ? '10.88px' : '12.16px', color: '#666', marginTop: '2px' }}>
                {registerIds}
              </div>
            )}

            {/* Custom Header Note if Configured */}
            {customHeader && (
              <div style={{
                margin: '6px 0 4px 0',
                padding: '4px 8px',
                fontSize: is58mm ? '11.52px' : '13.12px',
                fontWeight: '700',
                textAlign: 'center',
                border: '1px dashed #64748b',
                borderRadius: '2px',
                background: 'rgba(0, 0, 0, 0.03)'
              }}>
                {customHeader}
              </div>
            )}

            {/* Title rendering */}
            {titleStyle === 'framed' ? (
              <div style={{ border: '1.5px solid #000', padding: '4px 6px', margin: '6px 0', fontSize: is58mm ? '11.84px' : '14.08px', fontWeight: '900', color: isRefund ? '#dc2626' : '#000' }}>
                {clean(rawTitle)}
              </div>
            ) : titleStyle === 'banner' ? (
              <div
                className="receipt-divider-title"
                style={{
                  fontSize: is58mm ? '12.48px' : '14.4px',
                  color: isRefund ? '#dc2626' : '#000000',
                  borderColor: isRefund ? '#dc2626' : '#222222',
                  margin: '6px 0',
                  padding: '3px 0'
                }}
              >
                ══ {clean(rawTitle)} ══
              </div>
            ) : titleStyle === 'classic' ? (
              <div style={{ borderTop: '1px solid #000', borderBottom: '1px solid #000', padding: '3px 0', margin: '6px 0', fontSize: is58mm ? '11.84px' : '14.08px', fontWeight: '900' }}>
                {clean(rawTitle)}
              </div>
            ) : (
              <div style={{ padding: '3px 0', margin: '4px 0', fontSize: is58mm ? '11.84px' : '14.08px', fontWeight: '900' }}>
                {clean(rawTitle)}
              </div>
            )}

            {isRefund && (saleData.originalReceiptNumber || saleData.original_receipt_number) && (
              <div style={{ fontSize: '11.2px', fontWeight: '800', color: '#dc2626', marginTop: '2px' }}>
                Původní doklad: #{saleData.originalReceiptNumber || saleData.original_receipt_number}
              </div>
            )}
            {isRefund && (saleData.refundReason || saleData.refund_reason) && (
              <div style={{ fontSize: '11.2px', color: '#444', fontStyle: 'italic', marginTop: '2px' }}>
                Důvod vrácení: <em>{saleData.refundReason || saleData.refund_reason}</em>
              </div>
            )}
            <div style={{ fontSize: is58mm ? '10.88px' : '12px', marginTop: '2px', color: '#555' }}>
              Datum & čas: <b>{parseSaleTimestamp(saleData.timestamp).toLocaleString('cs-CZ')}</b>
            </div>
            {showCashier && (
              <div style={{ fontSize: is58mm ? '10.4px' : '11.52px', color: '#555' }}>
                Obsluha: {cashierName}
              </div>
            )}
          </div>

          {renderSeparator('sep-head')}

          <table className="receipt-table" style={{ tableLayout: 'fixed', width: '100%' }}>
            <thead>
              <tr style={{ fontSize: is58mm ? '10.88px' : '12.48px' }}>
                <th style={{ width: '52%', textAlign: 'left' }}>Položka</th>
                <th style={{ width: '14%', textAlign: 'center' }}>Ks</th>
                <th style={{ width: '34%', textAlign: 'right' }}>Cena</th>
              </tr>
            </thead>
            <tbody>
              {resolvedItems.map((item, idx) => {
                const itemDisc = item.discountPercent || 0;
                const isWeighted = item.unit === 'kg' || item.unit === 'g' || item.isWeighted || item.is_weighted || (typeof item.quantity === 'number' && item.quantity % 1 !== 0);
                const unitStr = item.unit || (isWeighted ? 'kg' : 'ks');
                const qtyFormatted = isWeighted ? Number(Number(item.quantity).toFixed(3)).toString() : item.quantity;

                return (
                  <tr key={idx}>
                    <td style={{ wordBreak: 'break-word', padding: itemDensity === 'compact' ? '3.2px 0' : '5.6px 0' }}>
                      <div
                        className="receipt-item-title"
                        style={{
                          fontWeight: boldItems ? '900' : '400',
                          color: boldItems ? '#000000' : '#222222',
                          textShadow: boldItems ? '0.3px 0 0 currentColor' : 'none',
                          ...tallStyle
                        }}
                      >
                        {clean(item.name)} {showDisc && itemDisc > 0 ? <span style={{ color: '#dc2626', fontStyle: 'italic' }}>(-{itemDisc}%)</span> : ''}
                      </div>
                      {(isWeighted || item.quantity !== 1) && (
                        <div style={{ fontSize: '9.5px', color: '#555' }}>
                          {isWeighted ? `${qtyFormatted} ${unitStr}` : qtyFormatted} × {parseFloat(item.price).toFixed(2)} Kč
                        </div>
                      )}
                      {showSku && (item.barcode || item.sku) && (
                        <div style={{ fontSize: '9.92px', color: '#777' }}>Kód: {item.barcode || item.sku}</div>
                      )}
                      {itemDensity === 'standard' && showVat && (
                        <div className="receipt-item-sub">DPH {item.vat}%</div>
                      )}
                    </td>
                    <td style={{ textAlign: 'center', fontWeight: '700', padding: itemDensity === 'compact' ? '3.2px 0' : '5.6px 0' }}>
                      {qtyFormatted}{isWeighted ? ' ' + unitStr : ''}
                    </td>
                    <td style={{
                      textAlign: 'right',
                      fontWeight: boldPrices ? '900' : '400',
                      color: boldPrices ? '#000000' : '#222222',
                      textShadow: boldPrices ? '0.3px 0 0 currentColor' : 'none',
                      whiteSpace: 'nowrap',
                      fontFamily: 'monospace',
                      padding: itemDensity === 'compact' ? '3.2px 0' : '5.6px 0'
                    }}>
                      <span style={tallStyle}>{money(lineTotals[idx])}&nbsp;Kč</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </>
      )}

      {totals.rounding !== 0 && (
        <div style={{ fontSize: is58mm ? '11.52px' : '12.8px', margin: '3.2px 0', display: 'flex', flexDirection: 'column', gap: '2px' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span>Mezisoučet:</span>
            <span style={{ fontFamily: 'monospace' }}>{money(totals.exact)} Kč</span>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between' }}>
            <span>Zaokrouhlení:</span>
            <span style={{ fontFamily: 'monospace' }}>{money(totals.rounding, { signed: true })} Kč</span>
          </div>
        </div>
      )}

      {/* High-Contrast Thermal Total Banner */}
      <div
        className="receipt-total-row"
        style={{
          color: isRefund ? '#dc2626' : '#000000',
          fontWeight: boldTotal ? '900' : '500',
          textShadow: boldTotal ? '0.35px 0 0 currentColor' : 'none'
        }}
      >
        <span>CELKEM K {isRefund ? 'VRÁCENÍ' : 'ÚHRADĚ'}</span>
        <span
          className="receipt-total-amount"
          style={{
            fontWeight: boldTotal ? '900' : '500',
            textShadow: boldTotal ? '0.35px 0 0 currentColor' : 'none'
          }}
        >
          {money(totals.payable)} Kč
        </span>
      </div>


      <div style={{ fontSize: is58mm ? '11.52px' : '12.8px', margin: '6.4px 0', display: 'flex', flexDirection: 'column', gap: '3.2px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span>Způsob úhrady:</span>
          <span style={{ fontWeight: '900', letterSpacing: '0.5px' }}>
            {saleData.paymentMethod === 'cash' ? 'HOTOVOST' : saleData.paymentMethod === 'card' ? 'KARTA' : saleData.paymentMethod === 'split' ? 'KOMBINOVANÁ' : 'QR PLATBA'}
          </span>
        </div>

        {saleData.paymentMethod === 'split' && saleData.splitDetails && (
          <div style={{ background: '#f8f9fa', border: '1px solid #e9ecef', padding: '5.6px 9.6px', borderRadius: '4px', marginTop: '3.2px', fontSize: '11.52px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>- Uhrazeno Hotově:</span>
              <span style={{ fontWeight: '800', fontFamily: 'monospace' }}>{money(saleData.splitDetails.cash)} Kč</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>- Uhrazeno Kartou:</span>
              <span style={{ fontWeight: '800', fontFamily: 'monospace' }}>{money(saleData.splitDetails.card)} Kč</span>
            </div>
          </div>
        )}

        {/* Same rule as the printer: a refund has no tendered cash, a reprint may have none stored. */}
        {saleData.paymentMethod === 'cash' && !isRefund && Number(saleData.tenderedAmount) > 0 && (
          <>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Přijatá hotovost:</span>
              <span style={{ fontWeight: '700', fontFamily: 'monospace' }}>{money(saleData.tenderedAmount)} Kč</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Vrácená hotovost:</span>
              <span style={{ fontWeight: '800', fontFamily: 'monospace', color: '#059669' }}>{money(saleData.changeDue)} Kč</span>
            </div>
          </>
        )}
      </div>

      {/* DPH Tax Matrix */}
      {taxMatrixStyle !== 'none' && saleData.taxSummary && (
        <>
          {renderSeparator('sep-tax')}
          <div style={{ fontSize: is58mm ? '10.88px' : '12px' }}>
            <div style={{ fontWeight: '900', textTransform: 'uppercase', marginBottom: '3px', letterSpacing: '0.4px' }}>Rekapitulace DPH:</div>
            {taxMatrixStyle === 'compact' || is58mm ? (
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '10.4px' }}>
                <thead>
                  <tr style={{ borderBottom: '1px dashed #666', textAlign: 'left', fontWeight: '800' }}>
                    <th style={{ textAlign: 'left' }}>Sazba</th>
                    <th style={{ textAlign: 'right' }}>Základ</th>
                    <th style={{ textAlign: 'right' }}>Daň</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.values(saleData.taxSummary).map(t => (
                    <tr key={t.rate}>
                      <td style={{ fontWeight: '700' }}>{t.rate}%</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{t.net.toFixed(2)}</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{t.tax.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '11.52px' }}>
                <thead>
                  <tr style={{ borderBottom: '1px dashed #666', textAlign: 'left', fontWeight: '800' }}>
                    <th style={{ textAlign: 'left' }}>Sazba</th>
                    <th style={{ textAlign: 'right' }}>Základ</th>
                    <th style={{ textAlign: 'right' }}>Daň</th>
                    <th style={{ textAlign: 'right' }}>Brutto</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.values(saleData.taxSummary).map(t => (
                    <tr key={t.rate}>
                      <td style={{ fontWeight: '700' }}>{t.rate}%</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{t.net.toFixed(2)} Kč</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace' }}>{t.tax.toFixed(2)} Kč</td>
                      <td style={{ textAlign: 'right', fontFamily: 'monospace', fontWeight: '800' }}>{t.gross.toFixed(2)} Kč</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}

      {/* Fiscal EET Block (only render when EET is enabled and signed) */}
      {storeConfig?.eetEnabled && (fik || bkp || pkp) && (
        <>
          {renderSeparator('sep-eet')}
          <div className="receipt-eet-box" style={{ wordBreak: 'break-all', fontSize: is58mm ? '9.92px' : '10.88px' }}>
            <div style={{ fontWeight: '900', textTransform: 'uppercase', marginBottom: '3px' }}>
              {fik ? 'EET 2.0' : 'EET: čeká na odeslání'}
            </div>
            {fik && (
              <div><strong>FIK:</strong> {fik}</div>
            )}
            {bkp && (
              <div><strong>BKP:</strong> {bkp}</div>
            )}
            {pkp && !fik && (
              <div style={{ marginTop: '2px' }}><strong>PKP:</strong> {pkp.slice(0, 32)}...</div>
            )}
          </div>
        </>
      )}

      {/* QR Code */}
      {qrCodeDataUrl && (
        <div style={{ textAlign: 'center', marginTop: '8px' }}>
          {renderSeparator('sep-qr')}
          <div style={{ fontSize: is58mm ? '10.4px' : '11.84px', fontWeight: '800', marginBottom: '2px' }}>
            {qrType === 'spayd' ? 'QR PLATBA (PŘEVOD NA ÚČET)' : 'ELEKTRONICKÁ ÚČTENKA'}
          </div>
          <img
            src={qrCodeDataUrl}
            alt="QR Kód"
            style={{ width: is58mm ? '90px' : '115px', height: is58mm ? '90px' : '115px', display: 'block', margin: '0 auto' }}
          />
        </div>
      )}

      {/* Receipt Barcode (Code128 for Fast Scan & Item Return) */}
      {receiptBarcodeData && (
        <div style={{ textAlign: 'center', marginTop: '6px' }}>
          {renderSeparator('sep-barcode')}
          <svg
            width={receiptBarcodeData.svgWidth}
            height={receiptBarcodeData.svgHeight}
            viewBox={`0 0 ${receiptBarcodeData.svgWidth} ${receiptBarcodeData.svgHeight}`}
            style={{ display: 'inline-block', maxWidth: '85%', margin: '0 auto' }}
          >
            {receiptBarcodeData.rects.map((r, i) => (
              <rect key={i} x={r.x} y={0} width={r.width} height={r.height} fill="#000" />
            ))}
            <text
              x={receiptBarcodeData.svgWidth / 2}
              y={receiptBarcodeData.svgHeight - 4}
              textAnchor="middle"
              fontSize={is58mm ? '8px' : '10px'}
              fontFamily="monospace"
              fontWeight="bold"
              fill="#000"
            >
              {clean(receiptBarcodeData.text)}
            </text>
          </svg>
        </div>
      )}

      {/* Custom Footer */}
      {renderSeparator('sep-foot')}
      <div style={{ textAlign: 'center', marginTop: '6.4px', paddingBottom: '3.2px' }}>
        <div style={{
          fontSize: is58mm ? '11.52px' : '13.12px',
          fontWeight: boldFooter ? '900' : '400',
          color: boldFooter ? '#000000' : '#444444',
          textShadow: boldFooter ? '0.3px 0 0 currentColor' : 'none',
          fontStyle: 'italic'
        }}>
          {footerLines.map((l, i) => (
            <div key={i}>{clean(l)}</div>
          ))}
        </div>
        {showBranding && (
          <div style={{ fontSize: '10.24px', color: '#777', marginTop: '5.6px' }}>
            Vystaveno v pokladním systému VoltFlow POS
          </div>
        )}
      </div>


      {/* Paper Cutter Indicator & Margin Feed */}
      <div
        className="receipt-cut-line"
        style={{
          marginTop: `${Math.max(8, bottomMargin * 16)}px`,
          borderTop: '2px dashed #94a3b8',
          paddingTop: '6px',
          textAlign: 'center',
          fontSize: is58mm ? '9.92px' : '11.52px',
          fontWeight: '700',
          color: '#64748b',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: '6px',
          userSelect: 'none'
        }}
      >
        <Scissors size={13} style={{ transform: 'rotate(-90deg)' }} />
        <span>Odstřih papíru / Cutter ({bottomMargin} {bottomMargin === 1 ? 'řádek' : bottomMargin < 5 ? 'řádky' : 'řádků'})</span>
      </div>
    </div>
  );
}

