import React from 'react';
import { RefreshCw, Wifi, Clock, AlertTriangle, X } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext.jsx';

export default function PendingSyncModal({ pendingCount, isLoading, onSync, onSnooze }) {
  const { t } = useTranslation();
  return (
    <div className="modal-overlay" onClick={onSnooze}>
      <div className="modal-card pending-sync-modal" onClick={e => e.stopPropagation()} style={{ maxWidth: '520px' }}>
        <div className="modal-header header-warning">
          <div className="modal-header-title">
            <AlertTriangle className="icon-warning" size={24} />
            <h2>{t('pending_sync.title')}</h2>
          </div>
          <button type="button" className="close-modal-btn" onClick={onSnooze} disabled={isLoading} title={t('common.close')}>
            <X size={18} />
          </button>
        </div>

        <div className="modal-body" style={{ gap: '1rem' }}>
          <div className="sync-status-card">
            <div className="sync-status-icon">
              <Wifi size={32} className="text-accent" />
            </div>
            <div className="sync-status-info">
              <h3>{t('pending_sync.heading')}</h3>
              <p>
                {t('pending_sync.body_before')}<strong>{t('pending_sync.body_bold', { n: pendingCount })}</strong>{t('pending_sync.body_after')}
              </p>
            </div>
          </div>

          <div className="sync-notice-box">
            <p style={{ margin: 0 }}>
              {t('pending_sync.law')}
            </p>
          </div>
        </div>

        <div className="modal-footer footer-split">
          <button type="button"
            className="btn btn-secondary"
            onClick={onSnooze}
            disabled={isLoading}
            style={{
              flex: 1,
              padding: '0.85rem 1rem',
              background: 'var(--bg-input)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-color)',
              borderRadius: 'var(--radius-md)',
              fontWeight: '700',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '0.5rem',
              cursor: 'pointer'
            }}
          >
            <Clock size={18} />
            <span>{t('pending_sync.snooze')}</span>
          </button>

          <button type="button"
            className="btn"
            onClick={onSync}
            disabled={isLoading}
            style={{
              flex: 1,
              padding: '0.85rem 1rem',
              background: 'var(--accent-emerald)',
              color: '#ffffff',
              border: 'none',
              borderRadius: 'var(--radius-md)',
              fontWeight: '700',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '0.5rem',
              cursor: 'pointer'
            }}
          >
            <RefreshCw size={18} className={isLoading ? 'spin-icon' : ''} />
            <span>{isLoading ? t('pending_sync.sending') : t('pending_sync.sync_now')}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
