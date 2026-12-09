import { useState, useEffect, useCallback } from 'react';
import {
  fetchEetStatus,
  processEetQueue,
  createSaleBackend,
  fetchSalesHistoryBackend
} from '../api/posApi';

// Days left on the EET certificate when it is close to expiry (under 14 days) and renewal keeps failing, else null.
export function certRenewalWarningDays(eetStatus) {
  const renewal = eetStatus?.renewal;
  if (!eetStatus?.eet_enabled || renewal?.state !== 'error') return null;
  const days = renewal.days_left;
  return typeof days === 'number' && days >= 0 && days < 14 ? days : null;
}

export function useOfflineSync({ salesHistory = [], setSalesHistory } = {}) {
  const [pendingSyncCount, setPendingSyncCount] = useState(0);
  const [deadlineLevel, setDeadlineLevel] = useState('ok');
  const [rejectedCount, setRejectedCount] = useState(0);
  const [certWarningDays, setCertWarningDays] = useState(null);
  const [showSyncModal, setShowSyncModal] = useState(false);
  const [isSyncingQueue, setIsSyncingQueue] = useState(false);
  const [snoozedUntil, setSnoozedUntil] = useState(0);
  const [syncNotification, setSyncNotification] = useState(null);

  const checkPendingOfflineSales = useCallback(async () => {
    try {
      const eetStatus = await fetchEetStatus();
      if (eetStatus && eetStatus.eet_enabled && typeof eetStatus.pending_offline_sales === 'number') {
        const count = eetStatus.pending_offline_sales;
        setPendingSyncCount(count);
        setDeadlineLevel(count > 0 ? (eetStatus.deadline_level || 'ok') : 'ok');
        setRejectedCount(eetStatus.rejected_sales || 0);
        setCertWarningDays(certRenewalWarningDays(eetStatus));

        if (count > 0) {
          const now = Date.now();
          if (now >= snoozedUntil) {
            setShowSyncModal(true);
          }
        } else {
          setShowSyncModal(false);
        }
      } else {
        setPendingSyncCount(0);
        setDeadlineLevel('ok');
        setRejectedCount(0);
        setCertWarningDays(null);
        setShowSyncModal(false);
      }
    } catch (err) {
      console.warn('EET status check error:', err);
    }
  }, [snoozedUntil]);

  useEffect(() => {
    checkPendingOfflineSales();

    const handleOnline = () => {
      checkPendingOfflineSales();
    };

    window.addEventListener('online', handleOnline);
    const interval = setInterval(() => {
      checkPendingOfflineSales();
    }, 30000);

    return () => {
      window.removeEventListener('online', handleOnline);
      clearInterval(interval);
    };
  }, [checkPendingOfflineSales]);

  const handleSnoozeSync = useCallback(() => {
    setSnoozedUntil(Date.now() + 5 * 60 * 1000);
    setShowSyncModal(false);
  }, []);

  const handleSyncQueueNow = useCallback(async () => {
    setShowSyncModal(false);
    setIsSyncingQueue(true);
    setSnoozedUntil(Date.now() + 5 * 60 * 1000);

    try {
      const res = await processEetQueue();
      let processed = res?.processed_count || 0;

      const offlineLocalSales = salesHistory.filter(s => s.eet_status === 'OFFLINE_PENDING' || s.is_sent_to_eet === false);
      for (const localSale of offlineLocalSales) {
        const backendRes = await createSaleBackend(localSale);
        if (backendRes && (backendRes.status === 'SUCCESS' || backendRes.status === 'ALREADY_EXISTS')) {
          processed += 1;
        }
      }

      if (res?.status === 'EET_DISABLED') {
        setSyncNotification({
          type: 'info',
          message: 'EET evidování je v nastavení vypnuto.'
        });
      } else if (res?.status === 'BUSY' && processed === 0) {
        setSyncNotification({
          type: 'info',
          message: 'Odesílání na EET již probíhá. Zkuste to prosím za chvíli.'
        });
      } else if (processed > 0) {
        setSyncNotification({
          type: 'success',
          message: `✅ Úspěšně odesláno ${processed} neodeslaných účtenek na EET (Finanční správa ČR).`
        });
      } else if (offlineLocalSales.length > 0 || (res?.processed_count === 0 && res?.status === 'SUCCESS')) {
        setSyncNotification({
          type: 'error',
          message: '⚠️ Nepodařilo se odeslat neodeslané účtenky na EET (server je nedostupný nebo vypršel časový limit).'
        });
      } else {
        setSyncNotification({
          type: 'success',
          message: 'Všechny tržby jsou již řádně evidovány na EET.'
        });
      }

      if (setSalesHistory) {
        const updatedHistory = await fetchSalesHistoryBackend({ limit: 50 });
        if (Array.isArray(updatedHistory) && updatedHistory.length > 0) {
          setSalesHistory(prev => {
            const updatedMap = new Map(updatedHistory.map(s => [s.id, s]));
            return prev.map(s => updatedMap.get(s.id) || s);
          });
        }
      }
    } catch (err) {
      setSyncNotification({
        type: 'error',
        message: `Chyba při komunikaci s EET serverem: ${err.message}`
      });
    } finally {
      setIsSyncingQueue(false);
      const eetStatus = await fetchEetStatus();
      if (eetStatus && typeof eetStatus.pending_offline_sales === 'number') {
        setPendingSyncCount(eetStatus.pending_offline_sales);
        setDeadlineLevel(eetStatus.pending_offline_sales > 0 ? (eetStatus.deadline_level || 'ok') : 'ok');
        setRejectedCount(eetStatus.rejected_sales || 0);
      }
    }
  }, [salesHistory, setSalesHistory]);

  return {
    pendingSyncCount,
    deadlineLevel,
    rejectedCount,
    certWarningDays,
    setPendingSyncCount,
    showSyncModal,
    setShowSyncModal,
    isSyncingQueue,
    syncNotification,
    setSyncNotification,
    handleSnoozeSync,
    handleSyncQueueNow,
    checkPendingOfflineSales
  };
}
