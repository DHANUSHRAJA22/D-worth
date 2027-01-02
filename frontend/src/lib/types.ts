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

// ---------------------------------------------------------------------------
// Card Catcher
// ---------------------------------------------------------------------------

export type CardType = "credit" | "debit";
export type CardNetwork = "visa" | "mastercard" | "rupay" | "amex" | "other";
export type CardStatus = "active" | "inactive";
export type CardOwnershipType = "mine" | "friend";
export type CardOfferStatus = "active" | "expired";
export type CardSort = "recent" | "alpha" | "bank";
export type FinderEligibility =
  | "calculated"
  | "verify_eligibility"
  | "below_minimum"
  | "expired";

export interface CardLinkedSummary {
  id: string;
  bank_name: string;
  card_name: string;
  card_type: CardType;
  card_network: CardNetwork;
  owner_name: string;
  ownership_type: CardOwnershipType;
  card_image_path: string | null;
  last_four: string | null;
  status: CardStatus;
}

export interface CardOut extends CardLinkedSummary {
  color_theme: string | null;
  joining_fee: string | null;
  annual_fee: string | null;
  renewal_fee: string | null;
  statement_day?: number | null;
  due_day?: number | null;
  outstanding_amount?: string | null;
  minimum_due_amount?: string | null;
  category: string | null;
  notes: string | null;
  catalogue_card_id?: string | null;
  offer_count: number;
  benefit_count?: number;
  total_offers_count?: number;
  created_at: string;
  updated_at: string;
}

export interface CardOfferOut {
  id: string;
  title: string;
  category: string;
  description: string | null;
  discount_percent: string | null;
  flat_discount_amount: string | null;
  cashback_percent: string | null;
  max_benefit_amount: string | null;
  min_transaction_amount: string | null;
  usage_cap: string | null;
  eligible_platforms: string | null;
  valid_from: string | null;
  valid_until: string | null;
  terms: string | null;
  status: CardOfferStatus;
  notes: string | null;
  cards: CardLinkedSummary[];
  created_at: string;
  updated_at: string;
}

export interface CardDetailOut extends CardOut {
  offers: CardOfferOut[];
}

export interface CardCreateInput {
  bank_name: string;
  card_name: string;
  card_type: CardType;
  card_network: CardNetwork;
  card_image_path?: string | null;
  last_four?: string | null;
  color_theme?: string | null;
  status?: CardStatus;
  owner_name: string;
  ownership_type: CardOwnershipType;
  joining_fee?: string | null;
  annual_fee?: string | null;
  renewal_fee?: string | null;
  statement_day?: number | null;
  due_day?: number | null;
  outstanding_amount?: string | null;
  minimum_due_amount?: string | null;
  category?: string | null;
  notes?: string | null;
  catalogue_card_id?: string | null;
}

export type CardUpdateInput = Partial<CardCreateInput>;

export interface CardOfferCreateInput {
  title: string;
  category: string;
  description?: string | null;
  discount_percent?: string | null;
  flat_discount_amount?: string | null;
  cashback_percent?: string | null;
  max_benefit_amount?: string | null;
  min_transaction_amount?: string | null;
  usage_cap?: string | null;
  eligible_platforms?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  terms?: string | null;
  status?: CardOfferStatus;
  notes?: string | null;
  card_ids?: string[];
}

export type CardOfferUpdateInput = Partial<CardOfferCreateInput>;

export interface CardSummaryOut {
  total_cards: number;
  credit_cards: number;
  debit_cards: number;
  owner_count: number;
  active_offers: number;
  catalogue_benefits_count?: number;
  total_benefits_and_offers?: number;
  banks: string[];
  owners: string[];
}

export interface OwnerDirectoryEntry {
  owner_name: string;
  ownership_type: CardOwnershipType;
  card_count: number;
  offer_count: number;
  cards: CardDetailOut[];
}

export interface CardFinderRequest {
  category?: string | null;
  merchant?: string | null;
  amount: string;
}

