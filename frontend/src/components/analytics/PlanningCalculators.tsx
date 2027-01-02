"use client";

import { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { TiltSurface } from "@/components/ui/TiltSurface";

type CalcMode = "sip" | "emi" | "lumpsum" | "emergency" | "inflation";

const INR = (n: number) =>
  new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(Number.isFinite(n) ? n : 0);

const COMPACT = (n: number) => {
  if (!Number.isFinite(n)) return "₹0";
  if (Math.abs(n) >= 1_00_00_000) return `₹${(n / 1_00_00_000).toFixed(1)}Cr`;
  if (Math.abs(n) >= 1_00_000) return `₹${(n / 1_00_000).toFixed(1)}L`;
  if (Math.abs(n) >= 1_000) return `₹${(n / 1_000).toFixed(0)}k`;
  return `₹${Math.round(n)}`;
};

const TOOLTIP_STYLE = {
  backgroundColor: "#111416",
  border: "1px solid #2A2E31",
  borderRadius: "8px",
  color: "#EDEBE4",
  fontSize: "12px",
};

export function PlanningCalculators() {
  const [mode, setMode] = useState<CalcMode>("sip");

  return (
    <div className="space-y-6 p-5 sm:p-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="dw-display text-xl font-semibold tracking-tight text-[var(--dw-ink)]">
            Financial planning calculators
          </h2>
          <p className="mt-1 text-sm text-[var(--dw-muted)]">
            Interactive day-to-day calculators for SIPs, loans, FDs, emergency reserves, and inflation.
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ["sip", "SIP"],
              ["emi", "Loan EMI"],
              ["lumpsum", "FD / Lumpsum"],
              ["emergency", "Emergency Fund"],
              ["inflation", "Inflation"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setMode(id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                mode === id
                  ? "bg-[var(--dw-accent)] text-white"
                  : "bg-[var(--dw-surface-subtle)] text-[var(--dw-ink)] hover:opacity-85"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {mode === "sip" ? <SipCalculator /> : null}
      {mode === "emi" ? <EmiCalculator /> : null}
      {mode === "lumpsum" ? <LumpsumCalculator /> : null}
      {mode === "emergency" ? <EmergencyCalculator /> : null}
      {mode === "inflation" ? <InflationCalculator /> : null}
    </div>
  );
}

function InputField({
  label,
  value,
  onChange,
  min,
  max,
  step = "1",
  suffix,
}: {
  label: string;
  value: number;
  onChange: (val: number) => void;
  min: number;
  max: number;
  step?: string;
  suffix?: string;
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2 text-xs">
        <label className="font-medium text-[var(--dw-ink)]">{label}</label>
        <span className="font-semibold tabular-nums text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
          {suffix === "₹" ? INR(value) : `${value}${suffix ?? ""}`}
        </span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-[#16805f]"
      />
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => {
          const n = Number(e.target.value);
          if (Number.isFinite(n)) onChange(Math.max(min, n));
        }}
        className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm tabular-nums dark:border-slate-700 dark:bg-slate-800"
      />
    </div>
  );
}

function MetricBox({
  label,
  value,
  accent = false,
}: {
  label: string;
  value: string;
  accent?: boolean;
}) {
  return (
    <div className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)]/60 p-4">
      <p className="text-xs text-[var(--dw-muted)]">{label}</p>
      <p
        className={`mt-1 text-lg font-semibold tabular-nums ${
          accent
            ? "text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
            : "text-[var(--dw-ink)]"
        }`}
      >
        {value}
      </p>
    </div>
  );
}

function SipCalculator() {
  const [monthly, setMonthly] = useState(10000);
  const [rate, setRate] = useState(12);
  const [years, setYears] = useState(10);

  const calc = useMemo(() => {
    const i = rate / 12 / 100;
    const n = years * 12;
    const invested = monthly * n;
    const total = i > 0 ? monthly * ((Math.pow(1 + i, n) - 1) / i) * (1 + i) : invested;
    const returns = total - invested;
    const yearly = Array.from({ length: years }, (_, idx) => {
      const y = idx + 1;
      const m = y * 12;
      const invY = monthly * m;
      const valY = i > 0 ? monthly * ((Math.pow(1 + i, m) - 1) / i) * (1 + i) : invY;
      return { year: `Y${y}`, invested: Math.round(invY), returns: Math.round(valY - invY) };
    });
    return { invested, returns, total, yearly };
  }, [monthly, rate, years]);

  const pieData = [
    { name: "Invested", value: Math.round(calc.invested), color: "#334155" },
    { name: "Est. returns", value: Math.max(0, Math.round(calc.returns)), color: "#16805f" },
  ];

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-5 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-5">
        <InputField label="Monthly SIP amount" value={monthly} onChange={setMonthly} min={500} max={250000} step="500" suffix="₹" />
        <InputField label="Expected return (p.a.)" value={rate} onChange={setRate} min={1} max={30} step="0.5" suffix="%" />
        <InputField label="Investment period" value={years} onChange={setYears} min={1} max={40} suffix=" yrs" />
      </div>

      <div className="space-y-5 lg:col-span-7">
        <div className="grid gap-3 sm:grid-cols-3">
          <MetricBox label="Invested amount" value={INR(calc.invested)} />
          <MetricBox label="Estimated returns" value={INR(calc.returns)} accent />
          <MetricBox label="Total value" value={INR(calc.total)} accent />
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
            <p className="mb-2 text-xs font-semibold text-[var(--dw-ink)]">Breakdown</p>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={pieData} dataKey="value" innerRadius={48} outerRadius={76} paddingAngle={3} stroke="none">
                    {pieData.map((d) => (
                      <Cell key={d.name} fill={d.color} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => INR(Number(v))} />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </TiltSurface>

          <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
            <p className="mb-2 text-xs font-semibold text-[var(--dw-ink)]">Yearly growth</p>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={calc.yearly}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
                  <XAxis dataKey="year" tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} />
                  <YAxis tickFormatter={COMPACT} tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} width={52} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => INR(Number(v))} />
                  <Bar dataKey="invested" stackId="a" fill="#334155" name="Invested" radius={[0, 0, 0, 0]} />
                  <Bar dataKey="returns" stackId="a" fill="#16805f" name="Returns" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </TiltSurface>
        </div>
      </div>
    </div>
  );
}

