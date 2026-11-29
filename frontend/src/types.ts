export interface HealthResponse {
  status: string;
  app_name: string;
  verification_mode: string;
  telegram_bot_username: string;
  telegram_live_connected: boolean;
  models_loaded: boolean;
  model_1_winner: string | null;
  model_2_winner: string | null;
  countries_loaded: number;
}

export interface ShapDriver {
  feature: string;
  label: string;
  value: string;
  impact: number;
  strength_pct: number;
  direction: 'positive' | 'negative';
}

export interface ScoreExplanation {
  headline: string;
  positives: string[];
  watchouts: string[];
}

export interface MLScorePayload {
  models_loaded: boolean;
  base_finance_ml_pct: number;
  base_sdg12_ml_pct: number;
  finance_qualification_pct: number;
  sdg12_potential_pct: number;
  behavioral_finance_delta: number;
  behavioral_sdg12_delta: number;
  finance_drivers: ShapDriver[];
  sdg12_drivers: ShapDriver[];
  finance_explanation: ScoreExplanation;
  sdg12_explanation: ScoreExplanation;
  model_1_winner: string;
  model_2_winner: string;
  country_context?: {
    iso3: string;
    country_name: string;
    findex_account_pct?: number | null;
    findex_mobile_money_pct?: number | null;
    unbanked_gap_pct?: number | null;
    green_credit_opportunity_score?: number | null;
  };
}

export interface OptionADiagnosis {
  commodity: string;
  trade_label: string;
  fao_baseline_band_pct: [number, number];
  diagnosed_waste_pct: number;
  monthly_waste_loss_usd: number;
  recommended_asset: string;
  disbursement_mode: string;
  upgrade_cost_usd: number;
  term_months: number;
  base_apr_pct: number;
  green_apr_pct: number;
  monthly_installment_usd: number;
  projected_monthly_savings_usd: number;
  net_monthly_cashflow_lift_usd: number;
  payback_months: number;
  self_funding: boolean;
  annual_kg_waste_avoided: number;
  annual_co2e_kg_avoided: number;
  upgrade_active: boolean;
}

export interface ProofLog {
  id: number;
  seller_id: number;
  source: string;
  entry_type: string;
  raw_message: string;
  stock_bought_usd: number | null;
  sales_usd: number | null;
  reported_waste_pct: number | null;
  waste_kg: number | null;
  fuel_spend_usd: number | null;
  rail_reference: string | null;
  qr_code: string | null;
  vendor_name: string | null;
  receipt_sha256: string | null;
  receipt_dhash: string | null;
  verification_status: 'AUTO_VERIFIED' | 'FLAGGED_ANOMALY' | 'SELF_CLAIM_BLOCKED';
  verification_layer: string;
  reason_code: string;
  summary: string;
  apr_discount_delta: number;
  officer_override: string | null;
  created_at: string;
}

export interface Seller {
  id: number;
  name: string;
  city: string;
  country_name: string;
  iso3: string;
  borrower_type: string;
  sector: string;
  commodity: string;
  telegram_chat_id: string | null;
  telegram_handle: string | null;
  loan_amount_usd: number;
  term_months: number;
  repayment_interval: string;
  borrower_count: number;
  female_ratio: number;
  monthly_stock_usd: number;
  monthly_fuel_usd: number;
  base_apr_pct: number;
  upgrade_status: 'DIAGNOSING' | 'UPGRADE_READY' | 'REVIEW_FLAGGED' | 'DISBURSED_OEM';
  upgrade_asset: string | null;
  upgrade_disbursed_ref: string | null;
  created_at: string;
  verified_proofs_count: number;
  flagged_count: number;
  consistent_logs_count: number;
  verified_discount_pct: number;
  live_apr_pct: number;
  ml: MLScorePayload;
  option_a_diagnosis: OptionADiagnosis;
  logs: ProofLog[];
}

export interface CommodityBaseline {
  commodity: string;
  trade_label: string;
  fao_min_loss_pct: number;
  fao_median_loss_pct: number;
  fao_max_loss_pct: number;
  recommended_upgrade: string;
  upgrade_cost_usd: number;
  expected_loss_reduction_pct: number;
}
