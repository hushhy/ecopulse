import React, { useMemo, useState } from 'react';
import type { Seller } from '../types';

interface Props {
  sellers: Seller[];
  onInspectSeller: (id: number) => void;
}

type Scope = 'all' | 'funded' | 'waiting';

function calcLenderProfit(costUsd: number, monthlyPayment: number, termMonths: number): number {
  return Math.max(0, monthlyPayment * termMonths - costUsd);
}

export const AnalyticsView: React.FC<Props> = ({ sellers, onInspectSeller }) => {
  const [scope, setScope] = useState<Scope>('all');

  const scopedSellers = useMemo(() => {
    if (scope === 'funded') return sellers.filter((s) => s.upgrade_status === 'DISBURSED_OEM');
    if (scope === 'waiting') return sellers.filter((s) => s.upgrade_status !== 'DISBURSED_OEM');
    return sellers;
  }, [sellers, scope]);

  const stats = useMemo(() => {
    const count = scopedSellers.length;
    const fundedCount = scopedSellers.filter((s) => s.upgrade_status === 'DISBURSED_OEM').length;
    const totalLoans = scopedSellers.reduce((acc, s) => acc + s.option_a_diagnosis.upgrade_cost_usd, 0);
    const monthlySellerProfit = scopedSellers.reduce(
      (acc, s) => acc + s.option_a_diagnosis.net_monthly_cashflow_lift_usd,
      0,
    );

    const yearlySellerProfit = scopedSellers.reduce((acc, s) => {
      const d = s.option_a_diagnosis;
      const term = Math.min(12, d.term_months);
      const afterPayoff = Math.max(0, 12 - term);
      return acc + d.net_monthly_cashflow_lift_usd * term + d.projected_monthly_savings_usd * afterPayoff;
    }, 0);

    const lenderProfit = scopedSellers.reduce((acc, s) => {
      const d = s.option_a_diagnosis;
      return acc + calcLenderProfit(d.upgrade_cost_usd, d.monthly_installment_usd, d.term_months);
    }, 0);

    const wasteKgYr = scopedSellers.reduce(
      (acc, s) => acc + s.option_a_diagnosis.annual_kg_waste_avoided,
      0,
    );
    const co2KgYr = scopedSellers.reduce(
      (acc, s) => acc + s.option_a_diagnosis.annual_co2e_kg_avoided,
      0,
    );
    const avgReadiness =
      count > 0 ? scopedSellers.reduce((acc, s) => acc + s.ml.finance_qualification_pct, 0) / count : 0;
    const verifiedProofs = scopedSellers.reduce((acc, s) => acc + s.verified_proofs_count, 0);
    const blockedCount = scopedSellers.reduce(
      (acc, s) =>
        acc +
        s.logs.filter(
          (l) => l.verification_status === 'FLAGGED_ANOMALY' || l.verification_status === 'SELF_CLAIM_BLOCKED',
        ).length,
      0,
    );

    const timeline = Array.from({ length: 12 }, (_, idx) => {
      const month = idx + 1;
      let sellerTotal = 0;
      let lenderTotal = 0;
      for (const s of scopedSellers) {
        const d = s.option_a_diagnosis;
        const paidMonths = Math.min(month, d.term_months);
        const freeMonths = Math.max(0, month - d.term_months);
        sellerTotal +=
          d.net_monthly_cashflow_lift_usd * paidMonths + d.projected_monthly_savings_usd * freeMonths;
        lenderTotal += d.monthly_installment_usd * paidMonths;
      }
      return {
        month,
        sellerTotal: Math.round(sellerTotal),
        lenderTotal: Math.round(lenderTotal),
      };
    });

    const countryMap = new Map<
      string,
      { country: string; sellers: number; wasteKg: number; yearlyProfit: number }
    >();
    for (const s of scopedSellers) {
      const d = s.option_a_diagnosis;
      const term = Math.min(12, d.term_months);
      const yrProfit =
        d.net_monthly_cashflow_lift_usd * term + d.projected_monthly_savings_usd * Math.max(0, 12 - term);
      const cur = countryMap.get(s.country_name) || {
        country: s.country_name,
        sellers: 0,
        wasteKg: 0,
        yearlyProfit: 0,
      };
      cur.sellers += 1;
      cur.wasteKg += d.annual_kg_waste_avoided;
      cur.yearlyProfit += yrProfit;
      countryMap.set(s.country_name, cur);
    }
    const byCountry = Array.from(countryMap.values()).sort((a, b) => b.yearlyProfit - a.yearlyProfit);

    return {
      count,
      fundedCount,
      totalLoans,
      monthlySellerProfit,
      yearlySellerProfit,
      lenderProfit,
      wasteKgYr,
      co2KgYr,
      avgReadiness,
      verifiedProofs,
      blockedCount,
      timeline,
      byCountry,
    };
  }, [scopedSellers]);

  const maxMonthlySavings = Math.max(
    1,
    ...scopedSellers.map((s) => s.option_a_diagnosis.projected_monthly_savings_usd),
  );
  const maxTimelineVal = Math.max(
    1,
    ...stats.timeline.map((t) => Math.max(t.sellerTotal, t.lenderTotal)),
  );
  const maxCountryProfit = Math.max(1, ...stats.byCountry.map((c) => c.yearlyProfit));

  return (
    <div className="mx-auto max-w-[1280px] w-full px-4 sm:px-6 py-6 space-y-6">
      {/* Clean Header & Filter */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-[22px] font-semibold tracking-tight text-zinc-900">Projected Impact and Profit</h1>

        <div className="inline-flex items-center rounded-xl border border-zinc-200/80 bg-white p-1 text-xs font-medium">
          {(
            [
              ['all', `All (${sellers.length})`],
              ['funded', `Funded (${sellers.filter((s) => s.upgrade_status === 'DISBURSED_OEM').length})`],
              ['waiting', `Waiting (${sellers.filter((s) => s.upgrade_status !== 'DISBURSED_OEM').length})`],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setScope(key)}
              className={`rounded-lg px-3 py-1.5 transition-colors ${
                scope === key ? 'bg-zinc-900 text-white' : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {scopedSellers.length === 0 ? (
        <div className="rounded-2xl border border-zinc-200/80 bg-white p-12 text-center text-sm text-zinc-500">
          No sellers in this group yet.
        </div>
      ) : (
        <>
          {/* 4 Clean KPI Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="rounded-2xl border border-zinc-200/80 bg-white p-5">
              <div className="text-[13px] text-zinc-500">Seller Profit (1 yr)</div>
              <div className="mt-2 text-[28px] leading-none font-semibold font-mono tabular-nums text-emerald-700">
                +${Math.round(stats.yearlySellerProfit).toLocaleString()}
              </div>
              <div className="mt-2 text-xs text-zinc-500 font-mono">
                +${Math.round(stats.monthlySellerProfit).toLocaleString()}/mo
              </div>
            </div>

            <div className="rounded-2xl border border-zinc-200/80 bg-white p-5">
              <div className="text-[13px] text-zinc-500">Lender Profit</div>
              <div className="mt-2 text-[28px] leading-none font-semibold font-mono tabular-nums text-zinc-900">
                +${Math.round(stats.lenderProfit).toLocaleString()}
              </div>
              <div className="mt-2 text-xs text-zinc-500 font-mono">
                on ${Math.round(stats.totalLoans).toLocaleString()} lent
              </div>
            </div>

            <div className="rounded-2xl border border-zinc-200/80 bg-white p-5">
              <div className="text-[13px] text-zinc-500">Waste Saved (1 yr)</div>
              <div className="mt-2 text-[28px] leading-none font-semibold font-mono tabular-nums text-zinc-900">
                {(stats.wasteKgYr / 1000).toFixed(2)} t
              </div>
              <div className="mt-2 text-xs text-zinc-500 font-mono">
                {Math.round(stats.wasteKgYr).toLocaleString()} kg
              </div>
            </div>

            <div className="rounded-2xl border border-zinc-200/80 bg-white p-5">
              <div className="text-[13px] text-zinc-500">Pollution Cut (1 yr)</div>
              <div className="mt-2 text-[28px] leading-none font-semibold font-mono tabular-nums text-zinc-900">
                {(stats.co2KgYr / 1000).toFixed(2)} t
              </div>
              <div className="mt-2 text-xs text-zinc-500">CO₂e avoided</div>
            </div>
          </div>

          {/* 12-Month Growth Chart */}
          <div className="rounded-2xl border border-zinc-200/80 bg-white p-6">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-[15px] font-semibold text-zinc-900">12-Month Profit &amp; Loan Payback</h2>
              <div className="flex items-center gap-4 text-xs text-zinc-500">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-xs bg-emerald-500" />
                  Seller Profit
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2.5 w-2.5 rounded-xs bg-zinc-800" />
                  Loan Paid Back
                </span>
              </div>
            </div>

            <div className="mt-6 grid grid-cols-12 gap-2 items-end h-40 pt-2 border-b border-zinc-100">
              {stats.timeline.map((pt) => {
                const sellerPct = Math.max(4, Math.round((pt.sellerTotal / maxTimelineVal) * 100));
                const lenderPct = Math.max(4, Math.round((pt.lenderTotal / maxTimelineVal) * 100));
                return (
                  <div key={pt.month} className="flex flex-col items-center h-full justify-end group">
                    <div className="w-full flex items-end justify-center gap-1 h-full">
                      <div
                        title={`Month ${pt.month} Seller Profit: $${pt.sellerTotal.toLocaleString()}`}
                        style={{ height: `${sellerPct}%` }}
                        className="w-2.5 sm:w-3.5 rounded-t-md bg-emerald-500/90 group-hover:bg-emerald-600 transition-all"
                      />
                      <div
                        title={`Month ${pt.month} Loan Paid Back: $${pt.lenderTotal.toLocaleString()}`}
                        style={{ height: `${lenderPct}%` }}
                        className="w-2.5 sm:w-3.5 rounded-t-md bg-zinc-800/85 group-hover:bg-zinc-950 transition-all"
                      />
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="mt-2 grid grid-cols-12 gap-2 text-center text-[11px] font-mono text-zinc-400">
              {stats.timeline.map((pt) => (
                <div key={pt.month}>M{pt.month}</div>
              ))}
            </div>
          </div>

          {/* Bottom 2-Column Breakdown */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Profit by Seller */}
            <div className="lg:col-span-7 rounded-2xl border border-zinc-200/80 bg-white p-6">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-[15px] font-semibold text-zinc-900">Monthly Profit by Seller</h2>
                <span className="text-xs text-zinc-400">Savings vs Payment</span>
              </div>

              <div className="mt-5 space-y-3.5">
                {scopedSellers.map((s) => {
                  const d = s.option_a_diagnosis;
                  const savWidth = Math.max(8, Math.round((d.projected_monthly_savings_usd / maxMonthlySavings) * 100));
                  const payWidth = Math.max(6, Math.round((d.monthly_installment_usd / maxMonthlySavings) * 100));
                  return (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => onInspectSeller(s.id)}
                      className="w-full text-left group rounded-xl p-2 -mx-2 hover:bg-zinc-50 transition-colors"
                    >
                      <div className="flex items-center justify-between gap-2 text-sm">
                        <span className="font-medium text-zinc-900 truncate group-hover:text-emerald-700">
                          {s.name}
                        </span>
                        <span className="font-mono text-xs font-semibold text-emerald-700 tabular-nums shrink-0">
                          +${Math.round(d.net_monthly_cashflow_lift_usd)}/mo
                        </span>
                      </div>
                      <div className="mt-2 space-y-1.5">
                        <div className="flex items-center gap-2">
                          <div
                            className="h-2 rounded-full bg-emerald-500 transition-all"
                            style={{ width: `${savWidth}%` }}
                          />
                          <span className="font-mono text-[11px] text-zinc-500 tabular-nums shrink-0">
                            ${Math.round(d.projected_monthly_savings_usd)}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <div
                            className="h-2 rounded-full bg-zinc-300 transition-all"
                            style={{ width: `${payWidth}%` }}
                          />
                          <span className="font-mono text-[11px] text-zinc-500 tabular-nums shrink-0">
                            ${Math.round(d.monthly_installment_usd)}
                          </span>
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* By Country + Quick Summary */}
            <div className="lg:col-span-5 space-y-6">
              <div className="rounded-2xl border border-zinc-200/80 bg-white p-6">
                <h2 className="text-[15px] font-semibold text-zinc-900">Profit by Country (1 yr)</h2>
                <div className="mt-4 space-y-3.5">
                  {stats.byCountry.map((c) => {
                    const widthPct = Math.max(8, Math.round((c.yearlyProfit / maxCountryProfit) * 100));
                    return (
                      <div key={c.country}>
                        <div className="flex items-center justify-between text-sm">
                          <span className="font-medium text-zinc-800">{c.country}</span>
                          <span className="font-mono text-xs font-semibold text-emerald-700 tabular-nums">
                            +${Math.round(c.yearlyProfit).toLocaleString()}
                          </span>
                        </div>
                        <div className="mt-1.5 h-2 w-full rounded-full bg-zinc-100 overflow-hidden">
                          <div
                            className="h-full rounded-full bg-emerald-600 transition-all"
                            style={{ width: `${widthPct}%` }}
                          />
                        </div>
                        <div className="mt-1 text-[11px] text-zinc-400 font-mono">
                          {Math.round(c.wasteKg).toLocaleString()} kg waste saved
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="rounded-2xl border border-zinc-200/80 bg-white p-6">
                <h2 className="text-[15px] font-semibold text-zinc-900">Quick Summary</h2>
                <div className="mt-4 grid grid-cols-2 gap-4">
                  <div>
                    <div className="text-xs text-zinc-500">Funded</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-emerald-700 tabular-nums">
                      {stats.fundedCount} / {stats.count}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-zinc-500">Avg Readiness</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-zinc-900 tabular-nums">
                      {stats.avgReadiness.toFixed(0)}%
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-zinc-500">Verified Proofs</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-zinc-900 tabular-nums">
                      {stats.verifiedProofs}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs text-zinc-500">Fake Claims Blocked</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-zinc-900 tabular-nums">
                      {stats.blockedCount}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
