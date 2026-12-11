import React from 'react';
import { Calendar, ChevronLeft, ChevronRight, Filter } from 'lucide-react';
import { useTranslation } from '../../i18n/LanguageContext.jsx';
import { formatLocalDate } from '../../utils/dateUtils';

export default function SalesPeriodBar({
  periodFilter,
  onSelectPreset,
  periodBadgeLabel,
  onStepPeriod,
  fromDate,
  toDate,
  setFromDate,
  setToDate,
  onOpenCalendar,
  onOpenRangeModal,
  totalMatchingSales
}) {
  const { t } = useTranslation();

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
      {/* Preset Filter Chips & Stepper */}
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        flexWrap: 'wrap',
        gap: '0.45rem',
        background: 'var(--bg-card)',
        padding: '0.35rem 0.65rem',
        borderRadius: 'var(--radius-md)',
        border: '1px solid var(--border-color)'
      }}>
        {/* Chips row */}
        <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap', alignItems: 'center' }}>
          <button type="button"
            className={`nav-tab ${periodFilter === 'today' ? 'active' : ''}`}
            style={{ padding: '0.28rem 0.6rem', fontSize: '0.8rem' }}
            onClick={() => onSelectPreset('today')}
          >
            {t('history.period_today')}
          </button>

          <button type="button"
            className={`nav-tab ${periodFilter === 'yesterday' ? 'active' : ''}`}
            style={{ padding: '0.28rem 0.6rem', fontSize: '0.8rem' }}
            onClick={() => onSelectPreset('yesterday')}
          >
            {t('history.period_yesterday')}
          </button>

          <button type="button"
            className={`nav-tab ${periodFilter === 'week' ? 'active' : ''}`}
            style={{ padding: '0.28rem 0.6rem', fontSize: '0.8rem' }}
            onClick={() => onSelectPreset('week')}
          >
            {t('history.period_week')}
          </button>

          <button type="button"
            className={`nav-tab ${periodFilter === 'month' ? 'active' : ''}`}
            style={{ padding: '0.28rem 0.6rem', fontSize: '0.8rem' }}
            onClick={() => onSelectPreset('month')}
          >
            {t('history.period_month')}
          </button>

          <button type="button"
            className={`nav-tab ${periodFilter === 'year' ? 'active' : ''}`}
            style={{ padding: '0.28rem 0.6rem', fontSize: '0.8rem' }}
            onClick={() => onSelectPreset('year')}
          >
            {t('history.period_year')}
          </button>

          <button type="button"
            className={`nav-tab ${periodFilter === 'all' ? 'active' : ''}`}
            style={{ padding: '0.28rem 0.6rem', fontSize: '0.8rem' }}
            onClick={() => onSelectPreset('all')}
          >
            {t('history.all_period')}
          </button>

          <button type="button"
            className={`nav-tab ${periodFilter === 'custom' ? 'active' : ''}`}
            style={{ padding: '0.28rem 0.6rem', fontSize: '0.8rem', display: 'flex', alignItems: 'center', gap: '0.3rem' }}
            onClick={() => onSelectPreset('custom')}
          >
            <Filter size={13} />
            <span>{t('history.custom_date')}</span>
          </button>
        </div>

        {/* Stepper Controls (‹ Date Badge ›) */}
        {periodFilter !== 'all' && periodFilter !== 'custom' && (
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', background: 'var(--bg-input)', padding: '0.2rem 0.45rem', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border-color)' }}>
            <button type="button"
              className="nav-tab"
              style={{ padding: '0.2rem 0.45rem', borderRadius: 'var(--radius-sm)' }}
              onClick={() => onStepPeriod('prev')}
              title={t('history.prev_period')}
            >
              <ChevronLeft size={16} />
            </button>

            <div
              style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', padding: '0 0.35rem', cursor: 'pointer' }}
              onClick={() => onOpenCalendar('reference')}
              title={t('history.jump_date')}
            >
              <Calendar size={14} style={{ color: 'var(--accent-emerald)' }} />
              <span style={{ fontWeight: '700', fontSize: '0.82rem', color: 'var(--text-primary)', textTransform: 'capitalize' }}>
                {periodBadgeLabel}
              </span>
            </div>

            <button type="button"
              className="nav-tab"
              style={{ padding: '0.2rem 0.45rem', borderRadius: 'var(--radius-sm)' }}
              onClick={() => onStepPeriod('next')}
              title={t('history.next_period')}
            >
              <ChevronRight size={16} />
            </button>
          </div>
        )}
      </div>

      {/* Custom Date Range Picker Block */}
      {periodFilter === 'custom' && (
        <div style={{
          background: 'var(--bg-card)',
          padding: '0.45rem 0.75rem',
          borderRadius: 'var(--radius-md)',
          border: '1px solid var(--accent-blue)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '0.5rem'
        }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="primary-btn"
              onClick={onOpenRangeModal}
              style={{
                padding: '0.55rem 1rem',
                background: 'var(--accent-blue)',
                color: '#ffffff',
                borderRadius: 'var(--radius-md)',
                fontWeight: '700',
                fontSize: '0.9rem',
                display: 'flex',
                alignItems: 'center',
                gap: '0.5rem',
                cursor: 'pointer',
                border: 'none',
                boxShadow: 'var(--shadow-sm)'
              }}
            >
              <Calendar size={18} />
              <span>Vybrat Rozsah Dat (Vedle Sebe)</span>
            </button>

            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <button
                type="button"
                className="nav-tab"
                onClick={() => onOpenCalendar('from')}
                style={{
                  padding: '0.45rem 0.75rem',
                  background: 'var(--bg-input)',
                  border: '1px solid var(--accent-blue)',
                  borderRadius: 'var(--radius-md)',
                  color: 'var(--text-primary)',
                  fontFamily: 'var(--font-mono)',
                  fontSize: '0.88rem',
                  fontWeight: '700',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  cursor: 'pointer'
                }}
              >
                <span>OD: {fromDate ? fromDate.split('-').reverse().join('. ') : 'Vybrat'}</span>
              </button>

              <span style={{ color: 'var(--text-muted)', fontWeight: '700' }}>➔</span>

              <button
                type="button"
                className="nav-tab"
                onClick={() => onOpenCalendar('to')}
                style={{
                  padding: '0.45rem 0.75rem',
                  background: 'var(--bg-input)',
                  border: '1px solid var(--accent-purple)',
                  borderRadius: 'var(--radius-md)',
                  color: 'var(--text-primary)',
                  fontFamily: 'var(--font-mono)',
                  fontSize: '0.88rem',
                  fontWeight: '700',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                  cursor: 'pointer'
                }}
              >
                <span>DO: {toDate ? toDate.split('-').reverse().join('. ') : 'Vybrat'}</span>
              </button>
            </div>
          </div>

          <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap', alignItems: 'center' }}>
            <button type="button"
              className="nav-tab"
              style={{ padding: '0.35rem 0.7rem', fontSize: '0.8rem' }}
              onClick={() => {
                const today = new Date();
                const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 6);
                setFromDate(formatLocalDate(d));
                setToDate(formatLocalDate(today));
              }}
            >
              {t('history.last_7')}
            </button>

            <button type="button"
              className="nav-tab"
              style={{ padding: '0.35rem 0.7rem', fontSize: '0.8rem' }}
              onClick={() => {
                const today = new Date();
                const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 29);
                setFromDate(formatLocalDate(d));
                setToDate(formatLocalDate(today));
              }}
            >
              {t('history.last_30')}
            </button>

            <button type="button"
              className="nav-tab"
              style={{ padding: '0.35rem 0.7rem', fontSize: '0.8rem' }}
              onClick={() => {
                const today = new Date();
                const firstOfLastMonth = new Date(today.getFullYear(), today.getMonth() - 1, 1);
                const lastOfLastMonth = new Date(today.getFullYear(), today.getMonth(), 0);
                setFromDate(formatLocalDate(firstOfLastMonth));
                setToDate(formatLocalDate(lastOfLastMonth));
              }}
            >
              {t('history.last_month')}
            </button>
          </div>

          <span className="status-badge" style={{ padding: '0.45rem 0.85rem', fontSize: '0.82rem', fontWeight: '700', background: 'rgba(59, 130, 246, 0.15)', color: 'var(--accent-blue)', borderColor: 'rgba(59, 130, 246, 0.3)' }}>
            {t('history.txn_badge', { n: totalMatchingSales })}
          </span>
        </div>
      )}
    </div>
  );
}
