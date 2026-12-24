import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor, renderHook } from '@testing-library/react';
import { StoreConfigProvider } from '../context/StoreConfigContext';
import { LanguageProvider } from '../i18n/LanguageContext';
import TechnicianTab from '../components/TechnicianTab';
import EetCertBanner from '../components/EetCertBanner';
import { certRenewalWarningDays, useOfflineSync } from '../hooks/useOfflineSync';
import { translations } from '../i18n/translations';
import * as posApi from '../api/posApi';

vi.mock('../api/posApi', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    fetchEetStatus: vi.fn(),
    uploadEetCert: vi.fn(),
    renewEetCertificate: vi.fn(),
    saveEetAutoRenewBackend: vi.fn().mockResolvedValue({ status: 'SUCCESS' }),
    fetchStoreConfigBackend: vi.fn().mockResolvedValue({}),
    fetchSystemDiagnostics: vi.fn().mockResolvedValue({
      status: 'SUCCESS',
      timestamp: '2026-09-05T02:00:00Z',
      database: { exists: true, size_bytes: 1, wal_size_bytes: 0, integrity: 'ok', sqlite_version: '3' },
      system: { platform: 'linux', python_version: '3', pid: 1, uptime_seconds: 1, cpu_percent: 1, ram_used_mb: 1, ram_total_mb: 2, disk_free_gb: 1, disk_total_gb: 2 },
      eet: { loaded: true, subject: 'CN=X', valid_to: '2028-12-31T23:59:59Z', days_remaining: 10, is_expired: false },
      litestream: { running: false }
    }),
    fetchSystemLogs: vi.fn().mockResolvedValue({ status: 'SUCCESS', lines: [] })
  };
});

vi.mock('../hooks/useTauri', () => ({
  useTauri: () => ({ isTauri: false, restartBackend: vi.fn() })
}));

const renewal = (over = {}) => ({
  state: 'ok', auto_renew: true, days_left: 100, last_attempt_at: null,
  last_error: null, renewed_at: null, request_open: false, load_error: null, ...over
});

const renderTab = () => render(
  <LanguageProvider><StoreConfigProvider><TechnicianTab /></StoreConfigProvider></LanguageProvider>
);

