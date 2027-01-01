"use client";

import { useState, type ChangeEvent } from "react";

import { useDashboard } from "@/components/dashboard/DashboardContext";
import { Notice } from "@/components/ui/States";
import {
  ApiError,
  commitCsvImport,
  commitImportFile,
  previewCsvImport,
  previewImportFile,
  refreshMarket,
} from "@/lib/api";
import { errorMessage } from "@/lib/errors";
import { formatDate, formatDecimal, humanize } from "@/lib/format";
import type { ImportCommitOut, ImportFormat, ImportPreviewOut } from "@/lib/types";

const MAX_FILE_BYTES = 5 * 1024 * 1024;

const SAMPLE_CSV = [
  "symbol,name,asset_class,exchange,transaction_type,trade_date,quantity,unit_price,fees,currency",
  "RELIANCE,Reliance Industries,indian_equity,NSE,buy,2026-10-15,5,1280.00,12.00,INR",
  "AAPL,Apple Inc.,us_equity,NASDAQ,buy,2026-09-20,2,230.50,0,USD",
  "BTC,Bitcoin,cryptocurrency,COINGECKO,buy,2026-10-01,0.01,5500000,0,INR",
].join("\n");

const FORMAT_OPTIONS: Array<{ value: ImportFormat; label: string }> = [
  { value: "auto", label: "Auto-detect" },
  { value: "zerodha", label: "Zerodha Console (Tradebook / Holdings)" },
  { value: "groww", label: "Groww (Orders / Stocks / MF Holdings)" },
  { value: "indmoney", label: "INDmoney (US Stocks)" },
  { value: "binance", label: "Binance (Spot Trade History)" },
  { value: "generic", label: "Generic D-worth CSV" },
];