export interface CardFinderResult {
  card: CardLinkedSummary;
  offer: {
    id: string;
    title: string;
    category: string;
    status: CardOfferStatus;
    discount_percent: string | null;
    flat_discount_amount: string | null;
    cashback_percent: string | null;
    max_benefit_amount: string | null;
    min_transaction_amount: string | null;
    usage_cap: string | null;
    eligible_platforms: string | null;
    valid_from: string | null;
    valid_until: string | null;
  };
  eligibility: FinderEligibility;
  expected_benefit: string | null;
  reason: string;
  description: string | null;
  terms: string | null;
  source?: "manual_offer" | "catalogue_benefit";
}

export interface CardFinderResponse {
  amount: string;
  category: string | null;
  merchant: string | null;
  results: CardFinderResult[];
}

export interface CardCatalogueReward {
  category?: string | null;
  rewardType?: string | null;
  ratePct?: number | null;
  monthlyCapRs?: number | null;
  pointValuePaisa?: number | null;
  merchants?: string[] | string | null;
}

export interface CardCataloguePerk {
  perkType: string;
}

export interface CardCatalogueOut {
  id: string;
  card_key: string;
  issuer: string;
  bank_name: string;
  card_name: string;
  card_type: CardType;
  card_network: CardNetwork;
  tier: string | null;
  availability: string | null;
  joining_fee: string | null;
  annual_fee: string | null;
  lifetime_free: boolean;
  fee_waiver_spend: string | null;
  forex_markup_pct: string | null;
  reward_rate_min_pct: string | null;
  reward_rate_max_pct: string | null;
  min_salary_rs: string | null;
  min_age_years: number | null;
  max_age_years: number | null;
  rewards_json: CardCatalogueReward[];
  perks_json: CardCataloguePerk[];
  image_path: string | null;
  source_url: string | null;
  source_provider: string;
  source_license: string | null;
  last_verified: string | null;
  synced_at: string;
}

export interface CardSyncSourceOut {
  id: string;
  provider_key: string;
  provider_name: string;
  provider_type: string;
  dataset_url: string;
  license_name: string | null;
  auth_required: boolean;
  last_success_at: string | null;
  last_failed_at: string | null;
  cards_imported: number;
  benefits_imported: number;
  last_error: string | null;
  snapshot_as_of: string | null;
}

export interface CatalogueBenefitItemOut {
  id: string;
  catalogue_card_id: string;
  bank_name: string;
  issuer: string;
  card_name: string;
  card_network: string;
  image_path: string | null;
  offer_type: string;
  category: string;
  merchant: string | null;
  rate_pct: number | null;
  monthly_cap_rs: number | null;
  point_value_paisa: number | null;
  title: string;
  exclusions: string | null;
  expiry_label: string;
  source_url: string | null;
  source_license: string | null;
  last_verified: string | null;
  is_owned: boolean;
}

// ---------------------------------------------------------------------------
// Financial Command Calendar
// ---------------------------------------------------------------------------

export type CalendarEventType =
  | "sip"
  | "emi"
  | "card_statement"
  | "card_due"
  | "fd_maturity"
  | "rd_installment"
  | "salary_income"
  | "insurance"
  | "tax"
  | "custom";

export type CalendarEventStatus =
  | "upcoming"
  | "due_today"
  | "due_soon"
  | "overdue"
  | "paid"
  | "skipped"
  | "cancelled";

export type CalendarFrequency = "once" | "weekly" | "monthly" | "quarterly" | "yearly";

export interface BankDayStatusOut {
  date: string;
  is_bank_working: boolean;
  is_trading_day: boolean;
  kind:
    | "working"
    | "sunday"
    | "second_saturday"
    | "fourth_saturday"
    | "bank_holiday"
    | "public_holiday";
  label: string;
  holiday_names: string[];
  trading_holiday_names: string[];
}

