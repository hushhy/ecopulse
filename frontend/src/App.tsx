import { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import { AnalyticsView } from './components/AnalyticsView';
import { NewSellerModal } from './components/NewSellerModal';
import { UnderwritingView } from './components/UnderwritingView';
import type { CommodityBaseline, HealthResponse, Seller } from './types';

export default function App() {
  const [tab, setTab] = useState<'sellers' | 'analytics'>('sellers');
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sellers, setSellers] = useState<Seller[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [commodities, setCommodities] = useState<CommodityBaseline[]>([]);
  const [showNewModal, setShowNewModal] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [h, sList, comm] = await Promise.all([api.health(), api.sellers(), api.commodities()]);
      setHealth(h);
      setSellers(sList);
      setCommodities(comm);
      setSelectedId((prev) => (prev && sList.some((x) => x.id === prev) ? prev : sList[0]?.id ?? null));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to connect to API');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  // Quiet 5-second background sync for live Telegram messages (pauses when tab is hidden)
  useEffect(() => {
    const timer = window.setInterval(async () => {
      if (document.hidden) return;
      try {
        const sList = await api.sellers();
        setSellers(sList);
        setSelectedId((prev) => (prev && sList.some((x) => x.id === prev) ? prev : sList[0]?.id ?? null));
      } catch {
        // Silent background retry on next tick
      }
    }, 5000);
    return () => window.clearInterval(timer);
  }, []);

  const upsertSeller = (updated: Seller) => {
    setSellers((prev) => {
      const exists = prev.some((s) => s.id === updated.id);
      return exists ? prev.map((s) => (s.id === updated.id ? updated : s)) : [updated, ...prev];
    });
    setSelectedId(updated.id);
  };

  const selectedSeller = sellers.find((s) => s.id === selectedId) ?? sellers[0] ?? null;
  const appName = health?.app_name || 'EcoPulse';

  return (
    <div className="min-h-screen flex flex-col bg-[#F7F7F5]">
      <header className="sticky top-0 z-30 border-b border-zinc-200/70 bg-white/95 backdrop-blur-md">
        <div className="mx-auto max-w-[1280px] px-4 sm:px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3 select-none">
            <img
              src="/ecopulse_logo.png"
              alt={appName}
              className="h-9 w-9 rounded-xl object-cover ring-1 ring-black/10 shadow-xs shrink-0"
            />
            <span className="text-[17px] font-semibold tracking-[-0.02em] text-zinc-950 leading-none">
              {appName}
            </span>
          </div>

          <nav className="inline-flex items-center rounded-xl border border-zinc-200/80 bg-zinc-50 p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => setTab('sellers')}
              className={`rounded-lg px-3.5 py-1.5 transition-colors ${
                tab === 'sellers'
                  ? 'bg-white text-zinc-900 shadow-xs border border-zinc-200/70'
                  : 'text-zinc-500 hover:text-zinc-900'
              }`}
            >
              Sellers
            </button>
            <button
              type="button"
              onClick={() => setTab('analytics')}
              className={`rounded-lg px-3.5 py-1.5 transition-colors ${
                tab === 'analytics'
                  ? 'bg-white text-zinc-900 shadow-xs border border-zinc-200/70'
                  : 'text-zinc-500 hover:text-zinc-900'
              }`}
            >
              Analytics
            </button>
          </nav>
        </div>
      </header>

      {error && (
        <div className="mx-auto max-w-[1280px] w-full px-6 pt-4">
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">{error}</div>
        </div>
      )}

      {loading ? (
        <div className="flex-1 flex items-center justify-center text-sm text-zinc-500">Loading cases…</div>
      ) : tab === 'analytics' ? (
        <AnalyticsView
          sellers={sellers}
          onInspectSeller={(id) => {
            setSelectedId(id);
            setTab('sellers');
          }}
        />
      ) : (
        <UnderwritingView
          sellers={sellers}
          selectedSeller={selectedSeller}
          botUsername={health?.telegram_bot_username || 'rdm_ecopulse_bot'}
          botLiveConnected={Boolean(health?.telegram_live_connected)}
          onSelectSeller={setSelectedId}
          onOpenNewSeller={() => setShowNewModal(true)}
          onSendTelegram={async (sellerId, payload) => {
            const res = await api.sendTelegramMessage(sellerId, payload);
            upsertSeller(res.seller);
            return res.outcome;
          }}
          onUploadReceipt={async (sellerId, file, caption, vendorName) => {
            const res = await api.uploadReceipt(sellerId, file, caption, vendorName);
            upsertSeller(res.seller);
            return res.outcome;
          }}
          onReviewLog={async (logId, decision) => {
            const res = await api.reviewLog(logId, decision);
            upsertSeller(res.seller);
          }}
          onApproveUpgrade={async (sellerId) => {
            const res = await api.approveUpgrade(sellerId);
            upsertSeller(res.seller);
          }}
        />
      )}

      {showNewModal && (
        <NewSellerModal
          commodities={commodities}
          onClose={() => setShowNewModal(false)}
          onCreate={async (payload) => {
            const created = await api.createSeller(payload);
            upsertSeller(created);
          }}
        />
      )}
    </div>
  );
}
