"use client";

import { useCallback, useState } from "react";

import { ErrorState, LoadingState } from "@/components/ui/States";
import { postTwr } from "@/lib/api";
import { isDecimalString, withPercentSuffix } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

const INITIAL_RETURN = { period: "", return_pct: "" };

/** TWR calculator: sub-period returns entered by the user, linked server-side. */
export function TwrView() {
  const [returns, setReturns] = useState<Array<{ period: string; return_pct: string }>>([
    INITIAL_RETURN,
  ]);
  const [calcVersion, setCalcVersion] = useState(0);

  const addRow = useCallback(() => {
    setReturns((current) => [...current, { ...INITIAL_RETURN }]);
  }, []);

  const removeRow = useCallback((index: number) => {
    setReturns((current) => current.filter((_, i) => i !== index));
  }, []);

  const setReturnField = useCallback(
    (index: number, field: "period" | "return_pct", value: string) => {
      setReturns((current) => {
        const next = [...current];
        next[index] = { ...next[index], [field]: value };
        return next;
      });
    },
    [],
  );

  const fetchTwr = useCallback(
    (signal: AbortSignal) => {
      void signal;
      return postTwr(returns);
    },
    [returns],
  );

  // Only call the API after the user explicitly presses "Calculate TWR".
  const result = useApiResource(fetchTwr, [calcVersion], { enabled: calcVersion > 0 });
  const calculating = result.status === "loading" || result.refreshing;

  const validReturns = returns.filter(
    (r) => r.period && r.return_pct.trim() !== "",
  );
  const invalidReturn = validReturns.some((r) => !isDecimalString(r.return_pct));

  function handleCalculate() {
    if (validReturns.length === 0 || invalidReturn) return;
    setCalcVersion((v) => v + 1);
  }

  const data = result.data;
  const showResult = data && data.twr_percent !== null;
  const returnNoun = validReturns.length === 1 ? "return" : "returns";

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Time-weighted return (TWR)
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Enter sub-period returns. TWR removes the effect of cash flows by linking each
          sub-period return geometrically. All values are computed by the backend.
        </p>
      </div>

      {/* Input table */}
      <section
        aria-labelledby="twr-returns-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center justify-between gap-3">
          <h3 id="twr-returns-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Sub-period returns
          </h3>
          <button
            type="button"
            onClick={addRow}
            aria-label="Add a return row"
            className="min-h-11 inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
              <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
            </svg>
            Add return
          </button>
        </div>

        <table className="mt-3 min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
          <caption className="sr-only">Sub-period returns used for the TWR calculation</caption>
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
            <tr>
              <th scope="col" className="px-4 py-3">Period (e.g. Q1 2026)</th>
              <th scope="col" className="px-4 py-3 text-right">Return (%)</th>
              <th scope="col" className="px-4 py-3"><span className="sr-only">Action</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {returns.map((ret, index) => (
              <tr key={index} className="align-top">
                <td className="px-4 py-3">
                  <input
                    type="text"
                    value={ret.period}
                    onChange={(event) => setReturnField(index, "period", event.target.value)}
                    required
                    aria-label={`Return ${index + 1} period`}
                    className="block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  />
                </td>
                <td className="px-4 py-3">
                  <input
                    type="text"
                    value={ret.return_pct}
                    onChange={(event) => setReturnField(index, "return_pct", event.target.value)}
                    aria-label={`Return ${index + 1} percentage`}
                    className="block w-full text-right rounded-md border border-slate-400 bg-white px-3 py-2 text-sm font-mono text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                    placeholder="12.5"
                  />
                </td>
                <td className="px-4 py-3">
                  {returns.length > 1 ? (
                    <button
                      type="button"
                      onClick={() => removeRow(index)}
                      aria-label={`Remove return ${index + 1}`}
                      className="min-h-9 rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50 dark:border-red-950 dark:text-red-400 dark:hover:bg-red-950/30"
                    >
                      Remove
                    </button>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="mt-3 flex items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
          <span aria-hidden="true" className="text-blue-600 dark:text-blue-400">▸</span>
          Enter each sub-period return as a percentage (e.g. 12.5 or -4.2).
        </div>
      </section>

      {/* Calculate */}
      <div>
        <button
          type="button"
          onClick={handleCalculate}
          disabled={validReturns.length === 0 || invalidReturn || calculating}
          className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {calculating ? "Calculating…" : "Calculate TWR"}
        </button>
        {validReturns.length === 0 ? (
          <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
            Add at least one sub-period return.
          </p>
        ) : invalidReturn ? (
          <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
            Enter each return as a percentage such as 12.5 or -4.2 (no % sign).
          </p>
        ) : null}
      </div>

      {/* Results / states */}
      {result.status === "error" ? (
        <ErrorState
          title="TWR calculation failed"
          message={result.error ?? "The TWR could not be calculated."}
          onRetry={result.reload}
        />
      ) : showResult ? (
        <section
          aria-labelledby="twr-result-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h3 id="twr-result-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            TWR
          </h3>
          <p className="mt-1 font-mono text-3xl font-bold tracking-tight text-blue-700 dark:text-blue-400">
            {withPercentSuffix(data.twr_percent ?? "")}
          </p>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
            Time-weighted return across {validReturns.length} sub-period {returnNoun}
          </p>
        </section>
      ) : calculating ? (
        <LoadingState label="Calculating TWR…" />
      ) : null}
    </div>
  );
}
