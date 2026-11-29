import type {
  CommodityBaseline,
  HealthResponse,
  Seller,
} from './types';

async function jsonFetch<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const txt = await res.text();
    throw new Error(txt || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  health: () => jsonFetch<HealthResponse>('/api/health'),
  commodities: () => jsonFetch<CommodityBaseline[]>('/api/commodities'),
  sellers: (filterBy?: string) =>
    jsonFetch<Seller[]>(filterBy ? `/api/sellers?filter_by=${encodeURIComponent(filterBy)}` : '/api/sellers'),
  createSeller: (payload: Record<string, unknown>) =>
    jsonFetch<Seller>('/api/sellers', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  sendTelegramMessage: (
    sellerId: number,
    payload: {
      message: string;
      entry_type?: string;
      vendor_name?: string;
      rail_reference?: string;
      qr_code?: string;
      simulated_receipt_seed?: string;
    },
  ) =>
    jsonFetch<{ outcome: { bot_reply: string; verification_status: string; summary: string }; seller: Seller }>(
      `/api/sellers/${sellerId}/telegram-message`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    ),
  uploadReceipt: (sellerId: number, file: File, caption: string, vendorName?: string) => {
    const form = new FormData();
    form.append('file', file);
    form.append('caption', caption);
    if (vendorName) form.append('vendor_name', vendorName);
    return jsonFetch<{ outcome: { bot_reply: string; verification_status: string; summary: string }; seller: Seller }>(
      `/api/sellers/${sellerId}/upload-receipt`,
      { method: 'POST', body: form },
    );
  },
  reviewLog: (logId: number, decision: 'APPROVED' | 'REJECTED' | 'REQUEST_PROOF') =>
    jsonFetch<{ decision: string; seller: Seller }>(`/api/logs/${logId}/review`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision }),
    }),
  approveUpgrade: (sellerId: number) =>
    jsonFetch<{ oem_ref: string; outcome: { bot_reply: string }; seller: Seller }>(
      `/api/sellers/${sellerId}/approve-upgrade`,
      { method: 'POST' },
    ),
};
