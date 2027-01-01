import type { Metadata } from "next";

import { EsopView } from "@/components/esop/EsopView";

export const metadata: Metadata = {
  title: "ESOP · D-worth",
};

export default function EsopPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          ESOP grants
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Record your employee stock grants. Vested shares contribute to Net Worth; unvested
          shares are tracked separately and excluded from Net Worth.
        </p>
      </div>

      <EsopView />
    </div>
  );
}