function EmiCalculator() {
  const [principal, setPrincipal] = useState(2500000);
  const [rate, setRate] = useState(8.75);
  const [years, setYears] = useState(15);

  const calc = useMemo(() => {
    const r = rate / 12 / 100;
    const n = years * 12;
    const emi = r > 0 ? (principal * r * Math.pow(1 + r, n)) / (Math.pow(1 + r, n) - 1) : principal / n;
    const totalPayable = emi * n;
    const totalInterest = totalPayable - principal;

    let balance = principal;
    const yearly: Array<{ year: string; principal: number; interest: number }> = [];
    for (let y = 1; y <= years; y++) {
      let yPrin = 0;
      let yInt = 0;
      for (let m = 0; m < 12; m++) {
        const interest = balance * r;
        const prin = Math.min(balance, emi - interest);
        yInt += interest;
        yPrin += prin;
        balance = Math.max(0, balance - prin);
      }
      yearly.push({ year: `Y${y}`, principal: Math.round(yPrin), interest: Math.round(yInt) });
    }
    return { emi, totalInterest, totalPayable, yearly };
  }, [principal, rate, years]);

  const pieData = [
    { name: "Principal", value: Math.round(principal), color: "#16805f" },
    { name: "Total interest", value: Math.max(0, Math.round(calc.totalInterest)), color: "#d4ac54" },
  ];

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-5 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-5">
        <InputField label="Loan amount" value={principal} onChange={setPrincipal} min={50000} max={20000000} step="50000" suffix="₹" />
        <InputField label="Interest rate (p.a.)" value={rate} onChange={setRate} min={1} max={24} step="0.05" suffix="%" />
        <InputField label="Loan tenure" value={years} onChange={setYears} min={1} max={30} suffix=" yrs" />
      </div>

      <div className="space-y-5 lg:col-span-7">
        <div className="grid gap-3 sm:grid-cols-3">
          <MetricBox label="Monthly EMI" value={INR(calc.emi)} accent />
          <MetricBox label="Total interest" value={INR(calc.totalInterest)} />
          <MetricBox label="Total payable" value={INR(calc.totalPayable)} />
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
            <p className="mb-2 text-xs font-semibold text-[var(--dw-ink)]">Principal vs interest</p>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={pieData} dataKey="value" innerRadius={48} outerRadius={76} paddingAngle={3} stroke="none">
                    {pieData.map((d) => (
                      <Cell key={d.name} fill={d.color} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => INR(Number(v))} />
                  <Legend wrapperStyle={{ fontSize: "12px" }} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </TiltSurface>

          <TiltSurface intensity={4} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
            <p className="mb-2 text-xs font-semibold text-[var(--dw-ink)]">Annual repayment split</p>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={calc.yearly}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
                  <XAxis dataKey="year" tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} />
                  <YAxis tickFormatter={COMPACT} tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} width={52} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => INR(Number(v))} />
                  <Bar dataKey="principal" stackId="a" fill="#16805f" name="Principal" />
                  <Bar dataKey="interest" stackId="a" fill="#d4ac54" name="Interest" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </TiltSurface>
        </div>
      </div>
    </div>
  );
}

