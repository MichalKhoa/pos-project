import { generateQrDataUrl } from './qrCode.js';
import { generateBarcodeSVG } from './barcodeGenerator.js';
import { formatReceiptMoney as money, receiptTotals, receiptLineTotals } from './receiptAmounts.js';
import { parseSaleTimestamp } from './dateUtils.js';
import { receiptLineDots, receiptSeparatorDots, SEPARATOR_PRESET_DOTS } from './receiptCalibration.js';

export function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

// spacing: a preset name or the calibrated separator feed in printer dots (presets 0/6/16 dots = 4/6/10 px)
export function getSeparatorCss(style, spacing = 'standard') {
  const dots = typeof spacing === 'number' ? spacing : (SEPARATOR_PRESET_DOTS[spacing] ?? SEPARATOR_PRESET_DOTS.standard);
  const presetPx = { 0: 4, 6: 6, 16: 10 }[dots];  // the presets keep their old margins exactly
  const margin = `${presetPx ?? Math.round((4 + dots * 0.375) * 10) / 10}px 0`;
  switch (style) {
    case 'double':
      return `border-top: 3px double #000; margin: ${margin};`;
    case 'dotted':
      return `border-top: 1.5px dotted #000; margin: ${margin};`;
    case 'solid':
      return `border-top: 1.5px solid #000; margin: ${margin};`;
    case 'stars':
      return `text-align: center; font-size: 8px; letter-spacing: 4px; margin: ${margin};`;
    case 'wavy':
      return `text-align: center; font-size: 10px; letter-spacing: 2px; margin: ${margin};`;
    case 'dashed':
    default:
      return `border-top: 1px dashed #000; margin: ${margin};`;
  }
}