describe('EET certificate renewal in the Technician tab', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    posApi.saveEetAutoRenewBackend.mockResolvedValue({ status: 'SUCCESS' });
  });

  it('shows nothing when the backend sends no renewal block', async () => {
    posApi.fetchEetStatus.mockResolvedValue(null);
    renderTab();
    await waitFor(() => expect(screen.getByText('CN=X')).toBeInTheDocument());
    expect(screen.queryByTestId('eet-renewal')).toBeNull();
  });

  it('playground: explains renewal is production only, with no switch or button', async () => {
    posApi.fetchEetStatus.mockResolvedValue({ renewal: renewal({ state: 'not_applicable' }) });
    renderTab();
    await screen.findByTestId('eet-renewal');
    expect(screen.queryByTestId('eet-auto-renew-switch')).toBeNull();
    expect(screen.queryByTestId('eet-renew-now-btn')).toBeNull();
    expect(screen.getByTestId('eet-renewal').textContent).toMatch(/production/i);
  });

  it('the switch reflects the setting and saves a change', async () => {
    posApi.fetchEetStatus.mockResolvedValue({ renewal: renewal({ auto_renew: true }) });
    renderTab();
    const sw = await screen.findByTestId('eet-auto-renew-switch');
    expect(sw).toBeChecked();
    fireEvent.click(sw);
    await waitFor(() => expect(posApi.saveEetAutoRenewBackend).toHaveBeenCalledWith(false));
    expect(sw).not.toBeChecked();
  });

  it('the switch goes back when the save fails', async () => {
    posApi.saveEetAutoRenewBackend.mockResolvedValue({ status: 'ERROR', message: 'down' });
    posApi.fetchEetStatus.mockResolvedValue({ renewal: renewal({ auto_renew: true }) });
    renderTab();
    const sw = await screen.findByTestId('eet-auto-renew-switch');
    fireEvent.click(sw);
    await waitFor(() => expect(sw).toBeChecked());
  });

  it('shows the last renewal time and the last error', async () => {
    posApi.fetchEetStatus.mockResolvedValue({
      renewal: renewal({ state: 'error', renewed_at: '2026-06-01T10:00:00+00:00', last_error: 'CA unreachable' })
    });
    renderTab();
    expect(await screen.findByTestId('eet-renew-error')).toHaveTextContent('CA unreachable');
    expect(screen.getByTestId('eet-renewal').textContent).toMatch(/2026/);
  });

  it('Renew now calls the endpoint, shows the result and reloads the status', async () => {
    posApi.fetchEetStatus.mockResolvedValue({ renewal: renewal() });
    posApi.renewEetCertificate.mockResolvedValue({ status: 'renewed', message: 'Certificate renewed.' });
    renderTab();
    fireEvent.click(await screen.findByTestId('eet-renew-now-btn'));
    await waitFor(() => expect(posApi.renewEetCertificate).toHaveBeenCalledTimes(1));
    expect(await screen.findByTestId('eet-renew-result')).toHaveTextContent(/obnoven/i);
    await waitFor(() => expect(posApi.fetchEetStatus.mock.calls.length).toBeGreaterThanOrEqual(2));
  });

  it('Renew now shows the backend message when the CA refuses', async () => {
    posApi.fetchEetStatus.mockResolvedValue({ renewal: renewal() });
    posApi.renewEetCertificate.mockResolvedValue({ status: 'error', message: 'CA rejected the renewal: no' });
    renderTab();
    fireEvent.click(await screen.findByTestId('eet-renew-now-btn'));
    expect(await screen.findByTestId('eet-renew-result')).toHaveTextContent('CA rejected the renewal: no');
  });
});

describe('EET certificate upload in the Technician tab', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    posApi.fetchEetStatus.mockResolvedValue({ environment: 'playground', renewal: renewal() });
  });

  it('disables upload until a file is chosen, then uploads and reloads diagnostics', async () => {
    posApi.uploadEetCert.mockResolvedValue({ status: 'SUCCESS', message: 'Certifikát byl úspěšně nahrán a ověřen.' });
    renderTab();

    const uploadBtn = await screen.findByTestId('eet-cert-upload-btn');
    expect(uploadBtn).toBeDisabled();

    const file = new File(['p12-bytes'], 'store.p12', { type: 'application/x-pkcs12' });
    fireEvent.change(screen.getByTestId('eet-cert-file-input'), { target: { files: [file] } });
    fireEvent.change(screen.getByTestId('eet-cert-password-input'), { target: { value: 'secret123' } });
    fireEvent.change(screen.getByTestId('eet-cert-env-select'), { target: { value: 'production' } });

    expect(screen.getByTestId('eet-cert-choose-btn')).toHaveTextContent('store.p12');
    expect(uploadBtn).not.toBeDisabled();

    fireEvent.click(uploadBtn);

    await waitFor(() => expect(posApi.uploadEetCert).toHaveBeenCalledWith(file, 'secret123', 'production'));
    expect(await screen.findByTestId('eet-cert-upload-result')).toHaveTextContent(/úspěšně nahrán/i);
    expect(screen.getByTestId('eet-cert-password-input')).toHaveValue('');
    expect(uploadBtn).toBeDisabled();
    await waitFor(() => expect(posApi.fetchSystemDiagnostics.mock.calls.length).toBeGreaterThanOrEqual(2));
  });

  it('shows the backend error message when upload fails', async () => {
    posApi.uploadEetCert.mockResolvedValue({ status: 'ERROR', message: 'Wrong password' });
    renderTab();

    const file = new File(['bad'], 'store.p12', { type: 'application/x-pkcs12' });
    fireEvent.change(await screen.findByTestId('eet-cert-file-input'), { target: { files: [file] } });
    fireEvent.change(screen.getByTestId('eet-cert-password-input'), { target: { value: 'wrong' } });
    fireEvent.click(screen.getByTestId('eet-cert-upload-btn'));

    expect(await screen.findByTestId('eet-cert-upload-result')).toHaveTextContent('Wrong password');
    expect(screen.getByTestId('eet-cert-password-input')).toHaveValue('wrong');
  });

  it('has all upload translation keys in cs, vi, and en', () => {
    for (const lang of ['cs', 'vi', 'en']) {
      for (const key of ['choose', 'env', 'env_playground', 'env_production', 'btn', 'running', 'success', 'error']) {
        expect(translations[lang].settings[`tech_eet_upload_${key}`], `${lang}.${key}`).toBeTruthy();
      }
    }
  });
});