export interface CalendarEventOut {
  occurrence_key: string;
  stored_event_id: string | null;
  source_type: string | null;
  source_record_id: string | null;
  source_route: string | null;
  event_type: CalendarEventType;
  title: string;
  institution: string | null;
  description: string | null;
  event_date: string;
  amount: string | null;
  currency: string;
  is_income: boolean;
  is_investment: boolean;
  frequency: string | null;
  status: CalendarEventStatus;
  is_auto_generated: boolean;
  reminder_days_before: number[];
  notes: string | null;
  metadata: Record<string, string | number | boolean | null>;
}

export interface CalendarSummaryOut {
  horizon_days: number;
  upcoming_payments_count: number;
  overdue_count: number;
  due_today_count: number;
  total_upcoming_outflow: string;
  upcoming_sip_investments: string;
  upcoming_emis: string;
  credit_card_bills_due: string;
  upcoming_income: string;
}

export interface CalendarInsightOut {
  id: string;
  tone: "info" | "warning" | "alert" | "positive";
  message: string;
}

export interface CalendarResponseOut {
  start_date: string;
  end_date: string;
  banking_state: string;
  events: CalendarEventOut[];
  bank_days: BankDayStatusOut[];
  summary: CalendarSummaryOut;
  insights: CalendarInsightOut[];
}

export interface CalendarEventCreateInput {
  event_type: CalendarEventType;
  title: string;
  institution?: string | null;
  description?: string | null;
  event_date: string;
  amount?: string | null;
  currency?: string;
  is_income?: boolean;
  frequency?: CalendarFrequency;
  reminder_days_before?: number[] | null;
  notes?: string | null;
}

export interface CalendarPreferenceOut {
  banking_state: string;
  reminder_defaults: Record<string, number[]>;
  available_states: string[];
  updated_at: string | null;
}

export interface CalendarBadgeOut {
  attention_count: number;
  overdue_count: number;
  due_soon_count: number;
}

// ---------------------------------------------------------------------------
// Personal Money Manager
// ---------------------------------------------------------------------------

export type MMTxType = "expense" | "income" | "savings" | "transfer" | "commitment";
export type MMPaymentMethod =
  | "cash"
  | "upi"
  | "credit_card"
  | "debit_card"
  | "bank_transfer"
  | "other";
export type MMIncomeStatus = "received" | "expected";
export type MMSavingsKind =
  | "sip"
  | "direct_investment"
  | "fd"
  | "rd"
  | "emergency_fund"
  | "general"
  | "other";
export type MMCommitmentKind =
  | "none"
  | "insurance"
  | "loan_emi"
  | "card_bill_payment"
  | "tax"
  | "other";
export type MMCompanionMood =
  | "happy"
  | "encouraging"
  | "worried"
  | "sad"
  | "celebrating"
  | "thinking"
  | "sleeping";
export type MMAccessory = "none" | "glasses" | "scarf" | "crown" | "headset" | "badge";

export interface MMCategoryOut {
  id: string;
  parent_id: string | null;
  tx_type: MMTxType;
  name: string;
  slug: string;
  icon: string;
  color: string;
  is_essential: boolean;
  is_custom: boolean;
  sort_order: number;
}

export interface MMTransactionOut {
  id: string;
  tx_type: MMTxType;
  amount: string;
  currency: string;
  category_id: string | null;
  category_name: string | null;
  category_icon: string | null;
  category_color: string | null;
  is_essential: boolean;
  subcategory_id: string | null;
  subcategory_name: string | null;
  tx_date: string;
  merchant: string | null;
  payment_method: MMPaymentMethod;
  account_label: string | null;
  card_id: string | null;
  card_label: string | null;
  description: string | null;
  notes: string | null;
  has_receipt: boolean;
  receipt_filename: string | null;
  is_recurring: boolean;
  recurring_frequency: string | null;
  income_status: MMIncomeStatus | null;
  savings_kind: MMSavingsKind | null;
  commitment_kind: MMCommitmentKind | null;
  principal_component: string | null;
  interest_component: string | null;
  is_synced: boolean;
  is_excluded: boolean;
  source_module: string | null;
  source_record_id: string | null;
  sync_status: string | null;
  created_at: string;
  updated_at: string;
}

