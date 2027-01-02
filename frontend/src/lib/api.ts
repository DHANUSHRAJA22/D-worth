// Browser API client. Authentication uses HttpOnly session cookies
// (credentials: "include") plus the readable CSRF double-submit cookie sent as
// the X-CSRF-Token header. Tokens are never stored in localStorage or
// sessionStorage.

import type {
  AccountOut,
  AccountType,
  Alert,
  AlertInput,
  ApiErrorEnvelope,
  CapitalGainsReport,
  CashFlowResponse,
  DataProviderOut,
  EsopGrantCreate,
  EsopGrantOut,
  EsopGrantUpdate,
  EsopPinnedWidget,
  FieldErrorDetail,
  FinancialGoal,
  GoalProgress,
  HealthOut,
  LiabilityCreate,
  LiabilityOut,
  LiabilitySummary,
  LiabilityUpdate,
  LoginResponse,
  ManualValuationOut,
  MarketCandidateOut,
  MarketCode,
  MarketRefreshOut,
  MarketStatusOut,
  NetWorthOut,
  PortfolioOut,
  PricePreviewOut,
  ProviderAccountLinkOut,
  QuickAddHoldingResultOut,
  RecurringExecutionOut,
  RecurringRuleCreate,
  RecurringRuleOut,
  RecurringRuleUpdate,
  RecurringSummary,
  RunDueResponse,
  SupersedeTransactionInput,
  SyncRunOut,
  TaxReport,
  TransactionOut,
  TwrResponse,
  UserOut,
  ValuationHistoryOut,
  ValuationOut,
  XirrResponse,
} from "@/lib/types";
import { percentToDecimalFraction } from "@/lib/format";

