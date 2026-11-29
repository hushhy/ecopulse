import React, { useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ExternalLink,
  FileUp,
  FlaskConical,
  Plus,
  Send,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import type { ProofLog, ScoreExplanation, Seller } from '../types';

interface Props {
  sellers: Seller[];
  selectedSeller: Seller | null;
  botUsername: string;
  botLiveConnected: boolean;
  onSelectSeller: (id: number) => void;
  onOpenNewSeller: () => void;
  onSendTelegram: (
    sellerId: number,
    payload: {
      message: string;
      entry_type?: string;
      vendor_name?: string;
      rail_reference?: string;
      qr_code?: string;
      simulated_receipt_seed?: string;
    },
  ) => Promise<{ bot_reply: string; verification_status: string; summary: string }>;
  onUploadReceipt: (
    sellerId: number,
    file: File,
    caption: string,
    vendorName?: string,
  ) => Promise<{ bot_reply: string; verification_status: string; summary: string }>;
  onReviewLog: (logId: number, decision: 'APPROVED' | 'REJECTED' | 'REQUEST_PROOF') => Promise<void>;
  onApproveUpgrade: (sellerId: number) => Promise<void>;
}

const LAYER_LABELS: Record<string, string> = {
  L1_DIGITAL_RAIL: 'Payment Proof',
  L2_TWO_SIDED_QR: 'Partner Confirm',
  L3_RECEIPT_HASH: 'Receipt Check',
  L4_FAO_MASS_BALANCE: 'Daily Check',
  SELF_CLAIM: 'Self-Report',
};

const PlainExplanation: React.FC<{ explanation: ScoreExplanation }> = ({ explanation }) => (
  <div className="space-y-3.5 text-sm">
    <p className="text-[15px] font-medium text-zinc-900">{explanation.headline}</p>
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
      {explanation.positives.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wide text-emerald-700">
            What’s helping
          </div>
          <ul className="space-y-2 text-zinc-700">
            {explanation.positives.map((p, i) => (
              <li key={i} className="flex items-start gap-2.5 leading-relaxed">
                <span className="mt-2 h-1.5 w-1.5 rounded-full bg-emerald-500 shrink-0" />
                <span>{p}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {explanation.watchouts.length > 0 && (
        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wide text-amber-700">
            What to watch
          </div>
          <ul className="space-y-2 text-zinc-700">
            {explanation.watchouts.map((w, i) => (
              <li key={i} className="flex items-start gap-2.5 leading-relaxed">
                <span className="mt-2 h-1.5 w-1.5 rounded-full bg-amber-500 shrink-0" />
                <span>{w}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  </div>
);

export const UnderwritingView: React.FC<Props> = ({
  sellers,
  selectedSeller,
  botUsername,
  botLiveConnected,
  onSelectSeller,
  onOpenNewSeller,
  onSendTelegram,
  onUploadReceipt,
  onReviewLog,
  onApproveUpgrade,
}) => {
  const [filter, setFilter] = useState<'all' | 'flagged' | 'funded'>('all');
  const [chatText, setChatText] = useState('');
  const [lastBotReply, setLastBotReply] = useState<{ text: string; status: string } | null>(null);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [receiptClickCount, setReceiptClickCount] = useState(0);

  const [openPanel, setOpenPanel] = useState<'none' | 'readiness' | 'waste' | 'upgrade' | 'rate'>('none');
  const [openTestMenu, setOpenTestMenu] = useState(false);
  const [prevSellerId, setPrevSellerId] = useState<number | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  if (selectedSeller && prevSellerId !== selectedSeller.id) {
    setPrevSellerId(selectedSeller.id);
    setLastBotReply(null);
    setOpenPanel('none');
    setOpenTestMenu(false);
  }

  const togglePanel = (target: 'readiness' | 'waste' | 'upgrade' | 'rate') => {
    setOpenPanel((cur) => (cur === target ? 'none' : target));
  };

  const filteredSellers = sellers.filter((s) => {
    if (filter === 'flagged') return s.flagged_count > 0;
    if (filter === 'funded') return s.upgrade_status === 'DISBURSED_OEM';
    return true;
  });

  const runSim = async (
    label: string,
    payload: {
      message: string;
      entry_type?: string;
      vendor_name?: string;
      rail_reference?: string;
      qr_code?: string;
      simulated_receipt_seed?: string;
    },
  ) => {
    if (!selectedSeller) return;
    setOpenTestMenu(false);
    setBusyAction(label);
    try {
      const outcome = await onSendTelegram(selectedSeller.id, payload);
      setLastBotReply({ text: outcome.bot_reply, status: outcome.verification_status });
    } finally {
      setBusyAction(null);
    }
  };

  const handleChatSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!chatText.trim() || !selectedSeller) return;
    const msg = chatText.trim();
    setChatText('');
    await runSim('chat', { message: msg });
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedSeller) return;
    setBusyAction('upload');
    try {
      const outcome = await onUploadReceipt(
        selectedSeller.id,
        file,
        `Uploaded receipt photo: ${file.name}`,
        'ColdHubs Solar Storage',
      );
      setLastBotReply({ text: outcome.bot_reply, status: outcome.verification_status });
    } finally {
      setBusyAction(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const randomCode = () => String(Math.floor(100000 + Math.random() * 899999));

  const renderStatusDot = (s: Seller) => {
    if (s.flagged_count > 0) return <span className="h-2.5 w-2.5 rounded-full bg-rose-500 shrink-0" />;
    if (s.upgrade_status === 'DISBURSED_OEM') return <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 shrink-0" />;
    return <span className="h-2.5 w-2.5 rounded-full bg-amber-400 shrink-0" />;
  };

  const renderLogStatus = (log: ProofLog) => {
    if (log.officer_override === 'APPROVED') {
      return (
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700">
          <CheckCircle2 className="h-4 w-4" /> Approved
        </span>
      );
    }
    if (log.officer_override === 'REJECTED') {
      return (
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-500">
          <XCircle className="h-4 w-4" /> Rejected
        </span>
      );
    }
    if (log.verification_status === 'AUTO_VERIFIED') {
      return (
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-700">
          <ShieldCheck className="h-4 w-4" /> Verified
        </span>
      );
    }
    if (log.verification_status === 'SELF_CLAIM_BLOCKED') {
      return (
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-rose-600">
          <ShieldAlert className="h-4 w-4" /> Blocked
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-amber-700">
        <AlertTriangle className="h-4 w-4" /> Needs Review
      </span>
    );
  };

  return (
    <div className="mx-auto max-w-[1280px] px-4 sm:px-6 py-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* LEFT COLUMN: Clean Seller List */}
        <aside className="lg:col-span-3 rounded-2xl border border-zinc-200/80 bg-white overflow-hidden">
          <div className="flex items-center justify-between px-4 py-4 border-b border-zinc-100">
            <h2 className="text-[15px] font-semibold text-zinc-900">Sellers</h2>
            <button
              onClick={onOpenNewSeller}
              className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-zinc-800 transition-colors"
            >
              <Plus className="h-3.5 w-3.5" /> Add
            </button>
          </div>

          <div className="flex gap-1 px-3 py-2.5 border-b border-zinc-100 bg-zinc-50/50">
            {(
              [
                ['all', 'All'],
                ['flagged', 'Flagged'],
                ['funded', 'Funded'],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                onClick={() => setFilter(k)}
                className={`flex-1 rounded-md py-1.5 text-xs font-medium transition-colors ${
                  filter === k
                    ? 'bg-white text-zinc-900 shadow-xs border border-zinc-200/80'
                    : 'text-zinc-500 hover:text-zinc-800'
                }`}
              >
                {lbl}
              </button>
            ))}
          </div>

          <div className="divide-y divide-zinc-100 max-h-[calc(100vh-220px)] overflow-y-auto">
            {filteredSellers.map((s) => {
              const active = selectedSeller?.id === s.id;
              return (
                <button
                  key={s.id}
                  onClick={() => onSelectSeller(s.id)}
                  className={`w-full text-left px-4 py-3.5 transition-colors ${
                    active ? 'bg-zinc-50 border-l-2 border-l-emerald-600' : 'hover:bg-zinc-50/60'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5 min-w-0">
                      {renderStatusDot(s)}
                      <span className="text-[15px] font-medium text-zinc-900 truncate">{s.name}</span>
                    </div>
                    <span className="font-mono text-[13px] font-semibold text-zinc-700 tabular-nums shrink-0">
                      {s.live_apr_pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="mt-1 pl-5 text-[13px] text-zinc-500 truncate">
                    {s.country_name} · {s.option_a_diagnosis.trade_label}
                  </div>
                </button>
              );
            })}
          </div>
        </aside>

        {/* MAIN COLUMN: Spacious, Focused Case File */}
        {selectedSeller ? (
          <main className="lg:col-span-9 space-y-6">
            {/* 1. Primary Decision Card */}
            <div className="rounded-2xl border border-zinc-200/80 bg-white overflow-hidden">
              {/* Top Header */}
              <div className="flex flex-wrap items-center justify-between gap-4 px-6 py-5 border-b border-zinc-100">
                <h1 className="text-[22px] font-semibold tracking-tight text-zinc-900">{selectedSeller.name}</h1>

                {selectedSeller.upgrade_status === 'DISBURSED_OEM' ? (
                  <span className="inline-flex items-center gap-2 rounded-xl bg-emerald-50 border border-emerald-200 px-4 py-2 text-sm font-semibold text-emerald-800">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    Funded · {selectedSeller.upgrade_disbursed_ref}
                  </span>
                ) : (
                  <button
                    disabled={busyAction === 'approve_upgrade'}
                    onClick={async () => {
                      setBusyAction('approve_upgrade');
                      try {
                        await onApproveUpgrade(selectedSeller.id);
                      } finally {
                        setBusyAction(null);
                      }
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 transition-colors disabled:opacity-50"
                  >
                    {busyAction === 'approve_upgrade' ? 'Funding...' : 'Approve & Pay Supplier'}
                  </button>
                )}
              </div>

              {/* 4 Symmetrical Clickable KPI Cards */}
              <div className="grid grid-cols-2 md:grid-cols-4 divide-y md:divide-y-0 md:divide-x divide-zinc-100">
                <button
                  type="button"
                  onClick={() => togglePanel('rate')}
                  className={`px-6 py-5 text-left transition-colors ${
                    openPanel === 'rate' ? 'bg-zinc-50' : 'hover:bg-zinc-50/70'
                  }`}
                >
                  <div className="flex items-center justify-between text-[13px] text-zinc-500">
                    <span>Interest Rate</span>
                    <ChevronDown
                      className={`h-4 w-4 text-zinc-400 transition-transform ${
                        openPanel === 'rate' ? 'rotate-180' : ''
                      }`}
                    />
                  </div>
                  <div className="mt-2 text-[28px] leading-none font-semibold font-mono tabular-nums text-zinc-900">
                    {selectedSeller.live_apr_pct.toFixed(1)}%
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => togglePanel('readiness')}
                  className={`px-6 py-5 text-left transition-colors ${
                    openPanel === 'readiness' ? 'bg-zinc-50' : 'hover:bg-zinc-50/70'
                  }`}
                >
                  <div className="flex items-center justify-between text-[13px] text-zinc-500">
                    <span>Loan Readiness</span>
                    <ChevronDown
                      className={`h-4 w-4 text-zinc-400 transition-transform ${
                        openPanel === 'readiness' ? 'rotate-180' : ''
                      }`}
                    />
                  </div>
                  <div className="mt-2 text-[28px] leading-none font-semibold font-mono tabular-nums text-zinc-900">
                    {selectedSeller.ml.finance_qualification_pct.toFixed(0)}%
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => togglePanel('waste')}
                  className={`px-6 py-5 text-left transition-colors ${
                    openPanel === 'waste' ? 'bg-zinc-50' : 'hover:bg-zinc-50/70'
                  }`}
                >
                  <div className="flex items-center justify-between text-[13px] text-zinc-500">
                    <span>Waste-Saving Fit</span>
                    <ChevronDown
                      className={`h-4 w-4 text-zinc-400 transition-transform ${
                        openPanel === 'waste' ? 'rotate-180' : ''
                      }`}
                    />
                  </div>
                  <div className="mt-2 text-[28px] leading-none font-semibold font-mono tabular-nums text-emerald-700">
                    {selectedSeller.ml.sdg12_potential_pct.toFixed(0)}%
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => togglePanel('upgrade')}
                  className={`px-6 py-5 text-left transition-colors ${
                    openPanel === 'upgrade' ? 'bg-zinc-50' : 'hover:bg-zinc-50/70'
                  }`}
                >
                  <div className="flex items-center justify-between text-[13px] text-zinc-500">
                    <span>Recommended Upgrade</span>
                    <ChevronDown
                      className={`h-4 w-4 text-zinc-400 transition-transform ${
                        openPanel === 'upgrade' ? 'rotate-180' : ''
                      }`}
                    />
                  </div>
                  <div className="mt-2 text-[16px] font-semibold text-zinc-900 leading-snug">
                    {selectedSeller.option_a_diagnosis.recommended_asset}
                  </div>
                </button>
              </div>

              {/* Expanded Drawer Content */}
              {openPanel === 'readiness' && selectedSeller.ml.finance_explanation && (
                <div className="border-t border-zinc-100 px-6 py-5 bg-zinc-50/40 space-y-4">
                  <PlainExplanation explanation={selectedSeller.ml.finance_explanation} />
                  <div className="pt-3.5 border-t border-zinc-200/70 flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-600">
                    <span>
                      Base ML <strong className="font-mono text-zinc-900">{selectedSeller.ml.base_finance_ml_pct.toFixed(1)}%</strong>
                      {' · '}
                      Live activity{' '}
                      <strong
                        className={`font-mono ${
                          selectedSeller.ml.behavioral_finance_delta > 0
                            ? 'text-emerald-700'
                            : selectedSeller.ml.behavioral_finance_delta < 0
                              ? 'text-rose-600'
                              : 'text-zinc-700'
                        }`}
                      >
                        {selectedSeller.ml.behavioral_finance_delta >= 0 ? '+' : ''}
                        {selectedSeller.ml.behavioral_finance_delta.toFixed(1)}%
                      </strong>
                    </span>
                    <span className="text-zinc-500">
                      +0.3% per daily log · +0.8% per verified proof (max +6.0%) · -4.0% per flag
                    </span>
                  </div>
                </div>
              )}

              {openPanel === 'waste' && selectedSeller.ml.sdg12_explanation && (
                <div className="border-t border-zinc-100 px-6 py-5 bg-zinc-50/40 space-y-4">
                  <PlainExplanation explanation={selectedSeller.ml.sdg12_explanation} />
                  <div className="pt-3.5 border-t border-zinc-200/70 flex flex-wrap items-center justify-between gap-2 text-xs text-zinc-600">
                    <span>
                      Base Percentile <strong className="font-mono text-zinc-900">{selectedSeller.ml.base_sdg12_ml_pct.toFixed(1)}%</strong>
                      {' · '}
                      Live activity{' '}
                      <strong
                        className={`font-mono ${
                          selectedSeller.ml.behavioral_sdg12_delta > 0
                            ? 'text-emerald-700'
                            : selectedSeller.ml.behavioral_sdg12_delta < 0
                              ? 'text-rose-600'
                              : 'text-zinc-700'
                        }`}
                      >
                        {selectedSeller.ml.behavioral_sdg12_delta >= 0 ? '+' : ''}
                        {selectedSeller.ml.behavioral_sdg12_delta.toFixed(1)}%
                      </strong>
                    </span>
                    <span className="text-zinc-500">
                      +1.5% per verified proof (max +8.0%) · -3.5% per flag
                    </span>
                  </div>
                </div>
              )}

              {openPanel === 'upgrade' && (
                <div className="border-t border-zinc-100 px-6 py-5 bg-zinc-50/40 space-y-4 text-sm">
                  <div className="grid grid-cols-3 gap-4">
                    <div>
                      <div className="text-[13px] text-zinc-500">Equipment Cost</div>
                      <div className="mt-1 font-mono text-base font-semibold text-zinc-900 tabular-nums">
                        ${Math.round(selectedSeller.option_a_diagnosis.upgrade_cost_usd)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[13px] text-zinc-500">Monthly Payment</div>
                      <div className="mt-1 font-mono text-base font-semibold text-zinc-900 tabular-nums">
                        ${Math.round(selectedSeller.option_a_diagnosis.monthly_installment_usd)}/mo
                      </div>
                    </div>
                    <div>
                      <div className="text-[13px] text-zinc-500">Repayment Length</div>
                      <div className="mt-1 font-mono text-base font-semibold text-zinc-900 tabular-nums">
                        {selectedSeller.option_a_diagnosis.term_months} months
                      </div>
                    </div>
                  </div>
                  <div className="grid grid-cols-3 gap-4 pt-4 border-t border-zinc-200/60">
                    <div>
                      <div className="text-[13px] text-zinc-500">Est. Monthly Savings</div>
                      <div className="mt-1 font-mono text-base font-semibold text-emerald-700 tabular-nums">
                        ${Math.round(selectedSeller.option_a_diagnosis.projected_monthly_savings_usd)}/mo
                      </div>
                    </div>
                    <div>
                      <div className="text-[13px] text-zinc-500">Est. Waste Saved / Yr</div>
                      <div className="mt-1 font-mono text-base font-semibold text-zinc-900 tabular-nums">
                        {Math.round(selectedSeller.option_a_diagnosis.annual_kg_waste_avoided)} kg
                      </div>
                    </div>
                    <div>
                      <div className="text-[13px] text-zinc-500">Est. CO₂e Saved / Yr</div>
                      <div className="mt-1 font-mono text-base font-semibold text-zinc-900 tabular-nums">
                        {(selectedSeller.option_a_diagnosis.annual_co2e_kg_avoided / 1000).toFixed(1)} t
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {openPanel === 'rate' && (
                <div className="border-t border-zinc-100 px-6 py-5 bg-zinc-50/40 space-y-4 text-sm">
                  <div className="grid grid-cols-3 gap-4">
                    <div>
                      <div className="text-[13px] text-zinc-500">Standard Rate</div>
                      <div className="mt-1 font-mono text-base font-semibold text-zinc-700 tabular-nums">
                        {selectedSeller.base_apr_pct.toFixed(1)}%
                      </div>
                    </div>
                    <div>
                      <div className="text-[13px] text-zinc-500">Verified Discount</div>
                      <div className="mt-1 font-mono text-base font-semibold text-emerald-700 tabular-nums">
                        -{selectedSeller.verified_discount_pct.toFixed(1)}%
                      </div>
                    </div>
                    <div>
                      <div className="text-[13px] text-zinc-500">Final Interest Rate</div>
                      <div className="mt-1 font-mono text-base font-semibold text-zinc-900 tabular-nums">
                        {selectedSeller.live_apr_pct.toFixed(1)}%
                      </div>
                    </div>
                  </div>
                  <div className="pt-3.5 border-t border-zinc-200/70 text-xs text-zinc-500">
                    Verified cuts (max -7.5%, floor 12.0%): Receipt -1.5% · Payment or QR -2.0% · Supplier Payout -3.5% · Daily log 0%
                  </div>
                </div>
              )}
            </div>

            {/* 2. Verified Activity & Telegram Proof Bar */}
            <div className="rounded-2xl border border-zinc-200/80 bg-white overflow-visible">
              <div className="flex flex-wrap items-center justify-between gap-2 px-6 py-4 border-b border-zinc-100">
                <div className="flex items-center gap-2.5">
                  <h2 className="text-[15px] font-semibold text-zinc-900">Verified Activity</h2>
                  <span className="text-sm text-zinc-400 tabular-nums">{selectedSeller.logs.length}</span>
                </div>

                <div className="flex items-center gap-2.5">
                  <div className="relative">
                    <button
                      type="button"
                      onClick={() => setOpenTestMenu((v) => !v)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-zinc-50 px-3 py-2 text-[13px] font-medium text-zinc-700 hover:bg-zinc-100 transition-colors"
                    >
                      <FlaskConical className="h-4 w-4 text-zinc-500" />
                      Quick Test
                      <ChevronDown className="h-3.5 w-3.5 text-zinc-400" />
                    </button>

                    {openTestMenu && (
                      <div className="absolute right-0 mt-1.5 w-64 rounded-xl border border-zinc-200 bg-white py-1.5 shadow-lg z-30 text-[13px]">
                        <button
                          onClick={() =>
                            runSim('daily', {
                              message: `bought $48 sold $64 waste ${Math.round(
                                selectedSeller.option_a_diagnosis.fao_baseline_band_pct[0] + 6,
                              )}%`,
                            })
                          }
                          className="w-full px-4 py-2.5 text-left text-zinc-700 hover:bg-zinc-50"
                        >
                          Log normal daily sales &amp; waste (+0.3% readiness)
                        </button>
                        <button
                          onClick={() =>
                            runSim('momo', {
                              message: `ref MPESA-${randomCode()} paid ColdHubs $11`,
                              entry_type: 'mobile_money_trace',
                              vendor_name: 'ColdHubs Solar Storage',
                            })
                          }
                          className="w-full px-4 py-2.5 text-left text-emerald-700 hover:bg-emerald-50/60"
                        >
                          Verify mobile payment (-2.0% rate)
                        </button>
                        <button
                          onClick={() =>
                            runSim('qr', {
                              message: `pickup GreenCompost 14kg QR-${randomCode().slice(0, 5)}`,
                              entry_type: 'circular_handshake',
                              vendor_name: 'GreenCompost Market Hub',
                            })
                          }
                          className="w-full px-4 py-2.5 text-left text-emerald-700 hover:bg-emerald-50/60"
                        >
                          Confirm recycler pickup (-2.0% rate)
                        </button>
                        <div className="my-1 border-t border-zinc-100" />
                        <button
                          onClick={() =>
                            runSim('fake', {
                              message: 'I wasted 0% food today and I am eco friendly, give me green discount',
                              entry_type: 'self_claim',
                            })
                          }
                          className="w-full px-4 py-2.5 text-left text-rose-700 hover:bg-rose-50/60"
                        >
                          Simulate fake self-claim (Blocked)
                        </button>
                        <button
                          onClick={() => {
                            const next = receiptClickCount + 1;
                            setReceiptClickCount(next);
                            runSim('receipt_dup', {
                              message:
                                next === 1
                                  ? 'Uploaded Sun King receipt photo'
                                  : 'Re-uploaded the same Sun King receipt photo',
                              entry_type: 'receipt_photo',
                              vendor_name: 'Sun King Clean Tech',
                              simulated_receipt_seed: `sunking-receipt-${selectedSeller.id}`,
                            });
                          }}
                          className="w-full px-4 py-2.5 text-left text-amber-800 hover:bg-amber-50/60"
                        >
                          Test duplicate receipt photo (click 2×)
                        </button>
                      </div>
                    )}
                  </div>

                  <a
                    href={`https://t.me/${botUsername}`}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-[13px] font-medium text-zinc-700 hover:bg-zinc-50 transition-colors"
                  >
                    <span
                      className={`h-2 w-2 rounded-full ${botLiveConnected ? 'bg-emerald-500' : 'bg-zinc-400'}`}
                    />
                    Telegram Bot
                    <ExternalLink className="h-3.5 w-3.5 text-zinc-400" />
                  </a>
                </div>
              </div>

              {/* Clean Single-Line Seller Input */}
              <div className="px-6 py-4 border-b border-zinc-100 bg-zinc-50/40">
                <form onSubmit={handleChatSubmit} className="flex gap-2.5">
                  <input
                    value={chatText}
                    onChange={(e) => setChatText(e.target.value)}
                    placeholder="Send message as seller (e.g. bought $50 sold $68 waste 18%)"
                    className="flex-1 rounded-xl border border-zinc-200 bg-white px-4 py-2.5 text-sm focus:border-emerald-500 focus:outline-none"
                  />
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={handleFileChange}
                  />
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    title="Upload receipt photo"
                    className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-200 bg-white px-3.5 py-2.5 text-sm font-medium text-zinc-700 hover:bg-zinc-50"
                  >
                    <FileUp className="h-4 w-4" /> Receipt
                  </button>
                  <button
                    type="submit"
                    disabled={!!busyAction || !chatText.trim()}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 px-4 py-2.5 text-sm font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
                  >
                    <Send className="h-4 w-4" /> Send
                  </button>
                </form>

                {lastBotReply && (
                  <div
                    className={`mt-3 rounded-xl border px-4 py-3 text-sm whitespace-pre-line leading-relaxed ${
                      lastBotReply.status === 'AUTO_VERIFIED'
                        ? 'border-emerald-200 bg-emerald-50/70 text-emerald-950'
                        : 'border-rose-200 bg-rose-50/70 text-rose-950'
                    }`}
                  >
                    {lastBotReply.text}
                  </div>
                )}
              </div>

              {/* Clean Activity Feed */}
              <div className="divide-y divide-zinc-100">
                {selectedSeller.logs.map((log) => {
                  const needsReview =
                    (log.verification_status === 'FLAGGED_ANOMALY' ||
                      log.verification_status === 'SELF_CLAIM_BLOCKED') &&
                    !log.officer_override;
                  const isVerifiedProof =
                    (log.verification_status === 'AUTO_VERIFIED' || log.officer_override === 'APPROVED') &&
                    log.officer_override !== 'REJECTED' &&
                    log.apr_discount_delta > 0;
                  const isConsistentDaily = log.reason_code === 'CONSISTENT_DAILY_LEDGER';

                  return (
                    <div key={log.id} className="px-6 py-4 hover:bg-zinc-50/40 transition-colors">
                      <div className="flex items-center justify-between gap-3">
                        <div className="flex items-center gap-2.5 min-w-0">
                          {renderLogStatus(log)}
                          <span className="text-zinc-300">·</span>
                          <span className="text-[13px] text-zinc-500">
                            {LAYER_LABELS[log.verification_layer] || log.verification_layer}
                          </span>
                          <span className="text-zinc-300 hidden sm:inline">·</span>
                          <span className="font-mono text-[13px] text-zinc-700 truncate hidden sm:inline">
                            {log.raw_message}
                          </span>
                        </div>
                        <div className="flex items-center gap-2 shrink-0 font-mono text-xs tabular-nums">
                          {isVerifiedProof && (
                            <>
                              <span className="rounded-md bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                                +0.8% readiness
                              </span>
                              <span className="hidden md:inline rounded-md bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                                +1.5% waste fit
                              </span>
                              <span className="text-sm font-semibold text-emerald-700">
                                -{log.apr_discount_delta.toFixed(1)}% rate
                              </span>
                            </>
                          )}
                          {!isVerifiedProof && isConsistentDaily && (
                            <span className="rounded-md bg-emerald-50 px-2 py-0.5 font-medium text-emerald-700">
                              +0.3% readiness
                            </span>
                          )}
                          {needsReview && (
                            <span className="rounded-md bg-rose-50 px-2 py-0.5 font-medium text-rose-600">
                              -4.0% readiness · 0% rate
                            </span>
                          )}
                          {!isVerifiedProof && !isConsistentDaily && !needsReview && (
                            <span className="text-sm font-semibold text-zinc-400">0%</span>
                          )}
                        </div>
                      </div>

                      <p className="mt-1.5 text-sm text-zinc-600 leading-relaxed">{log.summary}</p>

                      {needsReview && (
                        <div className="mt-3 flex items-center gap-2">
                          <button
                            onClick={() => onReviewLog(log.id, 'APPROVED')}
                            className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700 hover:bg-emerald-100"
                          >
                            Approve
                          </button>
                          <button
                            onClick={() => onReviewLog(log.id, 'REJECTED')}
                            className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-medium text-rose-700 hover:bg-rose-100"
                          >
                            Reject
                          </button>
                          <button
                            onClick={() => onReviewLog(log.id, 'REQUEST_PROOF')}
                            className="rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 hover:bg-zinc-50"
                          >
                            Ask for Proof
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </main>
        ) : (
          <div className="lg:col-span-9 rounded-2xl border border-zinc-200 bg-white p-10 text-center text-sm text-zinc-500">
            Select a seller to view their case.
          </div>
        )}
      </div>
    </div>
  );
};