export interface MMTransactionInput {
  tx_type: MMTxType;
  amount: string;
  currency?: string;
  category_id?: string | null;
  subcategory_id?: string | null;
  tx_date: string;
  merchant?: string | null;
  payment_method?: MMPaymentMethod;
  account_label?: string | null;
  card_id?: string | null;
  description?: string | null;
  notes?: string | null;
  is_recurring?: boolean;
  recurring_frequency?: "weekly" | "monthly" | "quarterly" | "yearly" | null;
  income_status?: MMIncomeStatus | null;
  savings_kind?: MMSavingsKind | null;
  commitment_kind?: MMCommitmentKind | null;
  principal_component?: string | null;
  interest_component?: string | null;
}

export interface MMPeriodInfo {
  period_key: string;
  previous_period_key: string;
  label: string;
  cycle_mode: "calendar" | "salary";
  start_date: string;
  end_date: string;
  cycle_start_day: number;
  salary_day: number;
}

export interface MMMetricDelta {
  current: string;
  previous: string;
  delta: string;
  delta_pct: string | null;
  pct_of_income: string | null;
}

export interface MMAllocationSlice {
  key: string;
  label: string;
  bucket: string;
  planned_amount: string;
  planned_pct: string;
  actual_amount: string;
  actual_pct: string;
  difference: string;
  color: string;
  rationale?: string | null;
}

export interface MMBudgetAlertOut {
  budget_id: string;
  category_id: string | null;
  label: string;
  limit_amount: string;
  spent_amount: string;
  remaining_amount: string;
  utilization_pct: string;
  level: "ok" | "warn_50" | "warn_80" | "exceeded";
  color: string;
}

export interface MMAchievementOut {
  code: string;
  title: string;
  description: string;
  xp_reward: number;
  accessory_unlock: string | null;
  unlocked: boolean;
  unlocked_at: string | null;
}

export interface MMCompanionLogOut {
  id: string;
  mood: MMCompanionMood;
  message: string;
  trigger_key: string;
  created_at: string;
}

export interface MMCompanionStateOut {
  enabled: boolean;
  muted: boolean;
  dismissed: boolean;
  mood: MMCompanionMood;
  message: string;
  trigger_key: string;
  xp: number;
  level: number;
  xp_for_next_level: number;
  xp_progress_pct: string;
  streak_days: number;
  active_accessory: string;
  unlocked_accessories: string[];
  achievements: MMAchievementOut[];
  recent_logs: MMCompanionLogOut[];
}

export interface MMOverviewOut {
  period: MMPeriodInfo;
  explicit_opening_balance: string;
  total_income: MMMetricDelta;
  expected_income: string;
  total_expenses: MMMetricDelta;
  essential_expenses: string;
  lifestyle_expenses: string;
  total_savings: MMMetricDelta;
  financial_commitments: MMMetricDelta;
  insurance_commitments: string;
  loan_emi_commitments: string;
  loan_principal_total: string;
  loan_interest_total: string;
  tax_commitments: string;
  card_bill_payments: string;
  internal_transfers: string;
  total_cash_outflow: string;
  remaining_available_balance: MMMetricDelta;
  savings_rate_pct: MMMetricDelta;
  overall_budget_limit: string | null;
  monthly_budget_remaining: string | null;
  allocation: MMAllocationSlice[];
  budget_alerts: MMBudgetAlertOut[];
  savings_breakdown: { kind: string; amount: string }[];
  monthly_trend: {
    period_key: string;
    label: string;
    income: number;
    expenses: number;
    savings: number;
    commitments: number;
  }[];
  goals_preview: {
    id: string;
    name: string;
    goal_type: string;
    current_amount: string;
    target_amount: string;
    pct: string;
  }[];
  recent_transactions: MMTransactionOut[];
  companion: MMCompanionStateOut;
  synced_count: number;
  transaction_count: number;
}

export interface MMCategoryExpenseOut {
  category_id: string | null;
  category_name: string;
  icon: string;
  color: string;
  is_essential: boolean;
  total_amount: string;
  pct_of_expenses: string;
  tx_count: number;
  budget_limit: string | null;
  budget_remaining: string | null;
  budget_utilization_pct: string | null;
  previous_amount: string;
  mom_delta: string;
  mom_delta_pct: string | null;
}

