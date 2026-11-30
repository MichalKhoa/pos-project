import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext.jsx';

// Shown while a sale waits for EET: a warning from 24 h, an alert from 44 h of the 48 h limit (audit M3).
export default function EetDeadlineBanner({ level = 'ok', onSend }) {
  const { t } = useTranslation();
  if (level !== 'warn' && level !== 'critical') return null;
  const critical = level === 'critical';
  return (
    <div
      role={critical ? 'alert' : 'status'}
      className={`eet-deadline-banner deadline-${level}`}
      style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.6rem',
        padding: '0.4rem 1rem', fontWeight: 700,
        background: critical ? 'var(--accent-red)' : '#f59e0b',
        color: critical ? '#ffffff' : '#1f1300'
      }}
    >
      <AlertTriangle size={16} />
      <span>{t(`nav.eet_deadline_${level}`)}</span>
      {onSend && (
        <button type="button" onClick={onSend} style={{ minHeight: '32px', padding: '0 0.8rem', borderRadius: '999px', border: '1px solid currentColor', background: 'transparent', color: 'inherit', fontWeight: 700, cursor: 'pointer' }}>
          {t('nav.eet_deadline_send')}
        </button>
      )}
    </div>
  );
}