export function ImportCsvPanel() {
  const { bumpDataVersion } = useDashboard();
  const [format, setFormat] = useState<ImportFormat>("auto");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [csvText, setCsvText] = useState("");
  const [passwordNeeded, setPasswordNeeded] = useState(false);
  const [xlsxPassword, setXlsxPassword] = useState("");
  const [refreshAfterImport, setRefreshAfterImport] = useState(true);
  const [preview, setPreview] = useState<ImportPreviewOut | null>(null);
  const [commitResult, setCommitResult] = useState<ImportCommitOut | null>(null);
  const [refreshNote, setRefreshNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function downloadTemplate() {
    const blob = new Blob([SAMPLE_CSV], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "dworth-portfolio-template.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (file.size > MAX_FILE_BYTES) {
      setError("File must be 5 MB or smaller.");
      return;
    }
    setError(null);
    setCommitResult(null);
    setRefreshNote(null);
    setPreview(null);
    setPasswordNeeded(false);
    setXlsxPassword("");
    setSelectedFile(file);
    setCsvText("");
  }

  async function handlePreview() {
    if (!selectedFile && !csvText.trim()) {
      setError("Upload a .csv / .xlsx file or paste CSV rows first.");
      return;
    }
    setBusy(true);
    setError(null);
    setCommitResult(null);
    setRefreshNote(null);
    try {
      const result = selectedFile
        ? await previewImportFile({
            file: selectedFile,
            source_format: format,
            password: xlsxPassword || undefined,
          })
        : await previewCsvImport({ csv_text: csvText, source_format: format });
      setPreview(result);
      setPasswordNeeded(false);
    } catch (err) {
      if (err instanceof ApiError && (err.code === "password_required" || err.code === "invalid_password")) {
        setPasswordNeeded(true);
      }
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleCommit() {
    if (!selectedFile && !csvText.trim()) return;
    setBusy(true);
    setError(null);
    setRefreshNote(null);
    try {
      const result = selectedFile
        ? await commitImportFile({
            file: selectedFile,
            source_format: format,
            password: xlsxPassword || undefined,
          })
        : await commitCsvImport({ csv_text: csvText, source_format: format });
      setCommitResult(result);
      setPreview(null);
      // Immediately clear workbook password from component state after use.
      setXlsxPassword("");
      setPasswordNeeded(false);

      if (refreshAfterImport && result.imported_count > 0) {
        try {
          const ref = await refreshMarket();
          setRefreshNote(
            `Prices refreshed: ${ref.prices_created} created, ${ref.prices_skipped} skipped, ${ref.prices_failed} failed` +
              (ref.fx_created > 0 ? ` · FX updated (${ref.fx_created})` : ""),
          );
        } catch (refErr) {
          setRefreshNote(`Import saved, but automatic price refresh failed: ${errorMessage(refErr)}`);
        }
      }
      bumpDataVersion();
    } catch (err) {
      if (err instanceof ApiError && (err.code === "password_required" || err.code === "invalid_password")) {
        setPasswordNeeded(true);
      }
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-labelledby="import-csv-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2
            id="import-csv-heading"
            className="text-lg font-semibold text-slate-900 dark:text-slate-100"
          >
            Import portfolio (CSV / Excel)
          </h2>
          <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
            Upload exported <code>.csv</code> or <code>.xlsx</code> files from Zerodha, Groww,
            INDmoney, or Binance (including preamble rows and PAN-protected Groww workbooks).
            Preview runs with zero DB writes; re-importing skips duplicates automatically.
          </p>
        </div>
        <button
          type="button"
          onClick={downloadTemplate}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          Download template CSV
        </button>
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div>
          <label
            htmlFor="import-format-select"
            className="block text-sm font-medium text-slate-800 dark:text-slate-200"
          >
            Source format
          </label>
          <select
            id="import-format-select"
            value={format}
            onChange={(event) => setFormat(event.target.value as ImportFormat)}
            className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
          >
            {FORMAT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label
            htmlFor="import-csv-file"
            className="block text-sm font-medium text-slate-800 dark:text-slate-200"
          >
            Upload .csv or .xlsx file (max 5 MB / 500 rows)
          </label>
          <input
            id="import-csv-file"
            type="file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={handleFileChange}
            className="mt-1 block w-full text-sm text-slate-700 file:mr-3 file:rounded-md file:border-0 file:bg-blue-600 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-white hover:file:bg-blue-700 dark:text-slate-300"
          />
          {selectedFile ? (
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Loaded: {selectedFile.name}
            </p>
          ) : null}
        </div>
      </div>

      {passwordNeeded ? (
        <div className="mt-3 rounded-lg border border-amber-300 bg-amber-50 p-3 dark:border-amber-800 dark:bg-amber-950/50">
          <label
            htmlFor="import-xlsx-password"
            className="block text-xs font-semibold text-amber-950 dark:text-amber-100"
          >
            Excel file password (Groww exports usually use your uppercase PAN)
          </label>
          <input
            id="import-xlsx-password"
            type="password"
            autoComplete="off"
            value={xlsxPassword}
            onChange={(event) => setXlsxPassword(event.target.value)}
            placeholder="Enter workbook password"
            className="mt-1.5 block w-full max-w-xs rounded-md border border-amber-400 bg-white px-3 py-1.5 text-sm text-slate-900 dark:border-amber-700 dark:bg-slate-900 dark:text-slate-100"
          />
          <p className="mt-1 text-[11px] text-amber-900 dark:text-amber-200">
            Used strictly in memory to decrypt this file — never logged or stored.
          </p>
        </div>
      ) : null}

      <div className="mt-3">
        <label
          htmlFor="import-csv-textarea"
          className="block text-xs font-medium text-slate-700 dark:text-slate-300"
        >
          Or paste CSV content directly
        </label>
        <textarea
          id="import-csv-textarea"
          rows={4}
          value={csvText}
          onChange={(event) => {
            setCsvText(event.target.value);
            setSelectedFile(null);
            setPasswordNeeded(false);
            setXlsxPassword("");
            setPreview(null);
            setCommitResult(null);
            setRefreshNote(null);
          }}
          placeholder="symbol,trade_date,quantity,unit_price,currency..."
          className="mt-1 block w-full rounded-md border border-slate-300 bg-white p-2.5 font-mono text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
        />
      </div>

      <label className="mt-3 flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
        <input
          type="checkbox"
          checked={refreshAfterImport}
          onChange={(event) => setRefreshAfterImport(event.target.checked)}
          className="h-4 w-4 rounded border-slate-400 text-blue-600 focus:ring-blue-600"
        />
        Fetch live/EOD prices and FX rates automatically after import
      </label>

      {error ? (
        <p
          role="alert"
          className="mt-3 rounded-md bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950/60 dark:text-red-200"
        >
          {error}
        </p>
      ) : null}

      {commitResult ? (
        <Notice tone="success" title="Import complete" className="mt-3">
          Format: <span className="font-semibold">{humanize(commitResult.detected_format)}</span> (
          {commitResult.statement_kind === "holdings_snapshot" ? "Holdings snapshot" : "Tradebook"}
          ) · <span className="font-semibold">{commitResult.imported_count} imported</span> ·{" "}
          {commitResult.skipped_duplicates} duplicate ·{" "}
          {commitResult.skipped_count ?? 0} skipped · {commitResult.error_count} errors.
          {commitResult.provider_refs_attached ? (
            <span> · {commitResult.provider_refs_attached} price links attached.</span>
          ) : null}
          {refreshNote ? <p className="mt-1 text-xs font-medium">{refreshNote}</p> : null}
          {commitResult.warnings.length > 0 ? (
            <p className="mt-1 text-xs">{commitResult.warnings.join(" ")}</p>
          ) : null}
        </Notice>
      ) : null}

      <div className="mt-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => void handlePreview()}
          disabled={busy || (!selectedFile && !csvText.trim())}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-slate-200"
        >
          {busy ? "Processing…" : "Preview file"}
        </button>
        {preview && preview.ready_count > 0 ? (
          <button
            type="button"
            onClick={() => void handleCommit()}
            disabled={busy}
            className="rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Import {preview.ready_count} ready {preview.ready_count === 1 ? "row" : "rows"}
          </button>
        ) : null}
      </div>

      {preview ? (
        <div className="mt-4 space-y-2">
          {preview.warnings && preview.warnings.length > 0 ? (
            <Notice tone="warning" title="Holdings statement notice">
              {preview.warnings.join(" ")}
            </Notice>
          ) : null}
          <p className="text-xs text-slate-700 dark:text-slate-300">
            Detected:{" "}
            <span className="font-semibold">{humanize(preview.detected_format)}</span> (
            {preview.statement_kind === "holdings_snapshot" ? "Holdings snapshot" : "Tradebook"}
            {preview.file_kind ? ` · ${preview.file_kind.toUpperCase()}` : ""}
            {preview.sheet_name ? ` · sheet "${preview.sheet_name}"` : ""}) ·{" "}
            {preview.ready_count} ready · {preview.duplicate_count} duplicate ·{" "}
            {preview.skipped_count ?? 0} skipped · {preview.error_count} error
          </p>
          <div className="max-h-64 overflow-auto rounded-lg border border-slate-200 dark:border-slate-700">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-50 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                <tr>
                  <th className="px-3 py-2">Row</th>
                  <th className="px-3 py-2">Symbol</th>
                  <th className="px-3 py-2">Class</th>
                  <th className="px-3 py-2">Date</th>
                  <th className="px-3 py-2 text-right">Qty</th>
                  <th className="px-3 py-2 text-right">Price</th>
                  <th className="px-3 py-2">Status / Match</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {preview.rows.map((row) => (
                  <tr key={`${row.row_number}-${row.symbol}`}>
                    <td className="px-3 py-1.5 text-slate-500">{row.row_number}</td>
                    <td className="px-3 py-1.5 font-mono font-semibold text-slate-900 dark:text-slate-100">
                      {row.symbol}
                    </td>
                    <td className="px-3 py-1.5 text-slate-700 dark:text-slate-300">
                      {humanize(row.asset_class)}
                    </td>
                    <td className="px-3 py-1.5 text-slate-700 dark:text-slate-300">
                      {formatDate(row.trade_date)}
                    </td>
                    <td className="px-3 py-1.5 text-right font-mono">{formatDecimal(row.quantity)}</td>
                    <td className="px-3 py-1.5 text-right font-mono">
                      {formatDecimal(row.unit_price)} {row.currency}
                    </td>
                    <td className="px-3 py-1.5">
                      {row.status === "error" ? (
                        <span className="text-red-700 dark:text-red-300">{row.error}</span>
                      ) : row.status === "duplicate" ? (
                        <span className="text-amber-700 dark:text-amber-300">Duplicate</span>
                      ) : row.status === "skipped" ? (
                        <span className="text-slate-600 dark:text-slate-400">
                          {row.resolution ?? "Skipped"}
                        </span>
                      ) : (
                        <span className="text-emerald-700 dark:text-emerald-300">
                          Ready{row.resolution ? ` · ${row.resolution}` : ""}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}
    </section>
  );
}