export interface MMExpenseAnalyticsOut {
  period: MMPeriodInfo;
  total_expenses: string;
  previous_total_expenses: string;
  mom_delta: string;
  mom_delta_pct: string | null;
  daily_average: string;
  tx_count: number;
  categories: MMCategoryExpenseOut[];
  daily_trend: { date: string; label: string; amount: number }[];
  weekly_trend: { week: string; amount: number }[];
  monthly_trend: {
    period_key: string;
    label: string;
    income: number;
    expenses: number;
    savings: number;
    commitments: number;
  }[];
  merchant_breakdown: { merchant: string; amount: string; count: number; pct: string }[];
  payment_method_breakdown: { method: string; amount: string; count: number; pct: string }[];
  highest_transactions: MMTransactionOut[];
  frequent_expenses: { merchant: string; count: number; total: string; average: string }[];
  budget_vs_actual: MMBudgetAlertOut[];
  insights: string[];
}

export interface MMBudgetListOut {
  period: MMPeriodInfo;
  overall: MMBudgetAlertOut | null;
  categories: MMBudgetAlertOut[];
}

export interface MMAllocationItemIn {
  key: string;
  label: string;
  bucket:
    | "essential"
    | "lifestyle"
    | "savings"
    | "emergency"
    | "fd_rd"
    | "insurance"
    | "loan"
    | "goals"
    | "custom";
  planned_pct: string;
  planned_amount: string;
  is_custom: boolean;
  rationale?: string | null;
}

export interface MMAllocationPlanOut {
  period: MMPeriodInfo;
  monthly_income: string;
  is_saved: boolean;
  total_allocated_pct: string;
  total_allocated_amount: string;
  unallocated_pct: string;
  unallocated_amount: string;
  items: MMAllocationSlice[];
  recommended_items: MMAllocationItemIn[];
  recommendation_notes: string[];
  explicit_opening_balance: string;
}

export interface MMPreferenceOut {
  cycle_mode: "calendar" | "salary";
  salary_day: number;
  cycle_start_day: number;
  emergency_target_months: number;
  emergency_manual_target: string | null;
  companion_enabled: boolean;
  companion_muted: boolean;
  companion_accessory: string;
  companion_dismissed_until: string | null;
}

export interface MMSyncResultOut {
  period_key: string;
  created: number;
  updated: number;
  skipped: number;
  by_module: Record<string, number>;
}

export interface MMGoalsOverviewOut {
  period: MMPeriodInfo;
  emergency_fund: {
    target_months: number;
    monthly_essential_baseline: string;
    manual_target: string | null;
    target_amount: string;
    current_balance: string;
    remaining_amount: string;
    completion_pct: string;
    months_covered: string | null;
  };
  savings_breakdown: { kind: string; amount: string }[];
  total_saved_this_period: string;
  goals: {
    id: string;
    name: string;
    goal_type: string;
    target_amount: string;
    current_amount: string;
    remaining_amount: string;
    monthly_contribution: string;
    target_date: string;
    status: string;
    pct: string;
  }[];
}

export interface MMReportOut {
  period: MMPeriodInfo;
  available_periods: { period_key: string; label: string }[];
  summary_text: string;
  explicit_opening_balance: string;
  total_income: string;
  expected_income: string;
  total_expenses: string;
  total_savings: string;
  financial_commitments: string;
  card_bill_payments: string;
  internal_transfers: string;
  remaining_available_balance: string;
  savings_rate_pct: string;
  highest_category: { name: string; amount: string; pct: string } | null;
  biggest_transaction: MMTransactionOut | null;
  budget_adherence: MMBudgetAlertOut[];
  previous_comparison: {
    previous_label: string;
    income_delta: string;
    expenses_delta: string;
    savings_delta: string;
    commitments_delta: string;
  };
  categories: MMCategoryExpenseOut[];
  no_carry_forward_note: string;
}
