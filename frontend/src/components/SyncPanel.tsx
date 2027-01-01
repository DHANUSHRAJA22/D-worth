"use client";

import { useState } from "react";

import { Notice, StatusPill } from "@/components/ui/States";
import { ApiError, triggerSyncRun } from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { countValue, formatDateTime } from "@/lib/format";
import type { SyncRunOut } from "@/lib/types";

interface SyncPanelProps {
  /** health.fixture_mode; null until health loads. */
  fixtureMode: boolean | null;
  syncRuns: SyncRunOut[];
  onChanged: () => Promise<void>;
  onUnauthorized: () => void;
}

type FeedbackTone = "info" | "warning" | "success" | "error";

interface SyncFeedback {
  tone: FeedbackTone;
  title: string;
  message: string;
}

function summarizeStats(run: SyncRunOut): string {
  const stats = run.stats ?? {};
  return `${countValue(stats.created)} created, ${countValue(stats.updated)} updated, ${countValue(
    stats.skipped,
  )} skipped, ${countValue(stats.conflicts)} conflicts, ${countValue(stats.failed)} failed`;
}

/**
 * Development fixture sync control and sync-run history. De-emphasized: this
 * is local tooling for deterministic test data, never a real market feed.
 */
export function SyncPanel({ fixtureMode, syncRuns, onChanged, onUnauthorized }: SyncPanelProps) {
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<SyncFeedback | null>(null);

  const fixtureDisabled = fixtureMode === false;

  async function handleSync() {
    if (busy) return;
    setBusy(true);
    setFeedback(null);
    try {
      const run = await triggerSyncRun({ provider_code: "fixture", scope: "all" });
      if (run.status === "succeeded") {
        setFeedback({
          tone: "success",
          title: "Sync completed",
          message: summarizeStats(run),
        });
      } else if (run.status === "partial") {
        setFeedback({
          tone: "warning",
          title: "Sync completed with issues",
          message: `${summarizeStats(run)}${run.error_summary ? `. ${run.error_summary}` : ""}`,
        });
      } else {
        setFeedback({
          tone: "error",
          title: "Sync failed",
          message: run.error_summary ?? summarizeStats(run),
        });
      }
      await onChanged();
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        onUnauthorized();
        return;
      }
      if (err instanceof ApiError && err.code === "sync_in_flight") {
        setFeedback({
          tone: "warning",
          title: "Sync already running",
          message: "Another sync is already in progress. Wait for it to finish and try again.",
        });
        return;
      }
      setFeedback({
        tone: "error",
        title: "Sync failed",
        message: errorMessage(err),
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="sync-heading" className="space-y-3 opacity-95">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 id="sync-heading" className="text-base font-semibold text-slate-700 dark:text-slate-300">
            Development fixture sync
          </h2>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Local testing tooling only — feeds deterministic fixture data, never real market data.
          </p>
        </div>
        <button
          type="button"
          onClick={handleSync}
          disabled={busy || fixtureDisabled}
          className="inline-flex min-h-9 items-center justify-center rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-900 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          {busy ? "Syncing…" : "Sync now (fixture)"}
        </button>
      </div>

      {fixtureDisabled ? (
        <Notice tone="info" title="Fixture adapters are disabled">
          Fixture mode is off in this environment (DWORTH_FIXTURE_MODE=false), so no provider is
          available for a manual sync.
        </Notice>
      ) : null}

      {feedback ? (
        <Notice tone={feedback.tone} title={feedback.title}>
          {feedback.message}
        </Notice>
      ) : null}

      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-300">Sync history</h3>
        {syncRuns.length === 0 ? (
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">No sync runs recorded yet.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-700">
              <caption className="sr-only">Sync run history</caption>
              <thead className="text-xs font-semibold uppercase tracking-wide text-slate-600 dark:text-slate-400">
                <tr>
                  <th scope="col" className="py-2 pr-3">
                    Started (UTC)
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    Provider
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    Trigger
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    Scope
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    Status
                  </th>
                  <th scope="col" className="py-2 pr-3">
                    Stats
                  </th>
                  <th scope="col" className="py-2">
                    Error summary
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {syncRuns.map((run) => (
                  <tr key={run.id} className="align-top">
                    <td className="whitespace-nowrap py-2 pr-3 text-slate-900 dark:text-slate-100">
                      {formatDateTime(run.started_at)}
                    </td>
                    <td className="py-2 pr-3 text-slate-900 dark:text-slate-100">{run.provider_code}</td>
                    <td className="py-2 pr-3 text-slate-900 dark:text-slate-100">{run.trigger}</td>
                    <td className="py-2 pr-3 text-slate-900 dark:text-slate-100">{run.scope}</td>
                    <td className="py-2 pr-3">
                      <StatusPill status={run.status} />
                    </td>
                    <td className="py-2 pr-3 text-xs text-slate-700 dark:text-slate-300">{summarizeStats(run)}</td>
                    <td className="max-w-xs whitespace-normal py-2 text-xs text-slate-700 dark:text-slate-300">
                      {run.error_summary ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}