export const API_BASE = "/api/v1";
export const CSRF_COOKIE_NAME = "dworth_csrf";
export const CSRF_HEADER_NAME = "X-CSRF-Token";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: FieldErrorDetail[];

  constructor(
    status: number,
    code: string,
    message: string,
    details: FieldErrorDetail[] = [],
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

type HttpMethod = "GET" | "POST" | "PATCH" | "PUT" | "DELETE";

interface RequestOptions {
  method?: HttpMethod;
  body?: unknown;
  signal?: AbortSignal;
  skipCsrf?: boolean;
}

// In-memory only (never persisted); used when the CSRF cookie is temporarily
// unreadable but a token was just returned by the API.
let memoryCsrfToken: string | null = null;

export function clearCsrfToken(): void {
  memoryCsrfToken = null;
}

export function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${CSRF_COOKIE_NAME}=`;
  for (const part of document.cookie.split(";")) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return null;
}

async function parseError(response: Response): Promise<ApiError> {
  let code = `http_${response.status}`;
  let message = response.statusText || "Request failed";
  let details: FieldErrorDetail[] = [];
  try {
    const payload = (await response.json()) as ApiErrorEnvelope;
    if (payload && typeof payload === "object" && payload.error) {
      if (typeof payload.error.code === "string") code = payload.error.code;
      if (typeof payload.error.message === "string") message = payload.error.message;
      if (Array.isArray(payload.error.details)) details = payload.error.details;
    }
  } catch {
    // Non-JSON error body: keep the status-based fallback message.
  }
  if (response.status === 401) {
    code = code === "http_401" ? "unauthenticated" : code;
    message = message || "Authentication required";
  }
  return new ApiError(response.status, code, message, details);
}

export async function getCsrfToken(): Promise<string> {
  const fromCookie = readCsrfCookie();
  if (fromCookie) return fromCookie;
  if (memoryCsrfToken) return memoryCsrfToken;
  const response = await fetch(`${API_BASE}/auth/csrf`, {
    method: "GET",
    credentials: "include",
    cache: "no-store",
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw await parseError(response);
  }
  const data = (await response.json()) as { csrf_token: string };
  memoryCsrfToken = data.csrf_token;
  return data.csrf_token;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const method = options.method ?? "GET";
  const headers: Record<string, string> = { Accept: "application/json" };
  let body: BodyInit | undefined;

  if (options.body !== undefined) {
    if (options.body instanceof FormData) {
      body = options.body;
    } else {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(options.body);
    }
  }

  const mutating = method !== "GET";
  if (mutating && !options.skipCsrf) {
    headers[CSRF_HEADER_NAME] = await getCsrfToken();
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body,
      credentials: "include",
      cache: "no-store",
      signal: options.signal,
    });
  } catch (cause) {
    throw new ApiError(
      0,
      "network_error",
      "Cannot reach the server. Check your connection and try again.",
    );
  }

  if (!response.ok) {
    throw await parseError(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

function buildQuery(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") {
      search.set(key, value);
    }
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

// --- Auth -------------------------------------------------------------------

/**
 * Sign in with an email address or username. The backend request field is
 * still named `email` and accepts either identifier.
 */
export async function login(identifier: string, password: string): Promise<LoginResponse> {
  const data = await apiRequest<LoginResponse>("/auth/login", {
    method: "POST",
    body: { email: identifier, password },
    skipCsrf: true,
  });
  memoryCsrfToken = data.csrf_token;
  return data;
}

export async function logout(): Promise<void> {
  try {
    await apiRequest<{ message: string }>("/auth/logout", { method: "POST" });
  } finally {
    clearCsrfToken();
  }
}

export function getMe(signal?: AbortSignal): Promise<UserOut> {
  return apiRequest<UserOut>("/auth/me", { signal });
}

export function getHealth(signal?: AbortSignal): Promise<HealthOut> {
  return apiRequest<HealthOut>("/health", { signal });
}

// --- Portfolio & accounts ---------------------------------------------------

export function listPortfolios(signal?: AbortSignal): Promise<PortfolioOut[]> {
  return apiRequest<PortfolioOut[]>("/portfolios", { signal });
}

export function createPortfolio(input: {
  name: string;
  base_currency?: string;
  is_default?: boolean;
}): Promise<PortfolioOut> {
  return apiRequest<PortfolioOut>("/portfolios", { method: "POST", body: input });
}

export function listAccounts(signal?: AbortSignal): Promise<AccountOut[]> {
  return apiRequest<AccountOut[]>("/accounts", { signal });
}

export function createAccount(input: {
  portfolio_id: string;
  account_type: AccountType;
  label: string;
  institution_name?: string | null;
  currency: string;
  entry_mode: "automatic" | "manual";
}): Promise<AccountOut> {
  return apiRequest<AccountOut>("/accounts", { method: "POST", body: input });
}

export function listProviders(signal?: AbortSignal): Promise<DataProviderOut[]> {
  return apiRequest<DataProviderOut[]>("/providers", { signal });
}

export function listProviderAccountLinks(signal?: AbortSignal): Promise<ProviderAccountLinkOut[]> {
  return apiRequest<ProviderAccountLinkOut[]>("/provider-account-links", { signal });
}

export function createProviderAccountLink(input: {
  provider_code: string;
  account_id: string;
  external_account_ref: string;
}): Promise<ProviderAccountLinkOut> {
  return apiRequest<ProviderAccountLinkOut>("/provider-account-links", {
    method: "POST",
    body: input,
  });
}

export function disableProviderAccountLink(linkId: string): Promise<ProviderAccountLinkOut> {
  return apiRequest<ProviderAccountLinkOut>(
    `/provider-account-links/${encodeURIComponent(linkId)}/disable`,
    { method: "POST" },
  );
}

// --- Manual valuations ------------------------------------------------------

export function listManualValuations(params?: {
  accountId?: string;
  status?: "active" | "superseded" | "all";
  signal?: AbortSignal;
}): Promise<ManualValuationOut[]> {
  const query = buildQuery({
    account_id: params?.accountId,
    status: params?.status ?? "all",
  });
  return apiRequest<ManualValuationOut[]>(`/manual-valuations${query}`, {
    signal: params?.signal,
  });
}

export function createManualValuation(input: {
  account_id: string;
  valuation_date: string;
  value_amount: string;
  currency: string;
  note?: string | null;
}): Promise<ManualValuationOut> {
  return apiRequest<ManualValuationOut>("/manual-valuations", {
    method: "POST",
    body: input,
  });
}

export function supersedeManualValuation(
  valuationId: string,
  input: {
    valuation_date: string;
    value_amount: string;
    currency: string;
    note?: string | null;
  },
): Promise<ManualValuationOut> {
  return apiRequest<ManualValuationOut>(
    `/manual-valuations/${encodeURIComponent(valuationId)}/supersede`,
    { method: "POST", body: input },
  );
}

// --- Sync & valuation -------------------------------------------------------

export function listSyncRuns(signal?: AbortSignal): Promise<SyncRunOut[]> {
  return apiRequest<SyncRunOut[]>("/sync-runs", { signal });
}

export function triggerSyncRun(input: {
  provider_code: string;
  scope: string;
}): Promise<SyncRunOut> {
  return apiRequest<SyncRunOut>("/sync-runs", { method: "POST", body: input });
}

export function getValuation(params?: {
  valuationDate?: string;
  portfolioId?: string;
  signal?: AbortSignal;
}): Promise<ValuationOut> {
  const query = buildQuery({
    valuation_date: params?.valuationDate,
    portfolio_id: params?.portfolioId,
  });
  return apiRequest<ValuationOut>(`/valuation${query}`, { signal: params?.signal });
}

export function getValuationHistory(params?: {
  fromDate?: string;
  toDate?: string;
  portfolioId?: string;
  signal?: AbortSignal;
}): Promise<ValuationHistoryOut> {
  const query = buildQuery({
    from_date: params?.fromDate,
    to_date: params?.toDate,
    portfolio_id: params?.portfolioId,
  });
  return apiRequest<ValuationHistoryOut>(`/valuation/history${query}`, {
    signal: params?.signal,
  });
}

/** Server-computed net worth (assets, liabilities, true net worth) as of a date. */
export function getNetWorth(params?: {
  asOf?: string;
  signal?: AbortSignal;
}): Promise<NetWorthOut> {
  const query = buildQuery({ as_of: params?.asOf });
  return apiRequest<NetWorthOut>(`/net-worth${query}`, { signal: params?.signal });
}

// --- Manual trades & dividends (D-021) --------------------------------------

export function listTransactions(params?: {
  accountId?: string;
  status?: "posted" | "superseded" | "all";
  signal?: AbortSignal;
}): Promise<TransactionOut[]> {
  const query = buildQuery({
    account_id: params?.accountId,
    status: params?.status ?? "all",
  });
  return apiRequest<TransactionOut[]>(`/transactions${query}`, { signal: params?.signal });
}

export function createManualTransaction(input: {
  account_id: string;
  symbol: string;
  instrument_name?: string;
  asset_class: string;
  exchange?: string;
  transaction_type: "buy" | "sell" | "dividend" | "interest" | "bonus" | "transfer_in" | "transfer_out";
  trade_date: string;
  quantity?: string;
  unit_price?: string;
  gross_amount?: string;
  fees_amount?: string;
  taxes_amount?: string;
  currency: string;
}): Promise<TransactionOut> {
  return apiRequest<TransactionOut>("/transactions/manual", {
    method: "POST",
    body: input,
  });
}

/** Correction path (D-021): supersedes a posted, user-entered transaction. */
export function supersedeTransaction(
  transactionId: string,
  input: SupersedeTransactionInput,
): Promise<TransactionOut> {
  return apiRequest<TransactionOut>(
    `/transactions/${encodeURIComponent(transactionId)}/supersede`,
    { method: "POST", body: input },
  );
}

// --- Market data stack (D-023 / D-024) ---------------------------------------

export function searchMarket(params: {
  q: string;
  market?: MarketCode;
  limit?: number;
  signal?: AbortSignal;
}): Promise<MarketCandidateOut[]> {
  const query = buildQuery({
    q: params.q,
    market: params.market,
    limit: params.limit !== undefined ? String(params.limit) : undefined,
  });
  return apiRequest<MarketCandidateOut[]>(`/market/search${query}`, {
    signal: params.signal,
  });
}

export function previewPrice(input: {
  provider_code: string;
  exchange: string;
  symbol: string;
  asset_class: string;
  currency: string;
  purchase_date: string;
  quantity?: string;
  provider_id?: string;  // Provider-specific ID (e.g. CoinGecko ID)
}): Promise<PricePreviewOut> {
  return apiRequest<PricePreviewOut>("/market/price-preview", {
    method: "POST",
    body: input,
  });
}

export function quickAddHolding(input: {
  provider_code: string;
  exchange: string;
  symbol: string;
  asset_class: string;
  currency: string;
  quantity: string;
  purchase_date: string;
  unit_price?: string;
  fees_amount?: string;
  taxes_amount?: string;
  portfolio_id?: string;
  account_id?: string;
  provider_id?: string;  // Provider-specific ID (e.g. CoinGecko ID)
}): Promise<QuickAddHoldingResultOut> {
  return apiRequest<QuickAddHoldingResultOut>("/holdings/quick-add", {
    method: "POST",
    body: input,
  });
}

export function refreshMarket(signal?: AbortSignal): Promise<MarketRefreshOut> {
  return apiRequest<MarketRefreshOut>("/market/refresh", { method: "POST", signal });
}

export function getMarketStatus(signal?: AbortSignal): Promise<MarketStatusOut> {
  return apiRequest<MarketStatusOut>("/market/status", { signal });
}

// --- Analytics --------------------------------------------------------------

export function postXirr(flows: Array<{ date: string; amount: string }>): Promise<XirrResponse> {
  return apiRequest<XirrResponse>("/analytics/xirr", {
    method: "POST",
    body: { flows: flows.map((f) => ({ flow_date: f.date, amount: f.amount })) },
  });
}

/**
 * TWR expects decimal-fraction sub-period returns (e.g. "0.125" for 12.5%).
 * Users enter percentages; convert with exact string shifting, never floats.
 */
export async function postTwr(
  returns: Array<{ period: string; return_pct: string }>,
): Promise<TwrResponse> {
  const subPeriodReturns = returns.map((r) => {
    const fraction = percentToDecimalFraction(r.return_pct);
    if (fraction === null) {
      throw new Error(
        `Return for "${r.period || "period"}" must be a percentage like 12.5 or -4.2.`,
      );
    }
    return fraction;
  });
  return apiRequest<TwrResponse>("/analytics/twr", {
    method: "POST",
    body: { sub_period_returns: subPeriodReturns },
  });
}

export function getCashFlow(params?: {
  fromDate?: string;
  toDate?: string;
  portfolioId?: string;
  groupBy?: "daily" | "weekly" | "monthly" | "quarterly" | "annual";
  signal?: AbortSignal;
}): Promise<CashFlowResponse> {
  const query = buildQuery({
    from_date: params?.fromDate,
    to_date: params?.toDate,
    portfolio_id: params?.portfolioId,
    group_by: params?.groupBy,
  });
  return apiRequest<CashFlowResponse>(`/analytics/cash-flow${query}`, {
    signal: params?.signal,
  });
}

export function getAnalyticsSummary(params?: {
  portfolioId?: string;
  fromDate?: string;
  toDate?: string;
  signal?: AbortSignal;
}): Promise<{
  total_inr: string;
  invested_inr: string;
  unrealized_pnl_inr: string;
  realized_pnl_inr: string;
  dividends_inr: string;
  total_return_inr: string;
  xirr: string | null;
  xirr_percent: string | null;
  twr: string | null;
  twr_percent: string | null;
  volatility_pct: string | null;
  max_drawdown_pct: string | null;
  sharpe_ratio: string | null;
  concentration_pct: string | null;
  herfindahl: string | null;
  generated_at: string;
  warnings: string[];
}> {
  const query = buildQuery({
    portfolio_id: params?.portfolioId,
    from_date: params?.fromDate,
    to_date: params?.toDate,
  });
  return apiRequest(`/analytics/summary${query}`, { signal: params?.signal });
}

// --- Recurring engine -------------------------------------------------------

export function listRecurringRules(signal?: AbortSignal): Promise<RecurringRuleOut[]> {
  return apiRequest<RecurringRuleOut[]>("/recurring", { signal });
}

export function createRecurringRule(input: RecurringRuleCreate): Promise<RecurringRuleOut> {
  return apiRequest<RecurringRuleOut>("/recurring", { method: "POST", body: input });
}

export function updateRecurringRule(
  ruleId: string,
  input: RecurringRuleUpdate,
): Promise<RecurringRuleOut> {
  return apiRequest<RecurringRuleOut>(`/recurring/${encodeURIComponent(ruleId)}`, {
    method: "PATCH",
    body: input,
  });
}

export function runDueRecurring(signal?: AbortSignal): Promise<RunDueResponse> {
  return apiRequest<RunDueResponse>("/recurring/run-due", { method: "POST", signal });
}

/** Server-computed recurring commitment totals, grouped by currency. */
export function getRecurringSummary(signal?: AbortSignal): Promise<RecurringSummary> {
  return apiRequest<RecurringSummary>("/recurring/summary", { signal });
}

/** Execution history; omit ruleId to list executions across all rules. */
export function listRecurringExecutions(
  ruleId?: string,
  signal?: AbortSignal,
): Promise<RecurringExecutionOut[]> {
  const query = buildQuery({ rule_id: ruleId });
  return apiRequest<RecurringExecutionOut[]>(`/recurring/executions${query}`, { signal });
}

// --- ESOP -------------------------------------------------------------------

export function listEsopGrants(signal?: AbortSignal): Promise<EsopGrantOut[]> {
  return apiRequest<EsopGrantOut[]>("/esop", { signal });
}

export function createEsopGrant(input: EsopGrantCreate): Promise<EsopGrantOut> {
  return apiRequest<EsopGrantOut>("/esop", { method: "POST", body: input });
}

export function updateEsopGrant(
  grantId: string,
  input: EsopGrantUpdate,
): Promise<EsopGrantOut> {
  return apiRequest<EsopGrantOut>(`/esop/${encodeURIComponent(grantId)}`, {
    method: "PATCH",
    body: input,
  });
}

export function deleteEsopGrant(grantId: string): Promise<void> {
  return apiRequest<void>(`/esop/${encodeURIComponent(grantId)}`, { method: "DELETE" });
}

export function getEsopPinnedWidget(params?: {
  symbol?: string;
  signal?: AbortSignal;
}): Promise<EsopPinnedWidget> {
  const query = buildQuery({ symbol: params?.symbol });
  return apiRequest<EsopPinnedWidget>(`/esop/pinned-widget${query}`, {
    signal: params?.signal,
  });
}

// --- Liabilities ------------------------------------------------------------

export function listLiabilities(signal?: AbortSignal): Promise<LiabilityOut[]> {
  return apiRequest<LiabilityOut[]>("/liabilities", { signal });
}

export function createLiability(input: LiabilityCreate): Promise<LiabilityOut> {
  return apiRequest<LiabilityOut>("/liabilities", { method: "POST", body: input });
}

export function updateLiability(
  liabilityId: string,
  input: LiabilityUpdate,
): Promise<LiabilityOut> {
  return apiRequest<LiabilityOut>(`/liabilities/${encodeURIComponent(liabilityId)}`, {
    method: "PATCH",
    body: input,
  });
}

export function getLiabilitySummary(params?: {
  asOf?: string;
  signal?: AbortSignal;
}): Promise<LiabilitySummary> {
  const query = buildQuery({ as_of: params?.asOf });
  return apiRequest<LiabilitySummary>(`/liabilities/summary${query}`, {
    signal: params?.signal,
  });
}

// --- Tax reporting ----------------------------------------------------------

export function getTaxReport(params?: {
  financialYear?: string;
  portfolioId?: string;
  signal?: AbortSignal;
}): Promise<TaxReport> {
  const query = buildQuery({
    financial_year: params?.financialYear,
    portfolio_id: params?.portfolioId,
  });
  return apiRequest<TaxReport>(`/tax/report${query}`, { signal: params?.signal });
}

export function getCapitalGainsReport(params?: {
  financialYear?: string;
  portfolioId?: string;
  signal?: AbortSignal;
}): Promise<CapitalGainsReport> {
  const query = buildQuery({
    financial_year: params?.financialYear,
    portfolio_id: params?.portfolioId,
  });
  return apiRequest<CapitalGainsReport>(`/tax/capital-gains${query}`, {
    signal: params?.signal,
  });
}

// --- Goals ------------------------------------------------------------------

export function createGoal(goal: {
  name: string;
  goal_type: string;
  target_amount: string;
  target_date: string;
  currency?: string;
}): Promise<FinancialGoal> {
  return apiRequest<FinancialGoal>("/goals", { method: "POST", body: goal });
}

export function listGoals(signal?: AbortSignal): Promise<FinancialGoal[]> {
  return apiRequest<FinancialGoal[]>("/goals", { signal });
}

export function updateGoalProgress(
  goalId: string,
  amount: string,
  notes?: string | null,
): Promise<GoalProgress> {
  return apiRequest<GoalProgress>(
    `/goals/${encodeURIComponent(goalId)}/progress`,
    { method: "POST", body: { amount, notes: notes ?? null } },
  );
}

// --- Alerts -----------------------------------------------------------------

export function listAlerts(signal?: AbortSignal): Promise<Alert[]> {
  return apiRequest<Alert[]>("/alerts", { signal });
}

export function createAlert(alert: AlertInput): Promise<Alert> {
  return apiRequest<Alert>("/alerts", { method: "POST", body: alert });
}

// --- Exports ----------------------------------------------------------------

export type ExportFormat = "csv" | "excel" | "pdf";

export interface ExportReportResult {
  download_url: string;
  file_name: string;
  format: ExportFormat;
  status: "pending" | "ready" | "failed" | string;
  generated_at: string | null;
}

export function exportReport(params: {
  report:
    | "portfolio-overview"
    | "holdings"
    | "transactions"
    | "pnl"
    | "xirr-twr"
    | "dividends"
    | "allocation"
    | "benchmark"
    | "tax";
  format: ExportFormat;
  fromDate?: string;
  toDate?: string;
  portfolioId?: string;
}): Promise<ExportReportResult> {
  return apiRequest<ExportReportResult>("/reports/export", {
    method: "POST",
    body: {
      report: params.report,
      format: params.format,
      from_date: params.fromDate,
      to_date: params.toDate,
      portfolio_id: params.portfolioId,
    },
  });
}

// --- Broker portfolio imports (CSV / XLSX) ----------------------------------

export function previewCsvImport(input: {
  csv_text: string;
  source_format?: string;
}): Promise<import("@/lib/types").ImportPreviewOut> {
  return apiRequest<import("@/lib/types").ImportPreviewOut>("/imports/preview", {
    method: "POST",
    body: input,
  });
}

export function commitCsvImport(input: {
  csv_text: string;
  source_format?: string;
}): Promise<import("@/lib/types").ImportCommitOut> {
  return apiRequest<import("@/lib/types").ImportCommitOut>("/imports/commit", {
    method: "POST",
    body: input,
  });
}

export function previewImportFile(input: {
  file: File;
  source_format?: string;
  password?: string;
}): Promise<import("@/lib/types").ImportPreviewOut> {
  const form = new FormData();
  form.append("file", input.file);
  if (input.source_format) form.append("source_format", input.source_format);
  if (input.password) form.append("password", input.password);
  return apiRequest<import("@/lib/types").ImportPreviewOut>("/imports/preview-file", {
    method: "POST",
    body: form,
  });
}

export function commitImportFile(input: {
  file: File;
  source_format?: string;
  password?: string;
}): Promise<import("@/lib/types").ImportCommitOut> {
  const form = new FormData();
  form.append("file", input.file);
  if (input.source_format) form.append("source_format", input.source_format);
  if (input.password) form.append("password", input.password);
  return apiRequest<import("@/lib/types").ImportCommitOut>("/imports/commit-file", {
    method: "POST",
    body: form,
  });
}

// ---------------------------------------------------------------------------
// Card Catcher
// ---------------------------------------------------------------------------

export function getCardSummary(): Promise<import("@/lib/types").CardSummaryOut> {
  return apiRequest<import("@/lib/types").CardSummaryOut>("/cards/summary");
}

export function listCards(params?: {
  search?: string;
  card_type?: string;
  bank_name?: string;
  card_network?: string;
  owner_name?: string;
  ownership_type?: string;
  status?: string;
  sort?: string;
}): Promise<import("@/lib/types").CardOut[]> {
  const qs = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v) qs.set(k, v);
    }
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<import("@/lib/types").CardOut[]>(`/cards${suffix}`);
}

export function getCardDetail(cardId: string): Promise<import("@/lib/types").CardDetailOut> {
  return apiRequest<import("@/lib/types").CardDetailOut>(`/cards/${cardId}`);
}

export function createCard(
  input: import("@/lib/types").CardCreateInput,
): Promise<import("@/lib/types").CardOut> {
  return apiRequest<import("@/lib/types").CardOut>("/cards", {
    method: "POST",
    body: input,
  });
}

export function updateCard(
  cardId: string,
  input: import("@/lib/types").CardUpdateInput,
): Promise<import("@/lib/types").CardOut> {
  return apiRequest<import("@/lib/types").CardOut>(`/cards/${cardId}`, {
    method: "PATCH",
    body: input,
  });
}

export function deleteCard(cardId: string): Promise<void> {
  return apiRequest<void>(`/cards/${cardId}`, { method: "DELETE" });
}

export function listCardOwners(params?: {
  ownership_type?: string;
  search?: string;
}): Promise<import("@/lib/types").OwnerDirectoryEntry[]> {
  const qs = new URLSearchParams();
  if (params?.ownership_type) qs.set("ownership_type", params.ownership_type);
  if (params?.search) qs.set("search", params.search);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<import("@/lib/types").OwnerDirectoryEntry[]>(`/cards/owners${suffix}`);
}

export function loadSampleCards(): Promise<{
  cards_created: number;
  offers_created: number;
  message: string;
}> {
  return apiRequest("/cards/sample", { method: "POST" });
}

export function findBestCards(
  input: import("@/lib/types").CardFinderRequest,
): Promise<import("@/lib/types").CardFinderResponse> {
  return apiRequest<import("@/lib/types").CardFinderResponse>("/cards/finder", {
    method: "POST",
    body: input,
  });
}

export function listCardOffers(params?: {
  search?: string;
  category?: string;
  status?: string;
  card_id?: string;
}): Promise<import("@/lib/types").CardOfferOut[]> {
  const qs = new URLSearchParams();
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v) qs.set(k, v);
    }
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<import("@/lib/types").CardOfferOut[]>(`/card-offers${suffix}`);
}

export function createCardOffer(
  input: import("@/lib/types").CardOfferCreateInput,
): Promise<import("@/lib/types").CardOfferOut> {
  return apiRequest<import("@/lib/types").CardOfferOut>("/card-offers", {
    method: "POST",
    body: input,
  });
}

export function updateCardOffer(
  offerId: string,
  input: import("@/lib/types").CardOfferUpdateInput,
): Promise<import("@/lib/types").CardOfferOut> {
  return apiRequest<import("@/lib/types").CardOfferOut>(`/card-offers/${offerId}`, {
    method: "PATCH",
    body: input,
  });
}

export function deleteCardOffer(offerId: string): Promise<void> {
  return apiRequest<void>(`/card-offers/${offerId}`, { method: "DELETE" });
}

export function searchCardCatalogue(params: {
  q?: string;
  issuer?: string;
  network?: string;
  limit?: number;
}): Promise<import("@/lib/types").CardCatalogueOut[]> {
  const qs = new URLSearchParams();
  if (params.q) qs.set("q", params.q);
  if (params.issuer) qs.set("issuer", params.issuer);
  if (params.network) qs.set("network", params.network);
  if (params.limit) qs.set("limit", String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<import("@/lib/types").CardCatalogueOut[]>(
    `/cards/catalogue/search${suffix}`,
  );
}

export function listCatalogueSources(): Promise<import("@/lib/types").CardSyncSourceOut[]> {
  return apiRequest<import("@/lib/types").CardSyncSourceOut[]>("/cards/catalogue/sources");
}

export function syncCardCatalogue(): Promise<{
  provider: string;
  cards_upserted: number;
  benefits_count: number;
  snapshot_as_of: string | null;
  source_url: string;
  license: string;
}> {
  return apiRequest("/cards/catalogue/sync", { method: "POST" });
}

export function listCatalogueBenefits(params?: {
  q?: string;
  category?: string;
  owned_only?: boolean;
  limit?: number;
}): Promise<import("@/lib/types").CatalogueBenefitItemOut[]> {
  const qs = new URLSearchParams();
  if (params?.q) qs.set("q", params.q);
  if (params?.category) qs.set("category", params.category);
  if (params?.owned_only) qs.set("owned_only", "true");
  if (params?.limit) qs.set("limit", String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<import("@/lib/types").CatalogueBenefitItemOut[]>(
    `/cards/catalogue/benefits${suffix}`,
  );
}

// ---------------------------------------------------------------------------
// Financial Command Calendar
// ---------------------------------------------------------------------------

export function getCalendarView(params: {
  start_date: string;
  end_date: string;
  horizon_days?: number;
  event_types?: string[];
  statuses?: string[];
  search?: string;
  institution?: string;
  min_amount?: string;
  max_amount?: string;
}): Promise<import("@/lib/types").CalendarResponseOut> {
  const qs = new URLSearchParams({
    start_date: params.start_date,
    end_date: params.end_date,
  });
  if (params.horizon_days) qs.set("horizon_days", String(params.horizon_days));
  if (params.event_types?.length) qs.set("event_types", params.event_types.join(","));
  if (params.statuses?.length) qs.set("statuses", params.statuses.join(","));
  if (params.search) qs.set("search", params.search);
  if (params.institution) qs.set("institution", params.institution);
  if (params.min_amount) qs.set("min_amount", params.min_amount);
  if (params.max_amount) qs.set("max_amount", params.max_amount);
  return apiRequest<import("@/lib/types").CalendarResponseOut>(`/calendar?${qs.toString()}`);
}

export function getCalendarBadge(): Promise<import("@/lib/types").CalendarBadgeOut> {
  return apiRequest<import("@/lib/types").CalendarBadgeOut>("/calendar/badge");
}

export function createCalendarEvent(
  input: import("@/lib/types").CalendarEventCreateInput,
): Promise<import("@/lib/types").CalendarEventOut> {
  return apiRequest<import("@/lib/types").CalendarEventOut>("/calendar/events", {
    method: "POST",
    body: input,
  });
}

export function deleteCalendarEvent(eventId: string): Promise<void> {
  return apiRequest<void>(`/calendar/events/${eventId}`, { method: "DELETE" });
}

export function updateOccurrenceStatus(input: {
  source_type: string | null;
  source_record_id: string | null;
  event_type: import("@/lib/types").CalendarEventType;
  title: string;
  institution: string | null;
  event_date: string;
  amount: string | null;
  currency?: string;
  is_income?: boolean;
  status: "paid" | "skipped" | "cancelled" | "upcoming";
  notes?: string | null;
}): Promise<import("@/lib/types").CalendarEventOut> {
  return apiRequest<import("@/lib/types").CalendarEventOut>("/calendar/occurrences/status", {
    method: "POST",
    body: input,
  });
}

export function getCalendarPreferences(): Promise<import("@/lib/types").CalendarPreferenceOut> {
  return apiRequest<import("@/lib/types").CalendarPreferenceOut>("/calendar/preferences");
}

export function updateCalendarPreferences(input: {
  banking_state?: string;
  reminder_defaults?: Record<string, number[]>;
}): Promise<import("@/lib/types").CalendarPreferenceOut> {
  return apiRequest<import("@/lib/types").CalendarPreferenceOut>("/calendar/preferences", {
    method: "PATCH",
    body: input,
  });
}
