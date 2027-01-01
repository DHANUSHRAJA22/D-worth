// API contract types mirroring backend/app/schemas.
// Financial decimals are strings end-to-end; the browser never parses them as floats.

export interface UserOut {
  id: string;
  email: string;
  username: string | null;
  base_currency: string;
  timezone: string;
  is_active: boolean;
  created_at: string;
}

export interface LoginResponse {
  user: UserOut;
  csrf_token: string;
}

export interface HealthOut {
  status: string;
  database: string;
  environment: string;
  scheduler: string;
  fixture_mode: boolean;
}

export interface PortfolioOut {
  id: string;
  user_id: string;
  name: string;
  base_currency: string;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export type AccountType =
  | "indian_broker"
  | "us_broker"
  | "mutual_fund_folio"
  | "gold_physical"
  | "cash"
  | "cash_wallet"
  | "fixed_deposit"
  | "other";

export interface AccountOut {
  id: string;
  user_id: string;
  portfolio_id: string;
  account_type: AccountType;
  label: string;
  institution_name: string | null;
  currency: string;
  entry_mode: "automatic" | "manual";
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface DataProviderOut {
  code: string;
  name: string;
  kind: string;
  status: string;
}

export interface ProviderAccountLinkOut {
  id: string;
  user_id: string;
  provider_code: string;
  account_id: string;
  external_account_ref: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface ManualValuationOut {
  id: string;
  user_id: string;
  account_id: string;
  instrument_id: string | null;
  valuation_date: string;
  value_amount: string;
  currency: string;
  quantity: string | null;
  quantity_unit: string | null;
  source_kind: string;
  freshness: string;
  entered_by: string;
  note: string | null;
  status: "active" | "superseded" | string;
  supersedes_id: string | null;
  created_at: string;
}

export interface PriceProvenanceOut {
  value: string;
  price_kind: string;
  source: string;
  as_of: string;
  fetched_at: string;
  freshness: string;
}

export interface FxProvenanceOut {
  source: string;
  rate: string;
  as_of: string;
  freshness: string;
  base_currency: string;
  quote_currency: string;
}

export interface PositionValuationOut {
  account_id: string;
  account_label: string;
  account_type: string;
  entry_mode: string;
  holding_source: "ledger" | "snapshot" | "manual" | string;
  holding_as_of: string | null;
  instrument_id: string | null;
  instrument_name: string | null;
  symbol?: string | null;
  asset_class: string | null;
  quantity: string | null;
  quantity_unit: string | null;
  currency: string;
  native_value: string | null;
  value_inr: string | null;
  status: "priced" | "unpriced" | "unconvertible" | string;
  is_manual: boolean;
  is_user_entered?: boolean;
  is_stale: boolean;
  average_buy_price?: string | null;
  cost_basis_inr?: string | null;
  unrealized_pnl_inr?: string | null;
  unrealized_pnl_pct?: string | null;
  realized_pnl_inr?: string | null;
  dividends_inr?: string | null;
  manual_valuation_id: string | null;
  manual_valuation_date: string | null;
  price: PriceProvenanceOut | null;
  fx: FxProvenanceOut | null;
  warning: string | null;
}

export interface AssetClassBreakdownOut {
  asset_class: string;
  total_inr: string;
  allocation_pct?: string | null;
  total_is_partial: boolean;
  position_count: number;
  manual_count: number;
  stale_count: number;
  unpriced_count: number;
  unconvertible_count: number;
}

export interface AccountBreakdownOut {
  account_id: string;
  account_label: string;
  account_type: string;
  entry_mode: string;
  total_inr: string;
  allocation_pct?: string | null;
  total_is_partial: boolean;
  position_count: number;
  manual_count: number;
  stale_count: number;
  unpriced_count: number;
  unconvertible_count: number;
}

export interface ValuationOut {
  generated_at: string;
  valuation_date: string;
  reporting_currency: string;
  total_inr: string;
  return_is_partial?: boolean;
  unconverted_returns?: {
    account_id: string;
    instrument_id: string;
    currency: string;
    realized_pnl_native: string;
    dividends_native: string;
  }[];
  invested_inr?: string;
  unrealized_pnl_inr?: string;
  unrealized_pnl_pct?: string | null;
  realized_pnl_inr?: string;
  dividends_inr?: string;
  /** unrealized + realized + dividends, absolute INR (D-024; no % while O-17 open). */
  total_return_inr?: string;
  total_is_partial: boolean;
  stale_count: number;
  unpriced_count: number;
  unconvertible_count: number;
  warnings: string[];
  positions: PositionValuationOut[];
  by_asset_class?: AssetClassBreakdownOut[];
  by_account?: AccountBreakdownOut[];
}

export interface ValuationHistoryPointOut {
  valuation_date: string;
  total_inr: string;
  total_is_partial: boolean;
  stale_count: number;
  unpriced_count: number;
  unconvertible_count: number;
}

export interface ValuationHistoryOut {
  reporting_currency: string;
  from_date: string;
  to_date: string;
  points: ValuationHistoryPointOut[];
}

/**
 * Server-computed net-worth summary: True Net Worth = Assets − Liabilities.
 * Computed on the backend; the browser only formats the returned strings.
 */
export interface NetWorthOut {
  as_of: string;
  total_assets_inr: string;
  portfolio_assets_inr: string;
  esop_vested_value_inr: string;
  total_liabilities_inr: string;
  /** True net worth (assets − liabilities) in INR — server computed. */
  net_worth_inr: string;
  is_partial: boolean;
  warnings: string[];
  esop_unvested_shares: string;
  esop_unvested_value_inr: string | null;
  liability_count: number;
  esop_grant_count: number;
  generated_at: string;
}

export interface TransactionOut {
  id: string;
  user_id: string;
  account_id: string;
  instrument_id: string | null;
  instrument_name: string | null;
  symbol: string | null;
  transaction_type: string;
  trade_date: string;
  quantity: string | null;
  unit_price: string | null;
  gross_amount: string | null;
  fees_amount: string;
  taxes_amount: string;
  net_amount: string | null;
  currency: string;
  provider_code: string | null;
  status: string;
  supersedes_transaction_id: string | null;
  is_user_entered: boolean;
  created_at: string;
  // Added with the market-data stack (D-024); optional so the UI works against
  // backends that have not deployed the extension yet.
  unit_price_source?: string | null;
  unit_price_as_of?: string | null;
  exchange?: string | null;
  asset_class?: string | null;
}

export interface InstrumentOut {
  id: string;
  asset_class: string;
  name: string;
  currency: string;
  isin: string | null;
  exchange: string | null;
  ticker: string | null;
  metadata: Record<string, unknown>;
}

export interface SyncRunOut {
  id: string;
  user_id: string | null;
  provider_code: string;
  account_id: string | null;
  scope: string;
  trigger: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  stats: Record<string, unknown>;
  error_summary: string | null;
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: Array<{ field: string; message: string }>;
  };
}

export interface FieldErrorDetail {
  field: string;
  message: string;
}

// --- Market data stack (D-023 / D-024) ---------------------------------------

export type MarketCode = "IN" | "US" | "MF" | "CR";

/** Recorded freshness of a market data point; never inferred in the browser. */
export type PriceFreshness = "live" | "delayed" | "eod" | "manual" | string;

export interface MarketCandidateOut {
  provider_code: string;
  market: MarketCode;
  exchange: string;
  symbol: string;
  name: string;
  isin: string | null;
  asset_class: string;
  currency: string;
  latest_price: string | null;
  latest_price_date: string | null;
  latest_price_source: string | null;
  latest_price_freshness: PriceFreshness | null;
  former_symbol: string | null;
  provider_id: string | null;  // Provider-specific identifier (e.g. CoinGecko ID)
}

export interface PricePreviewOut {
  instrument: MarketCandidateOut;
  purchase_date: string;
  price_date: string;
  unit_price: string;
  price_kind: string;
  source: string;
  freshness: PriceFreshness;
  unit_price_source: "provider_eod" | "provider_quote" | string;
  is_auto: boolean;
  /**
   * Backend-computed estimate only; authoritative amounts stay server-side.
   * Null when quantity is omitted or the estimate overflows backend precision.
   */
  estimated_amount: string | null;
  note: string | null;
}

export interface QuickAddHoldingResultOut {
  transaction: TransactionOut;
  instrument: InstrumentOut;
  account: AccountOut;
  portfolio: PortfolioOut;
  auto_priced: boolean;
  price_note: string | null;
  market_data_warnings: string[];
}

export interface MarketRefreshOut {
  failed_holdings?: { instrument_id: string; label: string; reason: string }[];
  status: "succeeded" | "partial" | "failed" | string;
  refreshed_at: string;
  prices_created: number;
  prices_skipped: number;
  prices_failed: number;
  fx_created: number;
  fx_skipped: number;
  warnings: string[];
}

export interface MarketProviderStatusOut {
  code: string;
  name: string;
  markets: string[];
  freshness: PriceFreshness | null;
  configured: boolean;
  status: "available" | "keyless" | "unconfigured" | "error" | string;
  detail: string | null;
  data_as_of: string | null;
}

export interface MarketCatalogStatusOut {
  in_as_of: string | null;
  mf_as_of: string | null;
  in_count: number;
  mf_count: number;
}

export interface MarketStatusOut {
  generated_at: string;
  providers: MarketProviderStatusOut[];
  catalog: MarketCatalogStatusOut;
  last_refresh_at: string | null;
  warnings: string[];
}

export interface SupersedeTransactionInput {
  trade_date?: string;
  quantity?: string;
  unit_price?: string;
  gross_amount?: string;
  fees_amount?: string;
  taxes_amount?: string;
}

// --- Analytics (XIRR / TWR / cash flow) --------------------------------------

export interface XirrRequest {
  flows: Array<{ date: string; amount: string }>;
}

export interface XirrResponse {
  /** Annualized IRR as a decimal fraction (e.g. "0.10" = 10%). */
  xirr: string | null;
  /** Annualized IRR as a percentage (e.g. "10.00"). */
  xirr_percent: string | null;
  /** NPV at the solved rate. */
  npv_at_solution: string | null;
  flows_count: number;
  date_range_days: number;
}

export interface TwrRequest {
  returns: Array<{ period: string; return_pct: string }>;
}

export interface TwrResponse {
  /** Time-weighted return as a decimal fraction. */
  twr: string | null;
  /** Time-weighted return as a percentage. */
  twr_percent: string | null;
  sub_period_count: number;
}

export interface CashFlowPoint {
  period: string;
  inflows: string;
  outflows: string;
  net: string;
  running_balance: string;
}

export interface CashFlowResponse {
  group_by: string;
  points: CashFlowPoint[];
  totals: { inflows: string; outflows: string; net: string };
}

// --- Tax reporting ----------------------------------------------------------

export interface TaxRuleVersion {
  financial_year: string;
  stcg_rate_pct: string;
  ltcg_rate_pct: string;
  ltcg_exemption_limit_inr: string | null;
  effective_from: string;
  effective_to: string | null;
  source: string;
}

export interface TaxReportHolding {
  symbol: string;
  instrument_name: string | null;
  buy_date: string;
  sell_date: string | null;
  holding_period_days: number;
  classification: "STCG" | "LTCG" | "short_term" | "long_term" | string;
  gain_inr: string;
  tax_inr: string;
}

export interface TaxReport {
  financial_year: string;
  tax_rule_version: TaxRuleVersion | null;
  stcg_gain_inr: string;
  ltcg_gain_inr: string;
  stcg_tax_inr: string;
  ltcg_tax_inr: string;
  total_tax_inr: string;
  is_estimate: boolean;
  holdings: TaxReportHolding[];
  generated_at: string;
}

export interface CapitalGainsAssetClassRow {
  asset_class: string;
  realized_gain_inr: string;
  realized_loss_inr: string;
  net_gain_inr: string;
}

export interface CapitalGainsHolding {
  symbol: string;
  instrument_name: string | null;
  buy_date: string;
  sell_date: string | null;
  holding_period_days: number;
  gain_inr: string;
  loss_inr: string | null;
}

export interface CapitalGainsReport {
  financial_year: string;
  realized_gain_inr: string;
  realized_loss_inr: string;
  net_gain_inr: string;
  tax_inr: string;
  by_asset_class: CapitalGainsAssetClassRow[];
  holdings: CapitalGainsHolding[];
  generated_at: string;
}

// --- Goals ------------------------------------------------------------------

export type GoalStatus = "active" | "achieved" | "paused" | string;

export interface FinancialGoal {
  id: string;
  user_id: string;
  name: string;
  goal_type: string;
  target_amount: string;
  target_date: string;
  current_amount: string;
  currency: string;
  status: GoalStatus;
  created_at: string;
  updated_at: string;
}

export interface GoalContribution {
  id: string;
  goal_id: string;
  amount: string;
  notes: string | null;
  contributed_at: string;
}

export interface GoalProgress {
  goal_id: string;
  target_amount: string;
  current_amount: string;
  progress_pct: string;
  remaining_amount: string;
  required_monthly_contribution: string | null;
  months_remaining: number | null;
  projected_achievement_date: string | null;
  is_estimate: boolean;
  contributions: GoalContribution[];
}

// --- Alerts -----------------------------------------------------------------

export type AlertType = "price_above" | "price_below" | "price_change_pct" | string;

export interface Alert {
  id: string;
  user_id: string;
  instrument_id: string | null;
  symbol: string | null;
  instrument_name: string | null;
  alert_type: AlertType;
  threshold: string;
  threshold_currency: string | null;
  status: "active" | "triggered" | "disabled" | string;
  created_at: string;
  triggered_at: string | null;
}

export interface AlertNotification {
  id: string;
  alert_id: string;
  message: string;
  triggered_at: string;
  read: boolean;
}

export interface AlertInput {
  instrument_id: string | null;
  symbol: string | null;
  instrument_name: string | null;
  alert_type: AlertType;
  threshold: string;
  threshold_currency: string | null;
}

export type ImportFormat = "auto" | "generic" | "zerodha" | "groww" | "indmoney" | "binance";
export type ImportStatementKind = "tradebook" | "holdings_snapshot";

export interface ImportRowOut {
  row_number: number;
  symbol: string;
  name: string | null;
  isin?: string | null;
  asset_class: string;
  exchange: string | null;
  transaction_type: string;
  trade_date: string;
  quantity: string;
  unit_price: string;
  fees_amount: string;
  currency: string;
  fingerprint: string;
  status: "ready" | "duplicate" | "skipped" | "error";
  resolution?: string | null;
  error: string | null;
}

export interface ImportPreviewOut {
  detected_format: string;
  statement_kind?: ImportStatementKind;
  file_kind?: string;
  sheet_name?: string | null;
  total_rows: number;
  ready_count: number;
  duplicate_count: number;
  skipped_count?: number;
  error_count: number;
  warnings?: string[];
  rows: ImportRowOut[];
}

export interface ImportCommitOut {
  detected_format: string;
  statement_kind?: ImportStatementKind;
  imported_count: number;
  skipped_duplicates: number;
  skipped_count?: number;
  error_count: number;
  accounts_created: number;
  instruments_created: number;
  provider_refs_attached?: number;
  sample_errors: string[];
  warnings: string[];
}

// --- Recurring engine (Phase 6) --------------------------------------------

export type RecurringKind = "sip" | "recurring_deposit" | "subscription" | "daily_investment";

export type RecurringFrequency = "daily" | "weekly" | "monthly" | "quarterly" | "yearly";

export type RecurringStatus = "active" | "paused" | "completed";

export interface RecurringRuleOut {
  id: string;
  user_id: string;
  kind: RecurringKind;
  frequency: RecurringFrequency;
  amount: string;
  currency: string;
  start_date: string;
  end_date: string | null;
  day_of_month: number | null;
  next_run_date: string;
  status: RecurringStatus;
  instrument_id: string | null;
  symbol: string | null;
  account_id: string | null;
  label: string;
  note: string | null;
  created_at: string;
  updated_at: string;
}

export interface RecurringRuleCreate {
  kind: RecurringKind;
  frequency: RecurringFrequency;
  amount: string;
  currency?: string;
  start_date: string;
  end_date?: string | null;
  day_of_month?: number | null;
  next_run_date: string;
  instrument_id?: string | null;
  symbol?: string | null;
  account_id?: string | null;
  label: string;
  note?: string | null;
}

export interface RecurringRuleUpdate {
  amount?: string;
  currency?: string;
  end_date?: string | null;
  day_of_month?: number | null;
  next_run_date?: string | null;
  status?: RecurringStatus;
  label?: string;
  note?: string | null;
}

export interface RecurringExecutionOut {
  id: string;
  rule_id: string;
  due_date: string;
  amount: string;
  currency: string;
  status: string;
  transaction_id: string | null;
  manual_valuation_id: string | null;
  created_at: string;
}

export interface RunDueResponse {
  executed: number;
  skipped_duplicates: number;
  executions: RecurringExecutionOut[];
}

export interface RecurringSummaryItem {
  currency: string;
  monthly_equivalent: string;
  annualized_equivalent: string;
  rule_count: number;
}

/** Server-computed recurring commitment summary, grouped by currency. */
export interface RecurringSummary {
  items: RecurringSummaryItem[];
  is_estimate: boolean;
  warnings: string[];
}

// --- ESOP (Phase 6) --------------------------------------------------------

export type EsopGrantType = "rsu" | "option";

export interface EsopGrantOut {
  id: string;
  user_id: string;
  company_name: string;
  symbol: string;
  grant_type: EsopGrantType;
  total_shares: string;
  vested_shares: string;
  exercise_price_usd: string | null;
  grant_date: string;
  vest_schedule_note: string | null;
  created_at: string;
  updated_at: string;
}

export interface EsopGrantCreate {
  company_name: string;
  symbol: string;
  grant_type: EsopGrantType;
  total_shares: string;
  vested_shares?: string;
  exercise_price_usd?: string | null;
  grant_date: string;
  vest_schedule_note?: string | null;
}

export interface EsopGrantUpdate {
  total_shares?: string;
  vested_shares?: string;
  exercise_price_usd?: string | null;
  grant_date?: string;
  vest_schedule_note?: string | null;
}

export interface EsopPinnedWidget {
  symbol: string;
  company_name: string;
  price_usd: string | null;
  price_inr: string | null;
  usd_inr_fx: string | null;
  price_freshness: string | null;
  price_as_of: string | null;
  /** When the recorded USD/INR FX rate was effective. */
  fx_as_of?: string | null;
  total_shares: string;
  vested_shares: string;
  unvested_shares: string;
  exercise_price_usd: string | null;
  /** INR value of vested shares (contributes to Net Worth). */
  vested_value_inr?: string | null;
  /** INR value of unvested shares (excluded from Net Worth). */
  unvested_value_inr?: string | null;
  total_grant_value_inr: string | null;
  estimated_gain_inr: string | null;
  warnings?: string[];
  last_updated?: string | null;
}

// --- Liabilities (Phase 6) -------------------------------------------------

export type LiabilityType =
  | "home_loan"
  | "car_loan"
  | "personal_loan"
  | "education_loan"
  | "credit_card"
  | "other";

export type LiabilityStatus = "active" | "closed";

export interface AmortizationScheduleRow {
  month: number;
  opening_balance?: string | null;
  emi?: string | null;
  payment?: string | null;
  interest?: string | null;
  principal?: string | null;
  closing_balance?: string | null;
  balance?: string | null;
}

/** Server-computed loan payoff preview for a single liability. */
export interface LiabilityAmortizationOut {
  monthly_emi: string | null;
  feasible: boolean;
  months_to_payoff: number | null;
  total_interest: string | null;
  total_payment: string | null;
  user_remaining_months: number | null;
  remaining_months_mismatch: boolean;
  warning: string | null;
  schedule_preview: AmortizationScheduleRow[];
}

export interface LiabilityOut {
  id: string;
  user_id: string;
  liability_type: LiabilityType;
  label: string;
  principal_outstanding: string;
  interest_rate_annual: string;
  emi_amount: string;
  emi_day_of_month: number | null;
  remaining_months: number | null;
  currency: string;
  status: LiabilityStatus;
  created_at: string;
  updated_at: string;
  amortization?: LiabilityAmortizationOut | null;
}

export interface LiabilityCreate {
  liability_type: LiabilityType;
  label: string;
  principal_outstanding: string;
  interest_rate_annual?: string;
  emi_amount?: string;
  emi_day_of_month?: number | null;
  remaining_months?: number | null;
  currency?: string;
  status?: LiabilityStatus;
}

export interface LiabilityUpdate {
  principal_outstanding?: string;
  interest_rate_annual?: string;
  emi_amount?: string;
  emi_day_of_month?: number | null;
  remaining_months?: number | null;
  currency?: string;
  status?: LiabilityStatus;
  label?: string;
}

export interface LiabilitySummary {
  total_liabilities_inr: string;
  monthly_emi_outflow_inr: string;
  active_liability_count: number;
  debt_to_asset_ratio: string | null;
  as_of?: string;
  is_partial?: boolean;
  warnings?: string[];
}