function LumpsumCalculator() {
  const [principal, setPrincipal] = useState(500000);
  const [rate, setRate] = useState(7.25);
  const [years, setYears] = useState(5);
  const [compounding, setCompounding] = useState(4); // Quarterly (Indian bank FD default)

  const calc = useMemo(() => {
    const r = rate / 100;
    const total = principal * Math.pow(1 + r / compounding, compounding * years);
    const interest = total - principal;
    const curve = Array.from({ length: years + 1 }, (_, y) => ({
      year: `Y${y}`,
      value: Math.round(principal * Math.pow(1 + r / compounding, compounding * y)),
    }));
    return { total, interest, curve };
  }, [principal, rate, years, compounding]);

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-5 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-5">
        <InputField label="Deposit / lumpsum" value={principal} onChange={setPrincipal} min={10000} max={10000000} step="10000" suffix="₹" />
        <InputField label="Annual rate (p.a.)" value={rate} onChange={setRate} min={1} max={25} step="0.25" suffix="%" />
        <InputField label="Tenure" value={years} onChange={setYears} min={1} max={30} suffix=" yrs" />
        <div>
          <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">Compounding</label>
          <select
            value={compounding}
            onChange={(e) => setCompounding(Number(e.target.value))}
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
          >
            <option value={4}>Quarterly (Indian FD)</option>
            <option value={1}>Annually</option>
            <option value={2}>Half-yearly</option>
            <option value={12}>Monthly</option>
          </select>
        </div>
      </div>

      <div className="space-y-5 lg:col-span-7">
        <div className="grid gap-3 sm:grid-cols-3">
          <MetricBox label="Principal" value={INR(principal)} />
          <MetricBox label="Interest earned" value={INR(calc.interest)} accent />
          <MetricBox label="Maturity value" value={INR(calc.total)} accent />
        </div>

        <TiltSurface intensity={3.5} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
          <p className="mb-2 text-xs font-semibold text-[var(--dw-ink)]">Compounding growth curve</p>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={calc.curve}>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
                <XAxis dataKey="year" tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis tickFormatter={COMPACT} tick={{ fontSize: 11, fill: "#64748b" }} axisLine={false} tickLine={false} width={56} />
                <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => INR(Number(v))} />
                <Area type="monotone" dataKey="value" stroke="#16805f" strokeWidth={2.5} fill="#16805f" fillOpacity={0.18} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </TiltSurface>
      </div>
    </div>
  );
}

