import React from 'react';
import { AlertTriangle } from 'lucide-react';
import { useTranslation } from '../i18n/LanguageContext.jsx';

// Shown when the EET certificate has under 14 days left and its automatic renewal keeps failing.
export default function EetCertBanner({ daysLeft = null }) {
  const { t } = useTranslation();
  if (daysLeft === null || daysLeft === undefined) return null;
  return (
    <div
      role="alert"
      className="eet-cert-banner"
      style={{
        display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.6rem',
        padding: '0.4rem 1rem', fontWeight: 700, background: 'var(--accent-red)', color: '#ffffff'
      }}
    >
      <AlertTriangle size={16} />
      <span>{t('nav.eet_cert_renew_failing', { days: daysLeft })}</span>
    </div>
  );
}