export function generateReceiptHtml({ saleData, items, storeConfig, paperWidth }) {
  const isA4 = paperWidth === 'A4';
  const is58mm = !isA4 && (paperWidth === '58' || paperWidth === '48');
  const fontSizeMode = String(storeConfig?.receiptFontSize || storeConfig?.receipt_font_size || 'compact').toLowerCase();
  const isCompactFont = fontSizeMode !== 'standard';
  const printWidth = isA4 ? '210mm' : (is58mm ? '48mm' : '72mm');
  const fontSize = isA4 ? '11px' : (is58mm ? (isCompactFont ? '8.5px' : '9.5px') : (isCompactFont ? '10px' : '11.5px'));

  const topMargin = parseInt(storeConfig?.receiptTopMargin ?? 1, 10);
  const bottomMargin = parseInt(storeConfig?.receiptBottomMargin ?? 3, 10);
  const sepStyle = storeConfig?.receiptSeparatorStyle || 'dashed';
  const sepSpacing = receiptSeparatorDots(storeConfig);
  // Calibrated line pitch (line height scales from the default dots) and tall item rows, as in ReceiptPreviewPaper
  const { dots: lineDots, range: lineRange } = receiptLineDots(storeConfig);
  const lineScale = lineDots / lineRange.default;
  const tallCss = storeConfig?.receiptItemTextSize === 'tall' ? 'display: inline-block; transform: scaleY(2); transform-origin: top left; margin-bottom: 1.2em;' : '';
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

  const isRefund = saleData.isRefund || saleData.is_refund || (saleData.totalAmount !== undefined && saleData.totalAmount < 0) || (saleData.grandTotal !== undefined && saleData.grandTotal < 0);
  const totals = receiptTotals(saleData);
  const origNumber = escapeHtml(saleData.originalReceiptNumber || saleData.original_receipt_number);
  const reasonText = escapeHtml(saleData.refundReason || saleData.refund_reason);
  const receiptNum = escapeHtml(saleData.receiptNumber);

  const storeName = escapeHtml(storeConfig?.storeName || '');
  const storeDisplayName = escapeHtml((storeConfig?.storeDisplayName || '').trim());
  const street = escapeHtml(storeConfig?.street || '');
  const city = escapeHtml(storeConfig?.city || '');
  const ico = escapeHtml(storeConfig?.ico || '');
  const dic = escapeHtml(storeConfig?.dic || '');
  const idProvozovny = escapeHtml(storeConfig?.idProvozovny || '');
  const idPokl = escapeHtml(storeConfig?.idPokl || '');
  const vatStatus = storeConfig?.receiptVatPayerStatus || 'payer';
  const vatBadge = vatStatus === 'payer' ? 'Plátce DPH' : 'Neplátce DPH';
  // Audit M7: an empty IČO, DIČ or register ID prints nothing; the register is named by id_pokl
  const sellerIds = [ico && `IČO: ${ico}`, dic && `DIČ: ${dic}`].filter(Boolean).join(' | ');
  const registerIds = (label) => [idProvozovny && `${label}: ${idProvozovny}`, idPokl && `Pokladna: ${idPokl}`].filter(Boolean).join(' | ');

  const phone = escapeHtml(storeConfig?.receiptStorePhone || '');
  const email = escapeHtml(storeConfig?.receiptStoreEmail || '');
  const cashierName = escapeHtml(saleData.cashier || saleData.cashierName || 'Pokladní');
  const customHeader = escapeHtml(storeConfig?.receiptCustomHeader || '');


  const sepDividerHtml = (sepStyle === 'stars')
    ? `<div style="${getSeparatorCss(sepStyle, sepSpacing)}">★ ★ ★ ★ ★ ★ ★</div>`
    : (sepStyle === 'wavy'
      ? `<div style="${getSeparatorCss(sepStyle, sepSpacing)}">~ ~ ~ ~ ~ ~ ~ ~ ~</div>`
      : `<div style="${getSeparatorCss(sepStyle, sepSpacing)}"></div>`);

  const lineTotals = receiptLineTotals(items, saleData.cartDiscountPercent ?? saleData.cart_discount_percent);
  const itemsHtml = items.map((item, idx) => {
    const disc = item.discountPercent || 0;
    const itemName = escapeHtml(item.name);
    const barcode = escapeHtml(item.barcode || item.sku || '');
    const isWeighted = item.unit === 'kg' || item.unit === 'g' || item.isWeighted || item.is_weighted || (typeof item.quantity === 'number' && item.quantity % 1 !== 0);
    const unitStr = item.unit || (isWeighted ? 'kg' : 'ks');
    const qtyFormatted = isWeighted ? Number(Number(item.quantity).toFixed(3)).toString() : item.quantity;
    const lineTotalStr = lineTotals[idx].toFixed(2);

    if (isA4) {
      return `
        <tr style="border-bottom: 1px solid #e5e7eb;">
          <td style="padding: 6px 8px; text-align: center;">${idx + 1}</td>
          <td style="padding: 6px 8px; text-align: left; font-weight: ${boldItems ? '700' : '500'};">${itemName} ${showSku && barcode ? `<span style="font-size:9px; color:#6b7280;">(${barcode})</span>` : ''}</td>
          <td style="padding: 6px 8px; text-align: center;">${qtyFormatted} ${unitStr}</td>
          <td style="padding: 6px 8px; text-align: right;">${(item.quantity ? lineTotals[idx] / item.quantity : 0).toFixed(2)} Kč</td>
          <td style="padding: 6px 8px; text-align: center;">${item.vat}%</td>
          <td style="padding: 6px 8px; text-align: right; font-weight: ${boldPrices ? '800' : '600'};">${lineTotalStr} Kč</td>
        </tr>
      `;
    }

    return `
      <tr>
        <td style="text-align:left; width:52%; padding: ${itemDensity === 'compact' ? '2px 0' : '4px 0'}; word-break: break-word;">
          <div style="font-weight: ${boldItems ? '800' : '500'}; font-size: ${is58mm ? '9.5px' : '12px'}; color: #000; ${tallCss}">
            ${itemName} ${showDisc && disc > 0 ? `<span style="font-style: italic; color: #dc2626;">(-${disc}%)</span>` : ''}
          </div>
          ${(isWeighted || item.quantity !== 1) ? `<div style="font-size: ${is58mm ? '7.5px' : '8.5px'}; color: #555;">${isWeighted ? `${qtyFormatted} ${unitStr}` : qtyFormatted} × ${item.price.toFixed(2)} Kč</div>` : ''}
          ${showSku && barcode ? `<div style="font-size: ${is58mm ? '7px' : '8px'}; color: #777;">Kód: ${barcode}</div>` : ''}
          ${itemDensity === 'standard' && showVat ? `<div style="font-size: ${is58mm ? '7.5px' : '8.5px'}; color: #555;">DPH ${item.vat}%</div>` : ''}
        </td>
        <td style="text-align: center; width: 14%; padding: ${itemDensity === 'compact' ? '2px 0' : '4px 0'}; font-weight: 800; font-size: ${is58mm ? '9.5px' : '12px'};">${qtyFormatted}${isWeighted ? ' ' + unitStr : ''}</td>
        <td style="text-align: right; width: 34%; padding: ${itemDensity === 'compact' ? '2px 0' : '4px 0'}; font-weight: ${boldPrices ? '900' : '500'}; font-family: monospace; font-size: ${is58mm ? '10px' : '13px'}; white-space: nowrap;"><span style="${tallCss}">${money(lineTotals[idx])}&nbsp;Kč</span></td>
      </tr>
    `;
  }).join('');

  const taxHtml = (taxMatrixStyle !== 'none' && saleData.taxSummary) ? (
    isA4 ? `
      <table style="width:100%; border-collapse:collapse; font-size:11px; margin-top:8px; border:1px solid #d1d5db;">
        <thead>
          <tr style="background:#f3f4f6; border-bottom:1px solid #d1d5db; text-align:left;">
            <th style="padding:6px; text-align:left;">Sazba DPH</th>
            <th style="padding:6px; text-align:right;">Základ daně (Netto)</th>
            <th style="padding:6px; text-align:right;">Výše DPH</th>
            <th style="padding:6px; text-align:right;">Celkem s DPH (Brutto)</th>
          </tr>
        </thead>
        <tbody>
          ${Object.values(saleData.taxSummary).map(t => `
            <tr style="border-bottom:1px solid #e5e7eb;">
              <td style="padding:6px; text-align:left; font-weight:600;">${t.rate}%</td>
              <td style="padding:6px; text-align:right;">${t.net.toFixed(2)} Kč</td>
              <td style="padding:6px; text-align:right;">${t.tax.toFixed(2)} Kč</td>
              <td style="padding:6px; text-align:right; font-weight:700;">${t.gross.toFixed(2)} Kč</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    ` : (taxMatrixStyle === 'compact' || is58mm ? `
      <table style="width:100%; border-collapse:collapse; font-size:8.5px; margin-top:3px;">
        <thead>
          <tr style="border-bottom:1px dashed #000; text-align:left; font-weight:900;">
            <th style="text-align:left; padding: 2px 0;">Sazba</th>
            <th style="text-align:right; padding: 2px 0;">Základ</th>
            <th style="text-align:right; padding: 2px 0;">Daň</th>
          </tr>
        </thead>
        <tbody>
          ${Object.values(saleData.taxSummary).map(t => `
            <tr>
              <td style="text-align:left; font-weight:bold; padding: 2px 0;">${t.rate}%</td>
              <td style="text-align:right; font-family:monospace; padding: 2px 0;">${t.net.toFixed(2)}</td>
              <td style="text-align:right; font-family:monospace; padding: 2px 0;">${t.tax.toFixed(2)}</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    ` : `
      <table style="width:100%; border-collapse:collapse; font-size:9.5px; margin-top:3px;">
        <thead>
          <tr style="border-bottom:1px dashed #000; text-align:left; font-weight:900;">
            <th style="text-align:left; padding: 2px 0;">Sazba</th>
            <th style="text-align:right; padding: 2px 0;">Základ</th>
            <th style="text-align:right; padding: 2px 0;">Daň</th>
            <th style="text-align:right; padding: 2px 0;">Brutto</th>
          </tr>
        </thead>
        <tbody>
          ${Object.values(saleData.taxSummary).map(t => `
            <tr>
              <td style="text-align:left; font-weight:bold; padding: 2px 0;">${t.rate}%</td>
              <td style="text-align:right; font-family:monospace; padding: 2px 0;">${t.net.toFixed(2)} Kč</td>
              <td style="text-align:right; font-family:monospace; padding: 2px 0;">${t.tax.toFixed(2)} Kč</td>
              <td style="text-align:right; font-family:monospace; font-weight:bold; padding: 2px 0;">${t.gross.toFixed(2)} Kč</td>
            </tr>
          `).join('')}
        </tbody>
      </table>
    `)
  ) : '';

  const fik = escapeHtml(saleData.fik || saleData.pok || saleData.fik_code);
  const bkp = escapeHtml(saleData.bkp || saleData.bkp_code);
  const pkp = escapeHtml(saleData.pkp);

  const payLabel = saleData.paymentMethod === 'cash' ? 'HOTOVOST' : saleData.paymentMethod === 'card' ? 'KARTA' : saleData.paymentMethod === 'split' ? 'KOMBINOVANÁ' : 'QR PLATBA';

  // QR Code Generation
  let qrCodeDataUrl = null;
  if (qrType === 'spayd') {
    const rawIban = (storeConfig?.bankAccountIban || '').replace(/\s/g, '').toUpperCase();
    if (rawIban && rawIban !== 'CZ6508000000001234567890') {
      const storeMsg = (storeConfig?.storeName || 'VoltFlow POS').slice(0, 30);
      const spaydPayload = `SPD*1.0*ACC:${rawIban}*AM:${(saleData.totalAmount || 0).toFixed(2)}*CC:CZK*X-VS:${saleData.receiptNumber || '1'}*MSG:${storeMsg}`;
      qrCodeDataUrl = generateQrDataUrl(spaydPayload, 150);
    }
  } else if (qrType === 'url' && storeConfig?.receiptQrCodeUrl) {
    qrCodeDataUrl = generateQrDataUrl(storeConfig.receiptQrCodeUrl, 150);
  }

  // Barcode Generation for Fast Scan & Refund
  let receiptBarcodeSvgHtml = '';
  if (showBarcode && saleData.receiptNumber) {
    const bcData = generateBarcodeSVG(saleData.receiptNumber, {
      height: is58mm ? 36 : 46,
      barWidth: is58mm ? 1.5 : 1.8,
      quietZone: 8
    });
    if (bcData && bcData.rects) {
      const rectsHtml = bcData.rects.map(r => `<rect x="${r.x}" y="0" width="${r.width}" height="${r.height}" fill="#000" />`).join('');
      receiptBarcodeSvgHtml = `
        <div class="center" style="margin: 6px 0 2px 0;">
          <svg width="${bcData.svgWidth}" height="${bcData.svgHeight}" viewBox="0 0 ${bcData.svgWidth} ${bcData.svgHeight}" style="display:inline-block; max-width: 90%;">
            ${rectsHtml}
            <text x="${bcData.svgWidth / 2}" y="${bcData.svgHeight - 4}" text-anchor="middle" font-size="${is58mm ? '8px' : '9.5px'}" font-family="monospace" font-weight="bold" fill="#000">${escapeHtml(bcData.text)}</text>
          </svg>
        </div>
      `;
    }
  }

  // Multi-line footer
  const footerRaw = storeConfig?.receiptFooterLines || storeConfig?.receiptFooter || 'Děkujeme za váš nákup!';
  const footerLinesHtml = footerRaw.split('\n').filter(l => l.trim()).map(l => `<div>${escapeHtml(l.trim())}</div>`).join('');

  if (isA4) {
    return `
      <!DOCTYPE html>
      <html>
        <head>
          <title>Faktura / Daňový doklad č. ${receiptNum}</title>
          <style>
            @page { margin: 15mm; size: A4; }
            body { font-family: system-ui, -apple-system, sans-serif; font-size: 11px; color: #1f2937; margin: 0; padding: 0; background: #fff; }
            .invoice-card { max-width: 800px; margin: 0 auto; padding: 24px; border: 1px solid #e5e7eb; border-radius: 8px; }
            .inv-header { display: flex; justify-content: space-between; border-bottom: 2px solid #2563eb; padding-bottom: 16px; margin-bottom: 20px; }
            .inv-title { font-size: 22px; font-weight: ${boldStore ? '800' : '600'}; color: #1e3a8a; margin: 0; }
            .inv-meta { font-size: 12px; color: #4b5563; text-align: right; }
            .inv-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 24px; margin-bottom: 20px; }
            .inv-box { background: #f9fafb; border: 1px solid #f3f4f6; border-radius: 6px; padding: 12px 16px; }
            .inv-box-title { font-size: 10px; font-weight: 700; text-transform: uppercase; color: #6b7280; margin-bottom: 6px; }
            table { width: 100%; border-collapse: collapse; margin-top: 12px; }
            th { background: #f3f4f6; padding: 8px; font-weight: 700; color: #374151; font-size: 11px; }
            .grand-total-box { background: #eff6ff; border: 2px solid #bfdbfe; border-radius: 8px; padding: 16px; margin-top: 20px; display: flex; justify-content: space-between; align-items: center; }
          </style>
        </head>
        <body>
          <div class="invoice-card">
            <div class="inv-header">
              <div>
                <h1 class="inv-title">${isRefund ? 'STORNO DOKLAD / DOBROPIS' : 'FAKTURA - DAŇOVÝ DOKLAD'}</h1>
                <div style="font-size: 14px; font-weight: 700; color: #2563eb; margin-top: 4px;">Číslo dokladu: ${receiptNum}</div>
              </div>
              <div class="inv-meta">
                <div>Datum vystavení: <strong>${parseSaleTimestamp(saleData.timestamp).toLocaleString('cs-CZ')}</strong></div>
                <div>Způsob úhrady: <strong>${payLabel}</strong></div>
                ${showCashier ? `<div>Obsluha: <strong>${cashierName}</strong></div>` : ''}
                ${isRefund && origNumber ? `<div style="color: #dc2626; font-weight: 700; margin-top: 2px;">Původní doklad: #${origNumber}</div>` : ''}
              </div>
            </div>

            <div class="inv-grid">
              <div class="inv-box">
                <div class="inv-box-title">Dodavatel (Prodejce)</div>
                <div style="font-size: 14px; font-weight: 800; color: #111827;">${storeName}</div>
                <div>${street}</div>
                <div>${city}</div>
                ${sellerIds ? `<div style="margin-top: 6px; font-weight: 600;">${sellerIds} (${vatBadge})</div>` : ''}
                ${showContacts && (phone || email) ? `<div style="font-size: 10px; color: #4b5563; margin-top: 3px;">${[phone && `Tel: ${phone}`, email && `Email: ${email}`].filter(Boolean).join(' • ')}</div>` : ''}
                ${registerIds('Provozovna č.') ? `<div style="font-size: 10px; color: #6b7280; margin-top: 2px;">${registerIds('Provozovna č.')}</div>` : ''}
              </div>
              <div class="inv-box">
                <div class="inv-box-title">Odběratel (Zákazník)</div>
                <div style="font-size: 13px; font-weight: 700; color: #374151;">Koncový zákazník</div>
                <div style="font-size: 11px; color: #6b7280; margin-top: 4px;">Běžný maloobchodní prodej</div>
              </div>
            </div>

            <table>
              <thead>
                <tr>
                  <th style="width: 40px; text-align: center;">#</th>
                  <th style="text-align: left;">Položka / Název zboží</th>
                  <th style="width: 70px; text-align: center;">Množství</th>
                  <th style="width: 90px; text-align: right;">Jedn. cena</th>
                  <th style="width: 60px; text-align: center;">DPH %</th>
                  <th style="width: 100px; text-align: right;">Celkem s DPH</th>
                </tr>
              </thead>
              <tbody>
                ${itemsHtml}
              </tbody>
            </table>

            <div class="grand-total-box">
              <div>
                <div style="font-size: 12px; font-weight: 700; text-transform: uppercase; color: #1e40af;">Celkem k úhradě včetně DPH</div>
                <div style="font-size: 11px; color: #3b82f6;">Způsob úhrady: ${payLabel}</div>
              </div>
              <div style="font-size: 24px; font-weight: ${boldTotal ? '900' : '700'}; color: #1e3a8a;">${saleData.totalAmount.toFixed(2)} Kč</div>
            </div>

            ${taxHtml}

            ${qrCodeDataUrl ? `
              <div style="margin-top: 16px; text-align: center;">
                <img src="${qrCodeDataUrl}" alt="QR Platba" style="width: 120px; height: 120px;" />
                <div style="font-size: 9px; color: #4b5563; font-weight: 700; margin-top: 2px;">QR Platba pro bankovní převod</div>
              </div>
            ` : ''}

            <div style="margin-top: 24px; border-top: 1px dashed #d1d5db; padding-top: 12px; font-size: 10px; color: #6b7280; display: flex; justify-content: space-between;">
              <div>
                ${(storeConfig?.eetEnabled && (fik || bkp || pkp)) ? `EET FIK: ${fik || 'N/A'} | BKP: ${bkp || 'N/A'}` : ''}
              </div>
              <div style="font-weight: ${boldFooter ? '700' : '400'};">${footerLinesHtml}</div>
            </div>
          </div>
          <script>
            window.onload = function() {
              window.print();
              setTimeout(function() { window.close(); }, 500);
            };
          </script>
        </body>
      </html>
    `;
  }

  // Title Box Render
  let titleBoxHtml = '';
  const rawTitle = isRefund ? `↩️ STORNO DOKLAD č. ${receiptNum}` : `DAŇOVÝ DOKLAD č. ${receiptNum}`;
  if (titleStyle === 'framed') {
    titleBoxHtml = `
      <div style="border: 1.5px solid #000; padding: 4px 6px; margin: 6px 0; font-size: ${is58mm ? (isCompactFont ? '9px' : '10px') : (isCompactFont ? '11px' : '12.5px')}; font-weight: 900; letter-spacing: 0.5px; text-align: center;">
        ${rawTitle}
      </div>
    `;
  } else if (titleStyle === 'banner') {
    titleBoxHtml = `
      <div style="border-top: 1px dashed #000; border-bottom: 1px dashed #000; padding: 4px 0; margin: 6px 0; font-size: ${is58mm ? (isCompactFont ? '9.5px' : '10.5px') : (isCompactFont ? '11.5px' : '13px')}; font-weight: 900; letter-spacing: 0.5px; text-align: center;">
        ══ ${rawTitle} ══
      </div>
    `;
  } else if (titleStyle === 'classic') {
    titleBoxHtml = `
      <div style="border-top: 1px solid #000; border-bottom: 1px solid #000; padding: 4px 0; margin: 6px 0; font-size: ${is58mm ? (isCompactFont ? '9px' : '10px') : (isCompactFont ? '11px' : '12.5px')}; font-weight: 900; text-align: center;">
        ${rawTitle}
      </div>
    `;
  } else {
    titleBoxHtml = `
      <div style="padding: 3px 0; margin: 4px 0; font-size: ${is58mm ? (isCompactFont ? '9px' : '10px') : (isCompactFont ? '10.5px' : '12px')}; font-weight: 900; text-align: center;">
        ${rawTitle}
      </div>
    `;
  }

  return `
    <!DOCTYPE html>
    <html>
      <head>
        <title>Účtenka č. ${receiptNum}</title>
        <style>
          @page { margin: 0; size: auto; }
          body { font-family: 'Consolas', 'Courier New', Courier, monospace; font-size: ${fontSize}; line-height: ${(isCompactFont ? 1.2 : 1.35) * lineScale}; margin: 0; padding: 0; background: #fff; color: #000; font-weight: 400; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
          .receipt-box { width: ${printWidth}; max-width: ${printWidth}; margin: 0 auto; padding: ${topMargin * 2}mm 1mm ${bottomMargin * 2 + 2}mm 1mm; box-sizing: border-box; text-align: left; }
          .center { text-align: center; }
          .bold { font-weight: 900; }
          table { width: 100%; border-collapse: collapse; margin: 4px 0; table-layout: fixed; }
          .total-row { display: flex; justify-content: space-between; font-size: ${is58mm ? (isCompactFont ? '12px' : '13px') : (isCompactFont ? '14px' : '16px')}; font-weight: ${boldTotal ? '900' : '700'}; }
        </style>
      </head>
      <body>
        <div class="receipt-box">
          ${showLogo && logoBase64 ? `
            <div class="center" style="margin-bottom: 6px;">
              <img src="${logoBase64}" alt="Logo" style="max-width: ${is58mm ? '140px' : '180px'}; max-height: 60px; object-fit: contain; filter: grayscale(100%); margin: 0 auto; display: block;" />
            </div>
          ` : ''}
          <div class="center" style="font-size: ${is58mm ? (isCompactFont ? '12px' : '13px') : (isCompactFont ? '15px' : '17px')}; font-weight: ${boldStore ? '900' : '700'}; text-transform: uppercase; letter-spacing: 0.5px;">${storeDisplayName || storeName}</div>
          <div class="center" style="font-size: ${is58mm ? '9px' : '11.5px'}; color: #333;">${street}</div>
          <div class="center" style="font-size: ${is58mm ? '9px' : '11.5px'}; color: #333;">${city}</div>
          ${storeDisplayName && storeName && storeName !== storeDisplayName ? `<div class="center" style="font-size: ${is58mm ? '8.5px' : '10.5px'}; color: #555; margin-top: 2px;">${storeName}</div>` : ''}
          ${sellerIds ? `<div class="center" style="margin-top:2px; font-size: ${is58mm ? '8.5px' : '11px'}; font-weight: 700;">${sellerIds} (${vatBadge})</div>` : ''}
          ${showContacts && (phone || email) ? `
            <div class="center" style="font-size: ${is58mm ? '8px' : '10px'}; color: #444; margin-top: 1px;">
              ${[phone && `Tel: ${phone}`, email && `Email: ${email}`].filter(Boolean).join(' • ')}
            </div>
          ` : ''}
          ${registerIds('Provozovna') ? `<div class="center" style="font-size: ${is58mm ? '8px' : '9.5px'}; color: #555; margin-top: 2px;">${registerIds('Provozovna')}</div>` : ''}
          ${customHeader ? `
            <div class="center bold" style="margin: 4px 0; padding: 3px 6px; font-size: ${is58mm ? '8.5px' : '10.5px'}; border: 1px dashed #64748b; border-radius: 2px; background: rgba(0,0,0,0.03);">
              ${customHeader}
            </div>
          ` : ''}

          ${titleBoxHtml}


          ${isRefund && origNumber ? `<div class="center bold" style="font-size: ${is58mm ? '8.5px' : '10.5px'}; color: #dc2626;">Původní doklad č.: #${origNumber}</div>` : ''}
          ${isRefund && reasonText ? `<div class="center" style="font-size: ${is58mm ? '8.5px' : '10.5px'}; font-style: italic;">Důvod: ${reasonText}</div>` : ''}
          <div class="center" style="font-size: ${is58mm ? '8.5px' : '10.5px'}; margin-top:2px;">Datum & čas: <b>${parseSaleTimestamp(saleData.timestamp).toLocaleString('cs-CZ')}</b></div>
          ${showCashier ? `<div class="center" style="font-size: ${is58mm ? '8px' : '10px'}; color: #444;">Obsluha: ${cashierName}</div>` : ''}

          ${sepDividerHtml}

          <table>
            <thead>
              <tr style="border-bottom: 1.5px dashed #000; font-size: ${is58mm ? '9px' : '11.5px'}; text-transform: uppercase;">
                <th style="text-align:left; width:52%; padding: 3px 0;">Položka</th>
                <th style="text-align:center; width:14%; padding: 3px 0;">Ks</th>
                <th style="text-align:right; width:34%; padding: 3px 0;">Cena</th>
              </tr>
            </thead>
            <tbody>
              ${itemsHtml}
            </tbody>
          </table>

          ${totals.rounding !== 0 ? `
            <div style="font-size: ${is58mm ? '8.5px' : '10px'}; margin: 4px 0 0;">
              <div style="display:flex; justify-content:space-between;"><span>Mezisoučet:</span><span>${money(totals.exact)} Kč</span></div>
              <div style="display:flex; justify-content:space-between;"><span>Zaokrouhlení:</span><span>${money(totals.rounding, { signed: true })} Kč</span></div>
            </div>
          ` : ''}
          <div style="border-top: 2px dashed #000; border-bottom: 3px double #000; padding: 6px 0; margin: 5px 0;">
            <div class="total-row">
              <span>CELKEM K ${isRefund ? 'VRÁCENÍ' : 'ÚHRADĚ'}</span>
              <span>${money(totals.payable)} Kč</span>
            </div>
          </div>

          <div style="font-size: ${is58mm ? '8.5px' : '10px'}; margin: 4px 0;">
            <div style="display:flex; justify-content:space-between;">
              <span>Způsob úhrady:</span>
              <span class="bold" style="letter-spacing: 0.5px;">${payLabel}</span>
            </div>
            ${saleData.paymentMethod === 'split' && saleData.splitDetails ? `
              <div style="font-size: ${is58mm ? '7.5px' : '9px'}; margin-top:2px;">
                <div style="display:flex; justify-content:space-between;"><span>- Uhrazeno Hotově:</span><span class="bold">${money(saleData.splitDetails.cash)} Kč</span></div>
                <div style="display:flex; justify-content:space-between;"><span>- Uhrazeno Kartou:</span><span class="bold">${money(saleData.splitDetails.card)} Kč</span></div>
              </div>
            ` : ''}
            ${saleData.paymentMethod === 'cash' && !isRefund && Number(saleData.tenderedAmount) > 0 ? `
              <div style="display:flex; justify-content:space-between;"><span>Přijatá hotovost:</span><span class="bold">${money(saleData.tenderedAmount)} Kč</span></div>
              <div style="display:flex; justify-content:space-between;"><span>Vrácená hotovost:</span><span class="bold" style="color: #059669;">${money(saleData.changeDue)} Kč</span></div>
            ` : ''}
          </div>

          ${taxMatrixStyle !== 'none' ? `
            ${sepDividerHtml}
            <div style="font-size: ${is58mm ? '8.5px' : '10px'}; font-weight: 900; margin-bottom: 2px;">REKAPITULACE DPH:</div>
            ${taxHtml}
          ` : ''}

          ${storeConfig?.eetEnabled && (fik || bkp || pkp) ? `
            ${sepDividerHtml}
            <div class="center" style="font-size: ${is58mm ? '7.5px' : '8.5px'}; word-break: break-all;">
              <div class="bold">${fik ? 'EET 2.0' : 'EET: čeká na odeslání'}</div>
              ${fik ? `<div>FIK: ${fik}</div>` : ''}
              ${bkp ? `<div>BKP: ${bkp}</div>` : ''}
              ${pkp && !fik ? `<div>PKP: ${pkp.slice(0, 32)}...</div>` : ''}
            </div>
          ` : ''}

          ${qrCodeDataUrl ? `
            <div class="center" style="margin-top: 6px;">
              ${sepDividerHtml}
              <div style="font-size: ${is58mm ? '7.5px' : '9px'}; font-weight: 800; margin-bottom: 3px;">
                ${qrType === 'spayd' ? 'QR PLATBA (PŘEVOD NA ÚČET)' : 'ELEKTRONICKÁ ÚČTENKA'}
              </div>
              <img src="${qrCodeDataUrl}" alt="QR" style="width: ${is58mm ? '100px' : '130px'}; height: ${is58mm ? '100px' : '130px'}; display: block; margin: 0 auto;" />
            </div>
          ` : ''}

          ${receiptBarcodeSvgHtml ? `
            ${sepDividerHtml}
            ${receiptBarcodeSvgHtml}
          ` : ''}

          ${sepDividerHtml}
          <div class="center" style="font-size: ${is58mm ? '8px' : '9.5px'}; margin-top: 4px; padding-bottom: 4px;">
            <div style="font-weight: ${boldFooter ? '900' : '600'}; font-style: italic;">
              ${footerLinesHtml}
            </div>
            ${showBranding ? `
              <div style="font-size: 7.5px; color: #666; margin-top: 4px;">
                Vystaveno v pokladním systému VoltFlow POS
              </div>
            ` : ''}
          </div>
        </div>
        <script>
          window.onload = function() {
            window.print();
            setTimeout(function() { window.close(); }, 500);
          };
        </script>
      </body>
    </html>
  `;
}

