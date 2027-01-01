"use client";

import { useState } from "react";

import { CashFlowView } from "@/components/analytics/CashFlowView";
import { CorporateActions } from "@/components/analytics/CorporateActions";
import { BenchmarkComparison } from "@/components/analytics/BenchmarkComparison";
import { IncomeView } from "@/components/analytics/IncomeView";
import { MfAllocation } from "@/components/analytics/MfAllocation";
import { RiskView } from "@/components/analytics/RiskView";
import { SipView } from "@/components/analytics/SipView";
import { TwrView } from "@/components/analytics/TwrView";
import { XirrView } from "@/components/analytics/XirrView";

type AnalyticsTab =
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
  { id: "xirr", label: "XIRR" },
  { id: "twr", label: "TWR" },
  { id: "sip", label: "SIP XIRR" },
  { id: "cashflow", label: "Cash Flow" },
  { id: "risk", label: "Risk" },
  { id: "benchmark", label: "Benchmark" },
  { id: "income", label: "Income" },
  { id: "mf-allocation", label: "MF Allocation" },
  { id: "corporate-actions", label: "Corporate Actions" },
];

export function AnalyticsClient() {
  const [activeTab, setActiveTab] = useState<AnalyticsTab>("xirr");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold tracking-tight text-slate-900 dark:text-slate-50 sm:text-2xl">
          Analytics
        </h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Portfolio analytics computed by the backend from recorded data. All figures show their
          recorded source and freshness; nothing is calculated in the browser.
        </p>
      </div>

      {/* Tab navigation */}
      <nav aria-label="Analytics sections" className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900 overflow-x-auto">
        <ul className="flex min-w-max gap-1 p-1" role="tablist">
          {TABS.map((tab) => (
            <li key={tab.id} role="presentation">
              <button
                role="tab"
                aria-selected={activeTab === tab.id}
                aria-controls={`analytics-panel-${tab.id}`}
                id={`analytics-tab-${tab.id}`}
                onClick={() => setActiveTab(tab.id)}
                className={`min-h-11 px-4 py-2 text-sm font-medium rounded-lg transition-colors whitespace-nowrap ${
                  activeTab === tab.id
                    ? "bg-blue-50 text-blue-800 dark:bg-blue-950 dark:text-blue-200"
                    : "text-slate-700 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100"
                }`}
              >
                {tab.label}
              </button>
            </li>
          ))}
        </ul>
      </nav>

      {/* Tab panels */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div id="analytics-panel-xirr" role="tabpanel" aria-labelledby="analytics-tab-xirr" hidden={activeTab !== "xirr"}>
          <XirrView />
        </div>
        <div id="analytics-panel-twr" role="tabpanel" aria-labelledby="analytics-tab-twr" hidden={activeTab !== "twr"}>
          <TwrView />
        </div>
        <div id="analytics-panel-sip" role="tabpanel" aria-labelledby="analytics-tab-sip" hidden={activeTab !== "sip"}>
          <SipView />
        </div>
        <div id="analytics-panel-cashflow" role="tabpanel" aria-labelledby="analytics-tab-cashflow" hidden={activeTab !== "cashflow"}>
          <CashFlowView />
        </div>
        <div id="analytics-panel-risk" role="tabpanel" aria-labelledby="analytics-tab-risk" hidden={activeTab !== "risk"}>
          <RiskView />
        </div>
        <div id="analytics-panel-benchmark" role="tabpanel" aria-labelledby="analytics-tab-benchmark" hidden={activeTab !== "benchmark"}>
          <BenchmarkComparison />
        </div>
        <div id="analytics-panel-income" role="tabpanel" aria-labelledby="analytics-tab-income" hidden={activeTab !== "income"}>
          <IncomeView />
        </div>
        <div id="analytics-panel-mf-allocation" role="tabpanel" aria-labelledby="analytics-tab-mf-allocation" hidden={activeTab !== "mf-allocation"}>
          <MfAllocation rows={[]} />
        </div>
        <div id="analytics-panel-corporate-actions" role="tabpanel" aria-labelledby="analytics-tab-corporate-actions" hidden={activeTab !== "corporate-actions"}>
          <CorporateActions rows={[]} />
        </div>
      </div>
    </div>
  );
}