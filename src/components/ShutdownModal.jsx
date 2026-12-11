import React, { useState } from 'react';
import { Power, AlertTriangle, CheckCircle, X, LogOut } from 'lucide-react';
import { shutdownBackend } from '../api/posApi';
import { useTranslation } from '../i18n/LanguageContext.jsx';

export default function ShutdownModal({ pendingCount, onClose }) {
  const { t } = useTranslation();
  const [isShuttingDown, setIsShuttingDown] = useState(false);
  const [isDone, setIsDone] = useState(false);

  const handleConfirmShutdown = () => {
    setIsShuttingDown(true);
    // Non-blocking fire-and-forget request to backend
    shutdownBackend().catch(err => console.warn('Shutdown dispatched:', err));

    setTimeout(() => {
      setIsDone(true);
      try {
        window.close();
      } catch {
        // Window close blocked by browser security policy
      }
    }, 400);
  };

  if (isDone) {
    return (
      <div className="modal-overlay">
        <div className="modal-card" style={{ maxWidth: '480px', textAlign: 'center', padding: '2.5rem' }}>
          <CheckCircle size={64} style={{ color: 'var(--accent-emerald)', margin: '0 auto 1rem auto' }} />
          <h2 style={{ fontSize: '1.4rem', fontWeight: '700', marginBottom: '0.5rem', color: '#fff' }}>
            {t('shutdown.done_title')}
          </h2>
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.95rem', lineHeight: '1.5', margin: 0 }}>
            {t('shutdown.done_text')}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-card" onClick={e => e.stopPropagation()} style={{ maxWidth: '520px' }}>
        <div className="modal-header" style={{ borderBottom: '2px solid var(--accent-rose)' }}>
          <div className="modal-header-title">
            <Power size={24} style={{ color: 'var(--accent-rose)' }} />
            <h2>{t('shutdown.title')}</h2>
          </div>
          <button type="button" className="close-modal-btn" onClick={onClose} disabled={isShuttingDown} title={t('common.close')}>
            <X size={18} />
          </button>
        </div>

        <div className="modal-body" style={{ gap: '1rem' }}>
          <div style={{
            background: 'rgba(239, 68, 68, 0.1)',
            border: '1px solid rgba(239, 68, 68, 0.3)',
            borderRadius: 'var(--radius-md)',
            padding: '1.1rem 1.25rem',
            color: 'var(--text-primary)'
          }}>
            <p style={{ margin: 0, fontSize: '0.95rem', lineHeight: '1.5' }}>
              {t('shutdown.confirm_before')}<strong>{t('shutdown.confirm_bold')}</strong>{t('shutdown.confirm_after')}
            </p>
          </div>

          {pendingCount > 0 && (
            <div style={{
              background: 'rgba(245, 158, 11, 0.15)',
              border: '1px solid rgba(245, 158, 11, 0.3)',
              borderRadius: 'var(--radius-md)',
              padding: '0.85rem 1rem',
              display: 'flex',
              alignItems: 'center',
              gap: '0.75rem',
              color: 'var(--accent-amber)',
              fontSize: '0.85rem'
            }}>
              <AlertTriangle size={20} style={{ flexShrink: 0 }} />
              <span>
                {t('shutdown.pending_before')}<strong>{t('shutdown.pending_bold', { n: pendingCount })}</strong>{t('shutdown.pending_after')}
              </span>
            </div>
          )}
        </div>

        <div className="modal-footer footer-split">
          <button type="button"
            data-tour="shutdown-cancel" className="btn btn-secondary"
            onClick={onClose}
            disabled={isShuttingDown}
            style={{
              flex: 1,
              padding: '0.85rem 1rem',
              background: 'var(--bg-input)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-color)',
              borderRadius: 'var(--radius-md)',
              fontWeight: '700',
              cursor: 'pointer'
            }}
          >
            <span>{t('shutdown.keep_selling')}</span>
          </button>

          <button type="button"
            data-tour="shutdown-confirm" className="btn"
            onClick={handleConfirmShutdown}
            disabled={isShuttingDown}
            style={{
              flex: 1,
              padding: '0.85rem 1rem',
              background: 'var(--accent-rose)',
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
            <LogOut size={18} />
            <span>{isShuttingDown ? t('shutdown.shutting_down') : t('shutdown.confirm')}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
