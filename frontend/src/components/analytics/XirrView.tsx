"use client";

import { useCallback, useState } from "react";

import { ErrorState, LoadingState } from "@/components/ui/States";
import { postXirr } from "@/lib/api";
import { formatInr, withPercentSuffix } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

const INITIAL_FLOW = { date: "", amount: "" };

/** XIRR calculator: dated cash flows entered by the user, solved server-side. */
export function XirrView() {
  // Draft flows edited by the user; only submitted to the API on "Calculate".
  const [flows, setFlows] = useState<Array<{ date: string; amount: string }>>([INITIAL_FLOW]);
  // Bumps when the user explicitly requests a calculation, so the fetch does not
  // run on every keystroke while editing the draft rows.
  const [calcVersion, setCalcVersion] = useState(0);

  const addRow = useCallback(() => {
    setFlows((current) => [...current, { ...INITIAL_FLOW }]);
  }, []);

  const removeRow = useCallback((index: number) => {
    setFlows((current) => current.filter((_, i) => i !== index));
  }, []);

  const setFlowField = useCallback(
    (index: number, field: "date" | "amount", value: string) => {
      setFlows((current) => {
        const next = [...current];
        next[index] = { ...next[index], [field]: value };
        return next;
      });
    },
    [],
  );

  const fetchXirr = useCallback(
    (signal: AbortSignal) => {
      void signal;
      return postXirr(flows);
    },
    [flows],
  );

  // Only call the API after the user explicitly presses "Calculate XIRR".
  const result = useApiResource(fetchXirr, [calcVersion], { enabled: calcVersion > 0 });
  const calculating = result.status === "loading" || result.refreshing;

  const validFlows = flows.filter((f) => f.date && f.amount.trim() !== "");
  const hasSignChange =
    validFlows.length >= 2 &&
    validFlows.some((f) => f.amount.startsWith("-")) &&
    validFlows.some((f) => !f.amount.startsWith("-") && f.amount !== "0");

  function handleCalculate() {
    if (validFlows.length < 2 || !hasSignChange) return;
    setCalcVersion((v) => v + 1);
  }

  const data = result.data;
  const showResult = data && data.xirr_percent !== null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          XIRR calculator
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Enter dated cash flows (money out negative, money in positive). XIRR is solved by the
          backend from your recorded values.
        </p>
      </div>

      {/* Input table */}
      <section
        aria-labelledby="xirr-flows-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center justify-between gap-3">
          <h3 id="xirr-flows-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Cash flows
          </h3>
          <button
            type="button"
            onClick={addRow}
            aria-label="Add a cash-flow row"
            className="min-h-11 inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
          >
            <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
              <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
            </svg>
            Add flow
          </button>
        </div>

        <table className="mt-3 min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
          <caption className="sr-only">Dated cash flows used for the XIRR calculation</caption>
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
            <tr>
              <th scope="col" className="px-4 py-3">Date</th>
              <th scope="col" className="px-4 py-3 text-right">Amount</th>
              <th scope="col" className="px-4 py-3"><span className="sr-only">Action</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {flows.map((flow, index) => (
              <tr key={index} className="align-top">
                <td className="px-4 py-3">
                  <input
                    type="date"
                    value={flow.date}
                    onChange={(event) => setFlowField(index, "date", event.target.value)}
                    required
                    aria-label={`Flow ${index + 1} date`}
                    className="block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  />
                </td>
                <td className="px-4 py-3">
                  <input
                    type="text"
                    value={flow.amount}
                    onChange={(event) => setFlowField(index, "amount", event.target.value)}
                    aria-label={`Flow ${index + 1} amount (decimal string)`}
                    className="block w-full text-right rounded-md border border-slate-400 bg-white px-3 py-2 text-sm font-mono text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                    placeholder="0.00"
                  />
                </td>
                <td className="px-4 py-3">
                  {flows.length > 1 ? (
                    <button
                      type="button"
                      onClick={() => removeRow(index)}
                      aria-label={`Remove flow ${index + 1}`}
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
          Negative amounts are money out (investments); positive amounts are money in (returns).
        </div>
      </section>

      {/* Calculate */}
      <div>
        <button
          type="button"
          onClick={handleCalculate}
          disabled={validFlows.length < 2 || !hasSignChange || calculating}
          className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {calculating ? "Calculating…" : "Calculate XIRR"}
        </button>
        {validFlows.length < 2 ? (
          <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
            Add at least two cash flows.
          </p>
        ) : !hasSignChange && validFlows.length >= 2 ? (
          <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
            Cash flows must include at least one negative (outflow) and one positive (inflow) value.
          </p>
        ) : null}
      </div>

      {/* Results / states */}
      {result.status === "error" ? (
        <ErrorState
          title="XIRR calculation failed"
          message={result.error ?? "The XIRR could not be calculated."}
          onRetry={result.reload}
        />
      ) : showResult ? (
        <section
          aria-labelledby="xirr-result-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <h3 id="xirr-result-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                XIRR
              </h3>
              <p className="mt-1 font-mono text-3xl font-bold tracking-tight text-blue-700 dark:text-blue-400">
                {withPercentSuffix(data.xirr_percent ?? "")}
              </p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Annualized internal rate of return
              </p>
            </div>
            <div>
              <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                NPV at solution
              </h3>
              <p className="mt-1 font-mono text-lg font-semibold text-slate-900 dark:text-slate-100">
                {data.npv_at_solution ? formatInr(data.npv_at_solution) : "—"}
              </p>
              <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
                Net present value at the solved XIRR
              </p>
            </div>
          </div>
        </section>
      ) : calculating ? (
        <LoadingState label="Calculating XIRR…" />
      ) : null}
    </div>
  );
}
