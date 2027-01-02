"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

const TABS = [
  { href: "/dashboard/cards", label: "Cards" },
  { href: "/dashboard/cards/offers", label: "Offers" },
  { href: "/dashboard/cards/friends", label: "Circle" },
  { href: "/dashboard/cards/finder", label: "Best card" },
];

export function CardCatcherHeader({ action }: { action?: ReactNode }) {
  const pathname = usePathname();

  return (
    <header className="mb-6 space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="max-w-xl">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-50">
            Card Catcher
          </h1>
          <p className="mt-1 text-sm leading-relaxed text-slate-600 dark:text-slate-400">
            Keep track of your cards and your circle&apos;s cards, review benefits, and pick the best one before you pay.
          </p>
        </div>
        {action ? <div className="shrink-0">{action}</div> : null}
      </div>

      <nav
        aria-label="Card Catcher sections"
        className="flex flex-wrap gap-1 border-b border-slate-200 dark:border-slate-800"
      >
        {TABS.map((tab) => {
          const active =
            tab.href === "/dashboard/cards"
              ? pathname === "/dashboard/cards"
              : pathname.startsWith(tab.href);
          return (
            <Link
              key={tab.href}
              href={tab.href}
              aria-current={active ? "page" : undefined}
              className={`-mb-px whitespace-nowrap border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors sm:px-4 ${
                active
                  ? "border-blue-600 text-blue-700 dark:border-blue-400 dark:text-blue-300"
                  : "border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900 dark:text-slate-400 dark:hover:border-slate-700 dark:hover:text-slate-100"
              }`}
            >
              {tab.label}
            </Link>
          );
        })}
      </nav>
    </header>
  );
}
