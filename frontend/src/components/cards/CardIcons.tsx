"use client";

/** Crisp local SVG bank & merchant icon badges for Card Catcher (zero external URLs). */

const BANK_COLORS: Record<string, { bg: string; fg: string; abbr: string }> = {
  hdfc: { bg: "bg-[#004C8F]", fg: "text-white", abbr: "HD" },
  icici: { bg: "bg-[#B02A30]", fg: "text-white", abbr: "IC" },
  sbi: { bg: "bg-[#1A56DB]", fg: "text-white", abbr: "SB" },
  axis: { bg: "bg-[#97144D]", fg: "text-white", abbr: "AX" },
  kotak: { bg: "bg-[#C8102E]", fg: "text-white", abbr: "KT" },
  idfc: { bg: "bg-[#9D1C2C]", fg: "text-white", abbr: "ID" },
  indusind: { bg: "bg-[#7C2D12]", fg: "text-amber-100", abbr: "IN" },
  federal: { bg: "bg-[#1E3A8A]", fg: "text-yellow-300", abbr: "FB" },
  yes: { bg: "bg-[#0055B8]", fg: "text-white", abbr: "YB" },
  au: { bg: "bg-[#6B21A8]", fg: "text-orange-200", abbr: "AU" },
  hsbc: { bg: "bg-[#DB0011]", fg: "text-white", abbr: "HS" },
  rbl: { bg: "bg-[#1E3A8A]", fg: "text-white", abbr: "RB" },
  amex: { bg: "bg-[#047857]", fg: "text-white", abbr: "AX" },
  american: { bg: "bg-[#047857]", fg: "text-white", abbr: "AM" },
  onecard: { bg: "bg-zinc-900", fg: "text-sky-300", abbr: "1C" },
  slice: { bg: "bg-violet-700", fg: "text-white", abbr: "SL" },
  standard: { bg: "bg-[#0F766E]", fg: "text-white", abbr: "SC" },
  bob: { bg: "bg-[#EA580C]", fg: "text-white", abbr: "BB" },
  baroda: { bg: "bg-[#EA580C]", fg: "text-white", abbr: "BB" },
  pnb: { bg: "bg-[#881337]", fg: "text-yellow-200", abbr: "PN" },
  canara: { bg: "bg-[#0284C7]", fg: "text-yellow-200", abbr: "CN" },
};

export function BankIconBadge({
  bankName,
  size = "md",
}: {
  bankName: string;
  size?: "sm" | "md";
}) {
  const key = bankName.toLowerCase();
  const match = Object.entries(BANK_COLORS).find(([k]) => key.includes(k));
  const style = match?.[1] ?? {
    bg: "bg-blue-700",
    fg: "text-white",
    abbr: bankName.slice(0, 2).toUpperCase(),
  };
  const dim = size === "sm" ? "h-7 w-7 text-[10px]" : "h-9 w-9 text-xs";

  return (
    <span
      aria-hidden="true"
      className={`inline-flex shrink-0 items-center justify-center rounded-lg font-bold tracking-tight shadow-sm ring-1 ring-white/15 ${dim} ${style.bg} ${style.fg}`}
    >
      {style.abbr}
    </span>
  );
}

export function MerchantIconBadge({
  merchant,
  category,
}: {
  merchant?: string | null;
  category?: string | null;
}) {
  const text = `${merchant ?? ""} ${category ?? ""}`.toLowerCase();

  if (text.includes("amazon")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#232F3E] text-[11px] font-bold text-[#FF9900] shadow-sm">
        Az
      </span>
    );
  }
  if (text.includes("flipkart")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#2874F0] text-[11px] font-black text-[#FFE500] shadow-sm">
        fk
      </span>
    );
  }
  if (text.includes("swiggy")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#FC8019] text-[11px] font-black text-white shadow-sm">
        Sw
      </span>
    );
  }
  if (text.includes("zomato")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#E23744] text-[11px] font-black text-white shadow-sm">
        Z
      </span>
    );
  }
  if (text.includes("myntra")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#E72744] text-[11px] font-bold text-white shadow-sm">
        My
      </span>
    );
  }
  if (text.includes("bookmyshow") || text.includes("pvr") || text.includes("movie")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-rose-600 text-white shadow-sm" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
          <rect x="3" y="6" width="18" height="12" rx="2" />
          <path d="M8 6v12M16 6v12" />
        </svg>
      </span>
    );
  }
  if (text.includes("bigbasket") || text.includes("blinkit") || text.includes("grocery")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-emerald-600 text-white shadow-sm" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
          <path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z" />
          <path d="M3 6h18" />
        </svg>
      </span>
    );
  }
  if (text.includes("fuel") || text.includes("petrol")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-600 text-white shadow-sm" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
          <path d="M3 22h12M6 22V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v18" />
          <path d="M14 10h2a2 2 0 0 1 2 2v4a2 2 0 0 0 2 2v0a2 2 0 0 0 2-2V9l-3-3" />
        </svg>
      </span>
    );
  }
  if (text.includes("lounge") || text.includes("flight") || text.includes("travel") || text.includes("hotel")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sky-600 text-white shadow-sm" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
          <path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2Z" />
        </svg>
      </span>
    );
  }
  if (text.includes("dining") || text.includes("food") || text.includes("dineout")) {
    return (
      <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-orange-600 text-white shadow-sm" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
          <path d="M3 2v7c0 1.1.9 2 2 2h4a2 2 0 0 0 2-2V2M7 2v20M21 15V2a5 5 0 0 0-5 5v6c0 1.1.9 2 2 2h3Zm0 0v7" />
        </svg>
      </span>
    );
  }
  return (
    <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-600/90 text-white shadow-sm" aria-hidden="true">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
        <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z" />
        <line x1="7" y1="7" x2="7.01" y2="7" />
      </svg>
    </span>
  );
}
