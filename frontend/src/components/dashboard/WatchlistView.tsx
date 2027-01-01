"use client";

import { useCallback, useState } from "react";

import { ErrorState, StatusPill } from "@/components/ui/States";
import { createAlert, listAlerts } from "@/lib/api";
import { useApiResource } from "@/lib/hooks";
import type { AlertInput } from "@/lib/types";

type AlertStatusFilter = "all" | "active" | "triggered" | "disabled";

/** Watchlists & alerts: alert creation, watchlist table and in-app notifications.
 * All data comes from the backend alerts API; notifications are in-app only. */
export function WatchlistView() {
  const [statusFilter, setStatusFilter] = useState<AlertStatusFilter>("all");
  const [formOpen, setFormOpen] = useState(false);
  const [creating, setCreating] = useState(false);

  // Draft creation form (local state only; never persisted client-side).
  const [draft, setDraft] = useState<AlertInput>({
    instrument_id: null,
    symbol: "",
    instrument_name: null,
    alert_type: "price_above",
    threshold: "",
    threshold_currency: null,
  });

  const fetchAlerts = useCallback(
    (signal: AbortSignal) => listAlerts(signal),
    [],
  );

  const result = useApiResource(fetchAlerts, []);

  const alerts = result.data ?? [];
  const visible = alerts.filter(
    (alert) => statusFilter === "all" || alert.status === statusFilter,
  );
  const notifications = alerts.filter((a) => a.status === "triggered");

  const ALERT_TYPE_OPTIONS: Array<{ value: AlertInput["alert_type"]; label: string }> = [
    { value: "price_above", label: "Price above" },
    { value: "price_below", label: "Price below" },
    { value: "price_change_pct", label: "Price change %" },
  ];

  const setDraftField = useCallback(
    (field: keyof AlertInput, value: string | null) => {
      setDraft((current) => ({ ...current, [field]: value }));
    },
    [],
  );

  function handleCreateAlert() {
    if (!draft.symbol && !draft.instrument_id) return;
    if (!draft.threshold || draft.threshold === "") return;
    setCreating(true);
    createAlert(draft)
      .then(() => {
        setCreating(false);
        setFormOpen(false);
        setDraft({
          instrument_id: null,
          symbol: "",
          instrument_name: null,
          alert_type: "price_above",
          threshold: "",
          threshold_currency: null,
        });
        result.reload();
      })
      .catch(() => {
        setCreating(false);
      });
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Watchlists &amp; alerts
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Create price alerts for instruments you track. Notifications are in-app only and are
          never sent by email or SMS.
        </p>
      </div>

      {result.status === "error" && !result.data ? (
        <ErrorState
          title="Unable to load alerts"
          message={result.error ?? "The alerts could not be loaded."}
          onRetry={result.reload}
        />
      ) : (
        <>
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <button
                type="button"
                onClick={() => setFormOpen(true)}
                className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
              >
                <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                  <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
                </svg>
                Create alert
              </button>
            </div>
            <div>
              <label htmlFor="alert-status-filter" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                Status
              </label>
              <select
                id="alert-status-filter"
                value={statusFilter}
                onChange={(event) => setStatusFilter(event.target.value as AlertStatusFilter)}
                className="mt-1 block rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
              >
                <option value="all">All alerts</option>
                <option value="active">Active</option>
                <option value="triggered">Triggered</option>
                <option value="disabled">Disabled</option>
              </select>
            </div>
            <p className="ml-auto text-xs text-slate-600 dark:text-slate-400" role="status">
              {visible.length} of {alerts.length} alert{alerts.length === 1 ? "" : "s"}
              {result.refreshing ? " · refreshing…" : ""}
            </p>
          </div>

          {/* Watchlist table */}
          <section
            aria-labelledby="watchlist-heading"
            className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
                <caption className="sr-only">Watchlist: symbol, current price, target price, alert type and status</caption>
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                  <tr>
                    <th scope="col" className="px-4 py-3">Symbol</th>
                    <th scope="col" className="px-4 py-3 text-right">Current price</th>
                    <th scope="col" className="px-4 py-3 text-right">Target price</th>
                    <th scope="col" className="px-4 py-3">Alert type</th>
                    <th scope="col" className="px-4 py-3">Status</th>
                    <th scope="col" className="px-4 py-3"><span className="sr-only">Created</span></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {visible.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-6 text-center text-slate-600 dark:text-slate-400">
                        {alerts.length === 0
                          ? "No alerts yet. Create your first alert above."
                          : `No ${statusFilter} alerts.`}
                      </td>
                    </tr>
                  ) : (
                    visible.map((alert) => (
                      <tr key={alert.id} className="align-top">
                        <td className="px-4 py-3 text-slate-900 dark:text-slate-100">
                          {alert.symbol ?? alert.instrument_name ?? "Unknown"}
                          {alert.instrument_id ? (
                            <span className="ml-1.5 text-xs text-slate-500 dark:text-slate-400">
                              ({alert.instrument_id})
                            </span>
                          ) : null}
                        </td>
                        <td className="px-4 py-3 text-right text-slate-600 dark:text-slate-400">
                          —
                          <span className="text-[10px] text-slate-400">(feed n/a)</span>
                        </td>
                        <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                          {alert.threshold}{alert.threshold_currency ? ` ${alert.threshold_currency}` : ""}
                        </td>
                        <td className="px-4 py-3">
                          <span className="inline-flex items-center rounded-full border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-700 dark:border-slate-700 dark:text-slate-300">
                            {alert.alert_type.charAt(0).toUpperCase() + alert.alert_type.slice(1)}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <StatusPill status={alert.status} />
                        </td>
                        <td className="px-4 py-3 text-slate-600 dark:text-slate-400">
                          {alert.created_at}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
              Current price is not part of the alert record and requires a live market data feed;
              it is shown as “—” until available. Target price is the alert threshold you set.
            </p>
          </section>

          {/* Alert creation form */}
          {formOpen ? (
            <section
              aria-labelledby="create-alert-heading"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <h3 id="create-alert-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
                Create alert
              </h3>
              <form onSubmit={(event) => { event.preventDefault(); handleCreateAlert(); }} className="grid gap-3 sm:grid-cols-4 items-end">
                <div className="sm:col-span-2">
                  <label htmlFor="create-alert-symbol" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Instrument / symbol
                  </label>
                  <input
                    id="create-alert-symbol"
                    value={draft.symbol ?? ""}
                    onChange={(event) => setDraftField("symbol", event.target.value)}
                    placeholder="e.g. RELIANCE"
                    className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  />
                </div>
                <div>
                  <label htmlFor="create-alert-type" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Alert type
                  </label>
                  <select
                    id="create-alert-type"
                    value={draft.alert_type}
                    onChange={(event) => setDraftField("alert_type", event.target.value as AlertInput["alert_type"])}
                    className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  >
                    {ALERT_TYPE_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="create-alert-threshold" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
                    Threshold
                  </label>
                  <input
                    id="create-alert-threshold"
                    type="text"
                    value={draft.threshold}
                    onChange={(event) => setDraftField("threshold", event.target.value)}
                    placeholder="0.00"
                    className="mt-1 block w-full text-right rounded-md border border-slate-400 bg-white px-3 py-2 text-sm font-mono text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  />
                </div>
                <div className="sm:col-span-1 flex items-end gap-2">
                  <button
                    type="submit"
                    disabled={creating}
                    className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed"
                  >
                    {creating ? "Creating…" : "Create alert"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setFormOpen(false)}
                    className="min-h-11 inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            </section>
          ) : null}

          {/* In-app notifications (triggered alerts) */}
          {notifications.length > 0 ? (
            <section
              aria-labelledby="alert-notifications-heading"
              className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex items-center justify-between mb-3">
                <h3 id="alert-notifications-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  In-app notifications
                </h3>
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  {notifications.length} unread
                </p>
              </div>
              <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                {notifications.map((notification) => {
                  const label =
                    notification.symbol ?? notification.instrument_name ?? "Instrument";
                  const message = `${label} ${notification.alert_type.replace(
                    /_/g,
                    " ",
                  )} at ${notification.threshold}${
                    notification.threshold_currency
                      ? ` ${notification.threshold_currency}`
                      : ""
                  }`;
                  return (
                    <li key={notification.id} className="px-4 py-3">
                      <p className="text-sm text-slate-900 dark:text-slate-100">
                        {message}
                      </p>
                      <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                        {notification.id} ·{" "}
                        {notification.triggered_at ?? "—"}
                      </p>
                    </li>
                  );
                })}
              </ul>
              <p className="mt-3 text-xs text-slate-600 dark:text-slate-400">
                Notifications are in-app only. D-worth does not send email or SMS alerts.
              </p>
            </section>
          ) : null}
        </>
      )}
    </div>
  );
}
