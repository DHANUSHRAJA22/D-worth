"use client";

import { useState } from "react";

import { BenchmarkComparison } from "@/components/analytics/BenchmarkComparison";
import { CashFlowView } from "@/components/analytics/CashFlowView";
import { CorporateActions } from "@/components/analytics/CorporateActions";
import { IncomeView } from "@/components/analytics/IncomeView";
import { MfAllocation } from "@/components/analytics/MfAllocation";
import { PlanningCalculators } from "@/components/analytics/PlanningCalculators";
import { RiskView } from "@/components/analytics/RiskView";
import { SipView } from "@/components/analytics/SipView";
import { TwrView } from "@/components/analytics/TwrView";
import { XirrView } from "@/components/analytics/XirrView";

type AnalyticsTab =
  | "calculators"
  | "xirr"
  | "twr"
  | "sip"
  | "cashflow"
  | "risk"
  | "benchmark"
  | "income"
  | "mf-allocation"
  | "corporate-actions";

const TABS: Array<{ id: AnalyticsTab; label: string }> = [
  { id: "calculators", label: "Planners" },
  { id: "benchmark", label: "Benchmark" },
  { id: "xirr", label: "XIRR" },
  { id: "twr", label: "TWR" },
  { id: "sip", label: "SIP XIRR" },
  { id: "cashflow", label: "Cash flow" },
  { id: "risk", label: "Risk" },
  { id: "income", label: "Income" },
  { id: "mf-allocation", label: "MF allocation" },
  { id: "corporate-actions", label: "Corporate actions" },
];

export function AnalyticsClient() {
  const [activeTab, setActiveTab] = useState<AnalyticsTab>("calculators");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="dw-display text-2xl font-semibold tracking-tight text-[var(--dw-ink)] sm:text-3xl">
          Analytics
        </h1>
        <p className="mt-1 text-sm text-[var(--dw-muted)]">
          Day-to-day financial planners, benchmark comparison, and backend-computed portfolio analytics.
        </p>
      </div>

      {/* Tab navigation */}
      <nav
        aria-label="Analytics sections"
        className="overflow-x-auto rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] shadow-sm"
      >
        <ul className="flex min-w-max gap-1 p-1.5" role="tablist">
          {TABS.map((tab) => (
            <li key={tab.id} role="presentation">
              <button
                role="tab"
                aria-selected={activeTab === tab.id}
                aria-controls={`analytics-panel-${tab.id}`}
                id={`analytics-tab-${tab.id}`}
                onClick={() => setActiveTab(tab.id)}
                className={`min-h-10 whitespace-nowrap rounded-lg px-4 py-2 text-sm font-medium transition-colors ${
                  activeTab === tab.id
                    ? "bg-[var(--dw-accent)] text-white"
                    : "text-[var(--dw-muted)] hover:bg-black/5 hover:text-[var(--dw-ink)] dark:hover:bg-white/5"
                }`}
              >
                {tab.label}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      {/* Spacious full-width tab panels */}
      <div className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] shadow-sm">
        <div id="analytics-panel-calculators" role="tabpanel" aria-labelledby="analytics-tab-calculators" hidden={activeTab !== "calculators"}>
          <PlanningCalculators />
        </div>
        <div id="analytics-panel-benchmark" role="tabpanel" aria-labelledby="analytics-tab-benchmark" hidden={activeTab !== "benchmark"}>
          <BenchmarkComparison />
        </div>
        <div className="p-5 sm:p-6" id="analytics-panel-xirr" role="tabpanel" aria-labelledby="analytics-tab-xirr" hidden={activeTab !== "xirr"}>
          <XirrView />
        </div>
        <div className="p-5 sm:p-6" id="analytics-panel-twr" role="tabpanel" aria-labelledby="analytics-tab-twr" hidden={activeTab !== "twr"}>
          <TwrView />
        </div>
        <div className="p-5 sm:p-6" id="analytics-panel-sip" role="tabpanel" aria-labelledby="analytics-tab-sip" hidden={activeTab !== "sip"}>
          <SipView />
        </div>
        <div className="p-5 sm:p-6" id="analytics-panel-cashflow" role="tabpanel" aria-labelledby="analytics-tab-cashflow" hidden={activeTab !== "cashflow"}>
          <CashFlowView />
        </div>
        <div className="p-5 sm:p-6" id="analytics-panel-risk" role="tabpanel" aria-labelledby="analytics-tab-risk" hidden={activeTab !== "risk"}>
          <RiskView />
        </div>
        <div className="p-5 sm:p-6" id="analytics-panel-income" role="tabpanel" aria-labelledby="analytics-tab-income" hidden={activeTab !== "income"}>
          <IncomeView />
        </div>
        <div className="p-5 sm:p-6" id="analytics-panel-mf-allocation" role="tabpanel" aria-labelledby="analytics-tab-mf-allocation" hidden={activeTab !== "mf-allocation"}>
          <MfAllocation rows={[]} />
        </div>
        <div className="p-5 sm:p-6" id="analytics-panel-corporate-actions" role="tabpanel" aria-labelledby="analytics-tab-corporate-actions" hidden={activeTab !== "corporate-actions"}>
          <CorporateActions rows={[]} />
        </div>
      </div>
    </div>
  );
}