function EmergencyCalculator() {
  const [expenses, setExpenses] = useState(45000);
  const [months, setMonths] = useState(6);
  const [saved, setSaved] = useState(120000);
  const [monthlySave, setMonthlySave] = useState(15000);

  const target = expenses * months;
  const gap = Math.max(0, target - saved);
  const pct = target > 0 ? Math.min(100, (saved / target) * 100) : 0;
  const monthsToGo = gap > 0 && monthlySave > 0 ? Math.ceil(gap / monthlySave) : 0;

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-5 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-5">
        <InputField label="Monthly essential expenses" value={expenses} onChange={setExpenses} min={5000} max={500000} step="5000" suffix="₹" />
        <InputField label="Target runway" value={months} onChange={setMonths} min={3} max={24} suffix=" mo" />
        <InputField label="Already saved" value={saved} onChange={setSaved} min={0} max={5000000} step="10000" suffix="₹" />
        <InputField label="Monthly contribution" value={monthlySave} onChange={setMonthlySave} min={1000} max={250000} step="1000" suffix="₹" />
      </div>

      <div className="space-y-5 lg:col-span-7">
        <div className="grid gap-3 sm:grid-cols-3">
          <MetricBox label="Target fund" value={INR(target)} />
          <MetricBox label="Remaining gap" value={INR(gap)} accent={gap === 0} />
          <MetricBox label="Time to reach" value={gap === 0 ? "Complete" : `${monthsToGo} months`} accent />
        </div>

        <TiltSurface intensity={3} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-6">
          <div className="flex items-center justify-between text-sm">
            <span className="font-semibold text-[var(--dw-ink)]">Reserve progress</span>
            <span className="font-semibold tabular-nums text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
              {pct.toFixed(1)}%
            </span>
          </div>
          <div className="mt-3 h-4 w-full overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
            <div
              className="h-full rounded-full bg-[#16805f] transition-all duration-300"
              style={{ width: `${pct}%` }}
            />
          </div>
          <p className="mt-4 text-xs text-[var(--dw-muted)]">
            Keep emergency funds in liquid instruments (savings account, sweep-in FD, or liquid mutual funds) rather than volatile equities.
          </p>
        </TiltSurface>
      </div>
    </div>
  );
}

function InflationCalculator() {
  const [cost, setCost] = useState(100000);
  const [inflation, setInflation] = useState(6);
  const [years, setYears] = useState(10);

  const calc = useMemo(() => {
    const r = inflation / 100;
    const future = cost * Math.pow(1 + r, years);
    const purchasingPower = cost / Math.pow(1 + r, years);
    const bars = Array.from({ length: years }, (_, i) => ({
      year: `Y${i + 1}`,
      cost: Math.round(cost * Math.pow(1 + r, i + 1)),
    }));
    return { future, purchasingPower, bars };
  }, [cost, inflation, years]);

  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className="space-y-5 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5 lg:col-span-5">
        <InputField label="Current cost" value={cost} onChange={setCost} min={1000} max={10000000} step="5000" suffix="₹" />
        <InputField label="Expected inflation (p.a.)" value={inflation} onChange={setInflation} min={1} max={15} step="0.5" suffix="%" />
        <InputField label="Years ahead" value={years} onChange={setYears} min={1} max={35} suffix=" yrs" />
      </div>

      <div className="space-y-5 lg:col-span-7">
        <div className="grid gap-3 sm:grid-cols-2">
          <MetricBox label={`Future cost in ${years} yrs`} value={INR(calc.future)} accent />
          <MetricBox label={`Today's value of ${INR(cost)}`} value={INR(calc.purchasingPower)} />
        </div>

        <TiltSurface intensity={3.5} className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4">
          <p className="mb-2 text-xs font-semibold text-[var(--dw-ink)]">Projected cost escalation</p>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={calc.bars}>
                <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" strokeOpacity={0.2} />
                <XAxis dataKey="year" tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} />
                <YAxis tickFormatter={COMPACT} tick={{ fontSize: 10, fill: "#64748b" }} axisLine={false} tickLine={false} width={56} />
                <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => INR(Number(v))} />
                <Bar dataKey="cost" fill="#d4ac54" name="Projected cost" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </TiltSurface>
      </div>
    </div>
  );
}
