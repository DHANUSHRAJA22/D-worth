"use client";

import Link from "next/link";
import { useState, type MouseEvent } from "react";

import { BankIconBadge } from "@/components/cards/CardIcons";
import {
  formatCardTitle,
  formatInrAmount,
  formatTierLabel,
  networkLabel,
  pluralize,
  resolveCardImage,
} from "@/lib/cardImages";
import type { CardOut } from "@/lib/types";

export function CardVisualTile({ card }: { card: CardOut }) {
  const imageSrc = resolveCardImage(card.bank_name, card.card_name, card.card_image_path);
  const displayName = formatCardTitle(card.bank_name, card.card_name);
  const [pose, setPose] = useState({ rx: 0, ry: 0, gx: 50, gy: 50, active: false });
  const [flipped, setFlipped] = useState(false);

  function handleMove(e: MouseEvent<HTMLDivElement>) {
    if (flipped) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    setPose({
      rx: (0.5 - py) * 10,
      ry: (px - 0.5) * 12,
      gx: px * 100,
      gy: py * 100,
      active: true,
    });
  }

  function handleLeave() {
    setPose({ rx: 0, ry: 0, gx: 50, gy: 50, active: false });
  }

  const promos = card.offer_count ?? 0;
  const benefits = card.benefit_count ?? 0;
  const total = card.total_offers_count ?? promos + benefits;

  return (
    <div className="group flex flex-col overflow-hidden rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] transition-all duration-300 hover:-translate-y-1 hover:border-emerald-700/50 hover:shadow-xl dark:hover:border-emerald-500/40">
      {/* 3D flippable card stage — transparent backdrop so ZERO black corners peek through SVG rx */}
      <div
        className="dw-perspective relative bg-[var(--dw-surface-subtle)] p-3.5"
        onMouseMove={handleMove}
        onMouseLeave={handleLeave}
      >
        <div
          className="relative aspect-[1.586/1] w-full transition-transform duration-500 ease-out"
          style={{
            transformStyle: "preserve-3d",
            transform: flipped
              ? "rotateY(180deg)"
              : pose.active
                ? `rotateX(${pose.rx}deg) rotateY(${pose.ry}deg) translateZ(10px)`
                : "rotateX(0deg) rotateY(0deg) translateZ(0px)",
          }}
        >
          {/* Front face */}
          <Link
            href={`/dashboard/cards/${card.id}`}
            className="absolute inset-0 block overflow-hidden rounded-[18px] shadow-[0_14px_28px_-12px_rgba(9,14,24,0.42)]"
            style={{ backfaceVisibility: "hidden" }}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={imageSrc}
              alt={displayName}
              className="h-full w-full object-cover"
            />
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 transition-opacity duration-200"
              style={{
                opacity: pose.active && !flipped ? 1 : 0,
                background: `radial-gradient(circle at ${pose.gx}% ${pose.gy}%, rgba(255,255,255,0.22), rgba(212,172,84,0.08) 38%, transparent 62%)`,
              }}
            />
          </Link>

          {/* Back face (quick specs flip) */}
          <div
            className="absolute inset-0 flex flex-col justify-between rounded-[18px] border border-[#2A2F33] bg-[#14181B] p-4 text-[#EDEBE4] shadow-[0_14px_28px_-12px_rgba(9,14,24,0.55)]"
            style={{ backfaceVisibility: "hidden", transform: "rotateY(180deg)" }}
          >
            <div className="flex items-start justify-between gap-2 border-b border-white/10 pb-2">
              <div className="min-w-0">
                <p className="truncate text-xs font-semibold text-white">{displayName}</p>
                <p className="text-[11px] text-[#939A95]">
                  {networkLabel(card.card_network)}
                  {card.category ? `, ${formatTierLabel(card.category)}` : ""}
                </p>
              </div>
              <span className="shrink-0 rounded bg-[#1F2529] px-1.5 py-0.5 text-[10px] font-medium text-[#D4AC54]">
                {card.card_type === "credit" ? "Credit" : "Debit"}
              </span>
            </div>

            <dl className="grid grid-cols-2 gap-2 text-[11px]">
              <div>
                <dt className="text-[#939A95]">Annual fee</dt>
                <dd className="font-semibold tabular-nums text-white">
                  {card.annual_fee ? formatInrAmount(card.annual_fee) : "Check terms"}
                </dd>
              </div>
              <div>
                <dt className="text-[#939A95]">Benefits &amp; promos</dt>
                <dd className="font-semibold text-[#4CD4A4]">
                  {pluralize(total, "item")}
                </dd>
              </div>
              <div>
                <dt className="text-[#939A95]">Statement / Due</dt>
                <dd className="font-medium tabular-nums text-white">
                  {card.statement_day || card.due_day
                    ? `Day ${card.statement_day ?? "—"} / ${card.due_day ?? "—"}`
                    : "Not set"}
                </dd>
              </div>
              <div>
                <dt className="text-[#939A95]">Owner</dt>
                <dd className="truncate font-medium text-white">{card.owner_name}</dd>
              </div>
            </dl>

            <Link
              href={`/dashboard/cards/${card.id}`}
              className="mt-1 inline-flex items-center justify-center rounded-lg bg-[var(--dw-accent)] py-1.5 text-[11px] font-semibold text-white hover:bg-[var(--dw-accent-hover)]"
            >
              Open card details
            </Link>
          </div>
        </div>

        {/* Subtle flip toggle control */}
        <button
          type="button"
          onClick={() => setFlipped((f) => !f)}
          aria-label={flipped ? "Show front of card" : "Flip card for quick details"}
          title={flipped ? "Show front" : "Flip card"}
          className="absolute bottom-5 right-5 z-20 inline-flex h-7 w-7 items-center justify-center rounded-full border border-white/25 bg-black/55 text-white opacity-90 transition-all hover:scale-105 hover:bg-black/80"
        >
          <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" className="h-3.5 w-3.5">
            <path d="M15 8A5 5 0 0 0 5.5 6.5L4 8" />
            <path d="M4 4.5V8h3.5" />
            <path d="M5 12a5 5 0 0 0 9.5 1.5L16 12" />
            <path d="M16 15.5V12h-3.5" />
          </svg>
        </button>
      </div>

      {/* Crisp two-row ledger caption */}
      <Link href={`/dashboard/cards/${card.id}`} className="flex flex-1 flex-col justify-between px-4 py-3.5">
        <div className="flex items-start gap-2.5">
          <BankIconBadge bankName={card.bank_name} size="sm" />
          <div className="min-w-0 flex-1">
            <h3 className="truncate text-sm font-semibold text-slate-900 dark:text-slate-50">
              {displayName}
            </h3>
            <p className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">
              {card.card_type === "credit" ? "Credit" : "Debit"}, {networkLabel(card.card_network)}
              {card.last_four ? `, ending ${card.last_four}` : ""}
            </p>
          </div>
        </div>

        <div className="mt-3.5 flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs dark:border-slate-800">
          <span className="flex items-center gap-1.5 text-slate-600 dark:text-slate-400">
            <span className="font-medium text-slate-800 dark:text-slate-200">
              {card.owner_name}
            </span>
            {card.ownership_type === "friend" ? (
              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 dark:bg-amber-950/70 dark:text-amber-300">
                Friend
              </span>
            ) : null}
            {card.status === "inactive" ? (
              <span className="rounded bg-slate-200 px-1.5 py-0.5 text-[11px] font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-400">
                Inactive
              </span>
            ) : null}
          </span>
          <span className="tabular-nums text-slate-600 dark:text-slate-300">
            {total === 0
              ? "0 offers"
              : promos > 0 && benefits > 0
                ? `${pluralize(total, "offer")} (${promos} promo)`
                : benefits > 0
                  ? pluralize(benefits, "benefit")
                  : pluralize(promos, "offer")}
          </span>
        </div>
      </Link>
    </div>
  );
}