describe('certRenewalWarningDays', () => {
  const status = (r, extra = {}) => ({ eet_enabled: true, renewal: r, ...extra });

  it('warns only for a failing renewal under 14 days', () => {
    expect(certRenewalWarningDays(status(renewal({ state: 'error', days_left: 9 })))).toBe(9);
    expect(certRenewalWarningDays(status(renewal({ state: 'error', days_left: 0 })))).toBe(0);
    expect(certRenewalWarningDays(status(renewal({ state: 'error', days_left: 14 })))).toBeNull();
    expect(certRenewalWarningDays(status(renewal({ state: 'error', days_left: -1 })))).toBeNull();
    expect(certRenewalWarningDays(status(renewal({ state: 'due', days_left: 5 })))).toBeNull();
    expect(certRenewalWarningDays(status(renewal({ state: 'pending', days_left: 5 })))).toBeNull();
  });

  it('is quiet when EET is off or the status has no renewal block', () => {
    expect(certRenewalWarningDays(status(renewal({ state: 'error', days_left: 3 }), { eet_enabled: false }))).toBeNull();
    expect(certRenewalWarningDays({ eet_enabled: true })).toBeNull();
    expect(certRenewalWarningDays(null)).toBeNull();
  });
});

describe('EetCertBanner', () => {
  const renderBanner = (days) => render(<LanguageProvider><EetCertBanner daysLeft={days} /></LanguageProvider>);

  it('renders nothing without a warning', () => {
    const { container } = renderBanner(null);
    expect(container).toBeEmptyDOMElement();
  });

  it('is an alert that names the days left', () => {
    renderBanner(6);
    expect(screen.getByRole('alert').textContent).toContain('6');
  });

  it('has a text in every language and the renewal keys', () => {
    for (const lang of ['cs', 'vi', 'en']) {
      expect(translations[lang].nav.eet_cert_renew_failing).toContain('{days}');
      for (const key of ['title', 'not_applicable', 'auto', 'state_ok', 'state_due', 'state_due_off', 'state_pending', 'state_error',
        'state_expired', 'state_no_certificate', 'last_ok', 'last_try', 'error', 'btn', 'running', 'done', 'waiting']) {
        expect(translations[lang].settings[`tech_eet_renew_${key}`], `${lang}.${key}`).toBeTruthy();
      }
    }
  });
});

describe('useOfflineSync cert warning', () => {
  it('exposes the days left from the polled status, and clears them when EET is off', async () => {
    posApi.fetchEetStatus.mockResolvedValue({
      eet_enabled: true, pending_offline_sales: 0, rejected_sales: 0,
      renewal: renewal({ state: 'error', days_left: 4 })
    });
    const { result } = renderHook(() => useOfflineSync());
    await waitFor(() => expect(result.current.certWarningDays).toBe(4));
    posApi.fetchEetStatus.mockResolvedValue({ eet_enabled: false });
    await result.current.checkPendingOfflineSales();
    await waitFor(() => expect(result.current.certWarningDays).toBeNull());
  });
});
