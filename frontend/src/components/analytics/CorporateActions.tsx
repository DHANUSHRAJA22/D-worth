"use client";

export interface CorporateActionRow {
  instrument: string;
  symbol: string | null;
  action_type: "split" | "bonus" | "merger" | string;
  ex_date: string;
  ratio: string | null;
  impact_on_holdings: string | null;
}

/** Corporate actions (split / bonus / merger). Rows are backend-computed; the
 * browser only lays them out. No values are fabricated. */
export function CorporateActions({ rows = [] }: { rows?: CorporateActionRow[] }) {
  if (rows.length === 0) {
    return (
      <section
        aria-labelledby="corporate-actions-heading"
        className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
      >
        <h3 id="corporate-actions-heading" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Corporate actions
        </h3>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
          No corporate actions recorded. Split, bonus and merger events appear here
          once recorded by the backend.
        </p>
      </section>
    );
  }

  return (
    <section
      aria-labelledby="corporate-actions-heading"
      className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200 text-left text-sm dark:divide-slate-800">
          <caption className="sr-only">Corporate actions with instrument, action type, ex-date, ratio and impact</caption>
          <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
            <tr>
              <th scope="col" className="px-4 py-3">Instrument</th>
              <th scope="col" className="px-4 py-3">Symbol</th>
              <th scope="col" className="px-4 py-3">Action type</th>
              <th scope="col" className="px-4 py-3">Ex-date</th>
              <th scope="col" className="px-4 py-3 text-right">Ratio</th>
              <th scope="col" className="px-4 py-3">Impact on holdings</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {rows.map((action) => (
              <tr key={`${action.instrument}-${action.ex_date}`} className="align-top">
                <td className="px-4 py-3 text-slate-900 dark:text-slate-100">
                  {action.instrument}
                </td>
                <td className="px-4 py-3 whitespace-nowrap text-slate-600 dark:text-slate-400">
                  {action.symbol ?? "—"}
                </td>
                <td className="px-4 py-3">
                  <span className="inline-flex items-center rounded-full border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-700 dark:border-slate-700 dark:text-slate-300">
                    {action.action_type.charAt(0).toUpperCase() + action.action_type.slice(1)}
                  </span>
                </td>
                <td className="px-4 py-3 whitespace-nowrap text-slate-900 dark:text-slate-100">
                  {action.ex_date}
                </td>
                <td className="px-4 py-3 text-right font-mono text-slate-900 dark:text-slate-100">
                  {action.ratio ?? "—"}
                </td>
                <td className="px-4 py-3 text-slate-600 dark:text-slate-400">
                  {action.impact_on_holdings ?? "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
