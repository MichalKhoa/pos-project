import React from 'react';
import { useTranslation } from '../../i18n/LanguageContext.jsx';
import { Printer, RotateCcw, FileText } from 'lucide-react';

export default function ReceiptActionButtons({
  isPrinting,
  storeConfig,
  onPrint,
  onNewSale,
  isInvoice,
  onPrintA4Invoice
}) {
  const { t } = useTranslation();
  return (
    <div style={{ display: 'flex', gap: '0.5rem', width: '100%', marginBottom: '0.85rem', flexWrap: 'wrap' }}>
      <button type="button"
        className="pay-btn pay-btn-card"
        style={{ flex: 1, height: '48px', fontSize: '0.85rem' }}
        onClick={() => onPrint(false)}
        disabled={isPrinting}
      >
        <Printer size={16} />
        <span>{isPrinting ? t('receipt.printing_short') : (isInvoice ? t('receipt.print_invoice_thermo') : (storeConfig?.directHardwarePrint !== false ? t('receipt.print_direct') : t('receipt.print_plain')))}</span>
      </button>

      <button type="button"
        className="pay-btn pay-btn-cash"
        style={{ flex: 1, height: '48px', fontSize: '0.85rem' }}
        onClick={onNewSale}
      >
        <RotateCcw size={16} />
        <span>{t('receipt.new_sale')}</span>
      </button>

      {/* A4 Printable Invoice Button */}
      {isInvoice && onPrintA4Invoice && (
        <button
          type="button"
          className="pay-btn"
          style={{
            width: '100%',
            height: '46px',
            fontSize: '0.88rem',
            background: 'rgba(59, 130, 246, 0.15)',
            border: '1px solid var(--accent-blue)',
            color: 'var(--accent-blue)',
            fontWeight: '700',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '0.5rem',
            cursor: 'pointer'
          }}
          onClick={onPrintA4Invoice}
        >
          <FileText size={18} />
          <span>{t('receipt.print_a4')}</span>
        </button>
      )}

      {/* Debug Preview Window Button */}
      {storeConfig?.directHardwarePrint !== false && (
        <button
          type="button"
          className="key-btn"
          style={{ width: '100%', height: '34px', fontSize: '0.75rem', color: 'var(--text-muted)' }}
          onClick={() => onPrint(true)}
          title={t('receipt.debug_title')}
        >
          {t('receipt.debug_label')}
        </button>
      )}
    </div>
  );
}
