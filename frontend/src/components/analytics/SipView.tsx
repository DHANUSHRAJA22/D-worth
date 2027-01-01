"use client";

import { useCallback, useState } from "react";

import { ErrorState, LoadingState, Notice } from "@/components/ui/States";
import { postXirr } from "@/lib/api";
import { formatInr, isDecimalString, withPercentSuffix } from "@/lib/format";
import { useApiResource } from "@/lib/hooks";

const INITIAL_INSTALLMENT = { date: "", amount: "" };

/** SIP XIRR: installments plus an optional terminal current value, solved server-side.
 * Shows SIP XIRR and NPV; lumpsum equivalence requires backend data not yet exposed. */
export function SipView() {
  const [installments, setInstallments] = useState<Array<{ date: string; amount: string }>>([
    INITIAL_INSTALLMENT,
  ]);
  const [currentValue, setCurrentValue] = useState("");
  const [currentValueDate, setCurrentValueDate] = useState("");
  const [calcVersion, setCalcVersion] = useState(0);

  const addRow = useCallback(() => {
    setInstallments((current) => [...current, { ...INITIAL_INSTALLMENT }]);
  }, []);

  const removeRow = useCallback((index: number) => {
    setInstallments((current) => current.filter((_, i) => i !== index));
  }, []);

  const setInstallmentField = useCallback(
    (index: number, field: "date" | "amount", value: string) => {
      setInstallments((current) => {
        const next = [...current];
        next[index] = { ...next[index], [field]: value };
        return next;
      });
    },
    [],
  );

  const buildFlows = useCallback(() => {
    const flows = installments.map((inst) => {
      const raw = inst.amount.trim();
      const magnitude = raw.startsWith("+") ? raw.slice(1) : raw;
      return {
        date: inst.date,
        // SIP installments are money out (negative).
        amount: magnitude.startsWith("-") ? magnitude : `-${magnitude}`,
      };
    });
    if (currentValue.trim() && currentValueDate) {
      flows.push({ date: currentValueDate, amount: currentValue.trim() });
    }
    return flows;
  }, [installments, currentValue, currentValueDate]);

  const fetchXirr = useCallback(
    (signal: AbortSignal) => {
      void signal;
      return postXirr(buildFlows());
    },
    [buildFlows],
  );

  // Only call the API after the user explicitly presses "Calculate SIP XIRR".
  const result = useApiResource(fetchXirr, [calcVersion], { enabled: calcVersion > 0 });
  const calculating = result.status === "loading" || result.refreshing;

  const validInstallments = installments.filter(
    (i) => i.date && i.amount.trim() !== "",
  );
  const hasTerminal = currentValue.trim() !== "" && currentValueDate !== "";
  const invalidAmount =
    validInstallments.some((i) => !isDecimalString(i.amount)) ||
    (hasTerminal && !isDecimalString(currentValue));

  function handleCalculate() {
    if (!validInstallments.length || !hasTerminal || invalidAmount) return;
    setCalcVersion((v) => v + 1);
  }

  const data = result.data;
  const showResult = data && data.xirr_percent !== null;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          SIP XIRR
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Enter SIP installments and the current value of the SIP. XIRR is solved by the backend
          from your recorded values. Installments are treated as money out.
        </p>
      </div>

      {/* SIP installments */}
      <section
        aria-labelledby="sip-installments-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <div className="flex items-center justify-between gap-3">
          <h3 id="sip-installments-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            SIP installments
          </h3>
          <button
            type="button"
            onClick={addRow}
            aria-label="Add a SIP installment"
            className="min-h-11 inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
              <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
            </svg>
            Add installment
          </button>
        </div>

        <table className="mt-3 min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
          <caption className="sr-only">SIP installment dates and amounts</caption>
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
            <tr>
              <th scope="col" className="px-4 py-3">Date</th>
              <th scope="col" className="px-4 py-3 text-right">Amount (₹)</th>
              <th scope="col" className="px-4 py-3"><span className="sr-only">Action</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {installments.map((inst, index) => (
              <tr key={index} className="align-top">
                <td className="px-4 py-3">
                  <input
                    type="date"
                    value={inst.date}
                    onChange={(event) => setInstallmentField(index, "date", event.target.value)}
                    required
                    aria-label={`Installment ${index + 1} date`}
                    className="block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  />
                </td>
                <td className="px-4 py-3">
                  <input
                    type="text"
                    value={inst.amount}
                    onChange={(event) => setInstallmentField(index, "amount", event.target.value)}
                    aria-label={`Installment ${index + 1} amount`}
                    className="block w-full text-right rounded-md border border-slate-400 bg-white px-3 py-2 text-sm font-mono text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                    placeholder="5000"
                  />
                </td>
                <td className="px-4 py-3">
                  {installments.length > 1 ? (
                    <button
                      type="button"
                      onClick={() => removeRow(index)}
                      aria-label={`Remove installment ${index + 1}`}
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
      </section>

      {/* Terminal current value */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 mb-3">
          Current value
        </h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="sip-current-value" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              Current value (₹)
            </label>
            <input
              id="sip-current-value"
              type="text"
              value={currentValue}
              onChange={(event) => setCurrentValue(event.target.value)}
              aria-label="Current value of the SIP"
              className="mt-1 block w-full text-right rounded-md border border-slate-400 bg-white px-3 py-2 text-sm font-mono text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
              placeholder="0.00"
            />
          </div>
          <div>
            <label htmlFor="sip-current-value-date" className="block text-xs font-medium text-slate-700 dark:text-slate-300">
              As of date
            </label>
            <input
              id="sip-current-value-date"
              type="date"
              value={currentValueDate}
              onChange={(event) => setCurrentValueDate(event.target.value)}
              className="mt-1 block w-full rounded-md border border-slate-400 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-700 focus:outline-none focus:ring-2 focus:ring-blue-700/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
        </div>
      </section>

      {/* Calculate */}
      <div>
        <button
          type="button"
          onClick={handleCalculate}
          disabled={!validInstallments.length || !hasTerminal || invalidAmount || calculating}
          className="inline-flex min-h-11 items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {calculating ? "Calculating…" : "Calculate SIP XIRR"}
        </button>
        {!validInstallments.length ? (
          <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
            Add at least one SIP installment.
          </p>
        ) : !hasTerminal ? (
          <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
            Enter the current value and as-of date to solve XIRR.
          </p>
        ) : invalidAmount ? (
          <p className="mt-2 text-xs text-amber-900 dark:text-amber-200">
            Enter amounts as plain decimal numbers, for example 5000 or 1234.50.
          </p>
        ) : null}
      </div>

      {/* Results / states */}
      {result.status === "error" ? (
        <ErrorState
          title="SIP XIRR calculation failed"
          message={result.error ?? "The SIP XIRR could not be calculated."}
          onRetry={result.reload}
        />
      ) : showResult ? (
        <>
          <section
            aria-labelledby="sip-result-heading"
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <h3 id="sip-result-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  SIP XIRR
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

          <Notice tone="info" title="Equivalent lumpsum" className="mt-4">
            The equivalent lumpsum and SIP-vs-lumpsum comparison require backend
            comparison endpoints that are not yet exposed. The SIP XIRR above is the
            authoritative, backend-computed figure.
          </Notice>
        </>
      ) : calculating ? (
        <LoadingState label="Calculating SIP XIRR…" />
      ) : null}
    </div>
  );
}
