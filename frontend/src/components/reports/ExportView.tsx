"use client";

import { useState } from "react";

import { ErrorState, Notice } from "@/components/ui/States";
import { exportReport, type ExportFormat, type ExportReportResult } from "@/lib/api";

type ExportReportId =
  | "portfolio-overview"
  | "holdings"
  | "transactions"
  | "pnl"
  | "xirr-twr"
  | "dividends"
  | "allocation"
  | "benchmark"
  | "tax";

const REPORT_OPTIONS: Array<{ value: ExportReportId; label: string }> = [
  { value: "portfolio-overview", label: "Portfolio overview" },
  { value: "holdings", label: "Holdings" },
  { value: "transactions", label: "Transactions" },
  { value: "pnl", label: "P&L" },
  { value: "xirr-twr", label: "XIRR / TWR" },
  { value: "dividends", label: "Dividends" },
  { value: "allocation", label: "Allocation" },
  { value: "benchmark", label: "Benchmark" },
  { value: "tax", label: "Tax" },
];

const FORMAT_OPTIONS: Array<{ value: ExportFormat; label: string }> = [
  { value: "csv", label: "CSV" },
  { value: "excel", label: "Excel" },
  { value: "pdf", label: "PDF" },
];

/** Professional exports: select a report and format, trigger backend
 * generation, and download the generated file. */
export function ExportView() {
  const [report, setReport] = useState<ExportReportId>("portfolio-overview");
  const [format, setFormat] = useState<ExportFormat>("csv");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [exporting, setExporting] = useState(false);
  const [result, setResult] = useState<ExportReportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  function handleExport() {
    setError(null);
    setResult(null);
    setExporting(true);
    exportReport({
      report,
      format,
      fromDate: fromDate || undefined,
      toDate: toDate || undefined,
    })
      .then((data) => {
        setExporting(false);
        if (data.status === "ready" && data.download_url) {
          setResult(data);
        } else {
          setResult(data);
        }
      })
      .catch((err) => {
        setExporting(false);
        setError(err instanceof Error ? err.message : "Export failed. Please try again.");
      });
  }

  function handleDownload() {
    if (!result?.download_url) return;
    const anchor = document.createElement("a");
    anchor.href = result.download_url;
    anchor.download = result.file_name;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Exports
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Generate a professional report. The backend builds the file and provides a download
          link; no report data is stored in the browser.
        </p>
      </div>

      {error ? (
        <ErrorState title="Export failed" message={error} />
      ) : null}

      <section
        aria-labelledby="export-controls-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h3 id="export-controls-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-4">
          Generate report
        </h3>
        <form onSubmit={(event) => { event.preventDefault(); handleExport(); }} className="grid gap-4 sm:grid-cols-4 items-end">
          <div className="sm:col-span-2">
            <label htmlFor="export-report" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Report
            </label>
            <select
              id="export-report"
              value={report}
              onChange={(event) => setReport(event.target.value as ExportReportId)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            >
              {REPORT_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="export-format" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Format
            </label>
            <select
              id="export-format"
              value={format}
              onChange={(event) => setFormat(event.target.value as ExportFormat)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            >
              {FORMAT_OPTIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="export-from" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              From (optional)
            </label>
            <input
              id="export-from"
              type="date"
              value={fromDate}
              onChange={(event) => setFromDate(event.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label htmlFor="export-to" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              To (optional)
            </label>
            <input
              id="export-to"
              type="date"
              value={toDate}
              onChange={(event) => setToDate(event.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div className="sm:col-span-1 flex items-end gap-2">
            <button
              type="submit"
              disabled={exporting}
              className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {exporting ? "Generating…" : "Generate report"}
            </button>
          </div>
        </form>

        {result && result.status === "pending" ? (
          <div className="mt-4 flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400" role="status">
            <span aria-hidden="true" className="h-3 w-3 animate-spin rounded-full border-2 border-slate-300 border-t-slate-800" />
            Report is being generated…
          </div>
        ) : null}
      </section>

      {result ? (
        <section
          aria-labelledby="export-download-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h3 id="export-download-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
            Download
          </h3>
          {result.status === "failed" ? (
            <p className="text-sm text-red-800 dark:text-red-300">
              Report generation failed. Please try again.
            </p>
          ) : result.status === "ready" && result.download_url ? (
            <>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Your {format.toUpperCase()} report is ready.
              </p>
              <button
                type="button"
                onClick={handleDownload}
                className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                  <path d="M4 3a1 1 0 0 1 1 1v3h1V5h2v2h2V5h1V4a1 1 0 0 1 2 0v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Zm14-1a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h3V2a1 1 0 0 1 1-1h3a1 1 0 0 1 1 1v1h3a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10Z" />
                </svg>
                Download {result.file_name}
              </button>
              <p className="mt-2 text-[11px] text-slate-500 dark:text-slate-400">
                Format: {format.toUpperCase()} · {result.file_name}
              </p>
            </>
          ) : (
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Report generation status: {result.status}.
            </p>
          )}
        </section>
      ) : null}

      <Notice tone="info" className="mt-4">
        Exports are generated by the backend from recorded data. The download link is
        provided by the backend and is not persisted in localStorage or sessionStorage.
      </Notice>
    </div>
  );
}
