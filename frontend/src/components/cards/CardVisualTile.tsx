"use client";

import Link from "next/link";
import { useState, type MouseEvent } from "react";

import { BankIconBadge } from "@/components/cards/CardIcons";
import {
  formatCardTitle,
  networkLabel,
  pluralize,
  resolveCardImage,
} from "@/lib/cardImages";
import type { CardOut } from "@/lib/types";

export function CardVisualTile({ card }: { card: CardOut }) {
  const imageSrc = resolveCardImage(card.bank_name, card.card_name, card.card_image_path);
  const displayName = formatCardTitle(card.bank_name, card.card_name);
  const [pose, setPose] = useState({ rx: 0, ry: 0, gx: 50, gy: 50, active: false });

  function handleMove(e: MouseEvent<HTMLDivElement>) {
    const rect = e.currentTarget.getBoundingClientRect();
    const px = (e.clientX - rect.left) / rect.width;
    const py = (e.clientY - rect.top) / rect.height;
    setPose({
      rx: (0.5 - py) * 9,
      ry: (px - 0.5) * 11,
      gx: px * 100,
      gy: py * 100,
      active: true,
    });
  }

  function handleLeave() {
    setPose({ rx: 0, ry: 0, gx: 50, gy: 50, active: false });
  }

  return (
    <Link
      href={`/dashboard/cards/${card.id}`}
      className="group flex flex-col overflow-hidden rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] transition-all duration-200 hover:border-emerald-700/50 hover:shadow-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--dw-accent)] dark:hover:border-emerald-500/40"
    >
      {/* Tactile 3D physical card sleeve — zero overlaid text or pills */}
      <div
        className="dw-perspective bg-[var(--dw-surface-subtle)] p-3.5"
        onMouseMove={handleMove}
        onMouseLeave={handleLeave}
      >
        <div
          className="relative aspect-[1.586/1] w-full overflow-hidden rounded-lg bg-slate-950 shadow-[0_12px_26px_-12px_rgba(9,14,24,0.55)] transition-transform duration-200 ease-out will-change-transform"
          style={{
            transform: pose.active
              ? `rotateX(${pose.rx}deg) rotateY(${pose.ry}deg) translateZ(8px)`
              : "rotateX(0deg) rotateY(0deg) translateZ(0px)",
          }}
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
              opacity: pose.active ? 1 : 0,
              background: `radial-gradient(circle at ${pose.gx}% ${pose.gy}%, rgba(255,255,255,0.22), rgba(224,177,90,0.08) 38%, transparent 62%)`,
            }}
          />
        </div>
      </div>

      {/* Crisp two-row ledger caption */}
      <div className="flex flex-1 flex-col justify-between px-4 py-3.5">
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
            {(() => {
              const promos = card.offer_count ?? 0;
              const benefits = card.benefit_count ?? 0;
              const total = card.total_offers_count ?? promos + benefits;
              if (total === 0) return "0 offers";
              if (promos > 0 && benefits > 0) {
                return `${pluralize(total, "offer")} (${promos} promo)`;
              }
              if (benefits > 0) return pluralize(benefits, "benefit");
              return pluralize(promos, "offer");
            })()}
          </span>
        </div>
      </div>
    </Link>
  );
}
