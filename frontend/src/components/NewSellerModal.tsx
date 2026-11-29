import React, { useState } from 'react';
import { X } from 'lucide-react';
import type { CommodityBaseline } from '../types';

interface Props {
  commodities: CommodityBaseline[];
  onClose: () => void;
  onCreate: (payload: Record<string, unknown>) => Promise<void>;
}

const COUNTRY_PRESETS = [
  { name: 'Nigeria', iso3: 'NGA', city: 'Lagos' },
  { name: 'Kenya', iso3: 'KEN', city: 'Nairobi' },
  { name: 'Ghana', iso3: 'GHA', city: 'Accra' },
  { name: 'Philippines', iso3: 'PHL', city: 'Manila' },
  { name: 'Peru', iso3: 'PER', city: 'Cusco' },
  { name: 'India', iso3: 'IND', city: 'Pune' },
  { name: 'Uganda', iso3: 'UGA', city: 'Kampala' },
  { name: 'Senegal', iso3: 'SEN', city: 'Dakar' },
  { name: 'Bangladesh', iso3: 'BGD', city: 'Dhaka' },
  { name: 'Indonesia', iso3: 'IDN', city: 'Surabaya' },
];

export const NewSellerModal: React.FC<Props> = ({ commodities, onClose, onCreate }) => {
  const [name, setName] = useState('');
  const [countryIso, setCountryIso] = useState('NGA');
  const [city, setCity] = useState('Lagos');
  const [borrowerType, setBorrowerType] = useState('Solo MSME');
  const [sector, setSector] = useState('Food');
  const [commodity, setCommodity] = useState('tomatoes');
  const [loanAmount, setLoanAmount] = useState(320);
  const [monthlyStock, setMonthlyStock] = useState(480);
  const [monthlyFuel, setMonthlyFuel] = useState(45);
  const [busy, setBusy] = useState(false);

  const selectedCountry = COUNTRY_PRESETS.find((c) => c.iso3 === countryIso) || COUNTRY_PRESETS[0];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setBusy(true);
    try {
      await onCreate({
        name: name.trim(),
        city: city.trim() || selectedCountry.city,
        country_name: selectedCountry.name,
        iso3: selectedCountry.iso3,
        borrower_type: borrowerType,
        sector,
        commodity,
        loan_amount_usd: Number(loanAmount),
        monthly_stock_usd: Number(monthlyStock),
        monthly_fuel_usd: Number(monthlyFuel),
        term_months: 9,
      });
      onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-950/40 backdrop-blur-xs p-4">
      <div className="w-full max-w-lg rounded-2xl border border-zinc-200 bg-white shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between border-b border-zinc-100 px-6 py-4">
          <h2 className="text-base font-semibold text-zinc-900">Add New Seller</h2>
          <button onClick={onClose} className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700">
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <label className="block col-span-2">
              <span className="text-xs font-medium text-zinc-600">Name</span>
              <input
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Zainab Bello"
                className="mt-1 w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="text-xs font-medium text-zinc-600">Country</span>
              <select
                value={countryIso}
                onChange={(e) => {
                  const iso = e.target.value;
                  setCountryIso(iso);
                  const found = COUNTRY_PRESETS.find((c) => c.iso3 === iso);
                  if (found) setCity(found.city);
                }}
                className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              >
                {COUNTRY_PRESETS.map((c) => (
                  <option key={c.iso3} value={c.iso3}>
                    {c.name} ({c.iso3})
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="text-xs font-medium text-zinc-600">City / Market</span>
              <input
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="mt-1 w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="text-xs font-medium text-zinc-600">Type</span>
              <select
                value={borrowerType}
                onChange={(e) => setBorrowerType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              >
                <option value="Solo MSME">Small Business</option>
                <option value="Individual / Household">Household / Individual</option>
              </select>
            </label>

            <label className="block">
              <span className="text-xs font-medium text-zinc-600">Sector</span>
              <select
                value={sector}
                onChange={(e) => setSector(e.target.value)}
                className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              >
                <option value="Food">Food</option>
                <option value="Agriculture">Agriculture</option>
                <option value="Retail">Retail</option>
                <option value="Services">Services</option>
                <option value="Housing">Housing</option>
                <option value="Manufacturing">Manufacturing</option>
              </select>
            </label>

            <label className="block col-span-2">
              <span className="text-xs font-medium text-zinc-600">What They Sell</span>
              <select
                value={commodity}
                onChange={(e) => setCommodity(e.target.value)}
                className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm focus:border-emerald-500 focus:outline-none"
              >
                {commodities.map((c) => (
                  <option key={c.commodity} value={c.commodity}>
                    {c.trade_label} ({c.recommended_upgrade}, ${c.upgrade_cost_usd})
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <span className="text-xs font-medium text-zinc-600">Loan Amount ($)</span>
              <input
                type="number"
                min={50}
                max={10000}
                value={loanAmount}
                onChange={(e) => setLoanAmount(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-zinc-200 px-3 py-2 text-sm tabular-nums focus:border-emerald-500 focus:outline-none"
              />
            </label>

            <label className="block">
              <span className="text-xs font-medium text-zinc-600">Monthly Stock / Fuel ($)</span>
              <div className="mt-1 grid grid-cols-2 gap-2">
                <input
                  type="number"
                  value={monthlyStock}
                  onChange={(e) => setMonthlyStock(Number(e.target.value))}
                  title="Monthly Stock USD"
                  className="w-full rounded-lg border border-zinc-200 px-2.5 py-2 text-sm tabular-nums focus:border-emerald-500 focus:outline-none"
                />
                <input
                  type="number"
                  value={monthlyFuel}
                  onChange={(e) => setMonthlyFuel(Number(e.target.value))}
                  title="Monthly Fuel USD"
                  className="w-full rounded-lg border border-zinc-200 px-2.5 py-2 text-sm tabular-nums focus:border-emerald-500 focus:outline-none"
                />
              </div>
            </label>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-zinc-200 px-4 py-2 text-sm font-medium text-zinc-700 hover:bg-zinc-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="rounded-lg bg-zinc-900 px-4 py-2 text-sm font-medium text-white hover:bg-zinc-800 disabled:opacity-50"
            >
              {busy ? 'Adding…' : 'Add Seller'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
