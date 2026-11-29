import { describe, it, expect } from 'vitest';
import { normalizeSale } from '../api/posApi';

// EET audit C1: older builds stored a made-up FIK on sales EET never confirmed
describe('normalizeSale FIK', () => {
  it('drops the FIK of a sale EET has not confirmed', () => {
    for (const eet_status of ['OFFLINE_PENDING', 'ERROR']) {
      const sale = normalizeSale({ id: 's', eet_status, fik: 'fake-ff', pok: 'fake-ff', fik_code: 'fake-ff', bkp: 'B' });
      expect([sale.fik, sale.pok, sale.fikCode, sale.fik_code]).toEqual([null, null, null, null]);
      expect(sale.bkp_code).toBe('B');
    }
    expect(normalizeSale({ id: 's', eetStatus: 'OFFLINE_PENDING', fikCode: 'fake' }).fikCode).toBeNull();
  });

  it('keeps the FIK of a confirmed sale', () => {
    const sale = normalizeSale({ id: 's', eet_status: 'EVD_OK', fik: 'real' });
    expect(sale.fik).toBe('real');
    expect(sale.fik_code).toBe('real');
  });
});
