import type { Metadata } from "next";

import { CapitalGainsReport } from "@/components/reports/CapitalGainsReport";
import { ExportView } from "@/components/reports/ExportView";
import { TaxReport } from "@/components/reports/TaxReport";

export const metadata: Metadata = {
  title: "Reports · D-worth",
};

export default function ReportsPage() {
  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Reports
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Tax and capital-gains reports, plus professional exports. All tax figures are
          backend-computed estimates labelled as such.
        </p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <TaxReport />
        <CapitalGainsReport />
        <ExportView />
      </div>
    </div>
  );
}
