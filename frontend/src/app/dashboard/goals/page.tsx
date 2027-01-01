import type { Metadata } from "next";

import { GoalsView } from "@/components/goals/GoalsView";

export const metadata: Metadata = {
  title: "Goals · D-worth",
};

export default function GoalsPage() {
  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Financial goals
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Track progress toward your financial goals. Contributions and progress are recorded
          server-side; projections are assumptions and not guarantees.
        </p>
      </div>

      <GoalsView />
    </div>
  );
}
