"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { AddInvestmentWizard } from "@/components/dashboard/AddInvestmentWizard";
import { DashboardProvider } from "@/components/dashboard/DashboardContext";
import {
  RefreshPricesButton,
  useMarketRefresh,
} from "@/components/dashboard/RefreshPricesButton";
import { ThemeToggle } from "@/components/ThemeToggle";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { ApiError, getCalendarBadge, getHealth, getMe, logout } from "@/lib/api";
import type { UserOut } from "@/lib/types";

type SessionStatus = "checking" | "ready" | "error";

interface NavItem {
  href: string;
  label: string;
  shortLabel?: string;
  icon: ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  {
    href: "/dashboard",
    label: "Overview",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <rect x="3" y="3" width="6" height="6" rx="1.5" />
        <rect x="11" y="3" width="6" height="6" rx="1.5" />
        <rect x="3" y="11" width="6" height="6" rx="1.5" />
        <rect x="11" y="11" width="6" height="6" rx="1.5" />
      </svg>
    ),
  },
  {
    href: "/dashboard/holdings",
    label: "Holdings",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <path d="M3 14.5 7.5 10l3.2 3L17 6.5" />
        <path d="M13 6.5h4v4" />
      </svg>
    ),
  },
  {
    href: "/dashboard/activity",
    label: "Activity",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <path d="M3.5 6h13M3.5 10h13M3.5 14h8" />
      </svg>
    ),
  },
  {
    href: "/dashboard/analytics",
    label: "Analytics",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <path d="M4 16v-5M10 16V4M16 16v-8" />
      </svg>
    ),
  },
  {
    href: "/dashboard/goals",
    label: "Goals",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <circle cx="10" cy="10" r="7" />
        <circle cx="10" cy="10" r="3" />
      </svg>
    ),
  },
  {
    href: "/dashboard/reports",
    label: "Reports",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <path d="M5 3h7l3 3v11H5V3Z" />
        <path d="M8 10h4M8 13.5h4" />
      </svg>
    ),
  },
  {
    href: "/dashboard/connections",
    label: "Connections",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <circle cx="6" cy="10" r="2.5" />
        <circle cx="14" cy="6" r="2.5" />
        <circle cx="14" cy="14" r="2.5" />
        <path d="m8.3 8.9 3.4-1.8M8.3 11.1l3.4 1.8" />
      </svg>
    ),
  },
  {
    href: "/dashboard/recurring",
    label: "Recurring",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <path d="M15.5 8A5.5 5.5 0 0 0 6 5.5L4.5 7M4.5 12A5.5 5.5 0 0 0 14 14.5l1.5-1.5" />
        <path d="M4.5 3.5V7H8M15.5 16.5V13H12" />
      </svg>
    ),
  },
  {
    href: "/dashboard/liabilities",
    label: "Liabilities",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <path d="M10 3v14M6 6.5h6.5a2 2 0 1 1 0 4H7.5a2 2 0 1 0 0 4H14" />
      </svg>
    ),
  },
  {
    href: "/dashboard/esop",
    label: "ESOP",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <rect x="3" y="6.5" width="14" height="10" rx="2" />
        <path d="M7 6.5V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1.5" />
      </svg>
    ),
  },
  {
    href: "/dashboard/cards",
    label: "Card Catcher",
    shortLabel: "Cards",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <rect x="2.5" y="4.5" width="15" height="11" rx="2" />
        <path d="M2.5 8.5h15" />
      </svg>
    ),
  },
  {
    href: "/dashboard/money",
    label: "Money Manager",
    shortLabel: "Money",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <path d="M3 6.5A2.5 2.5 0 0 1 5.5 4H16a1 1 0 0 1 1 1v2.5" />
        <rect x="3" y="6.5" width="14" height="9.5" rx="2" />
        <circle cx="13.2" cy="11.2" r="1.2" />
      </svg>
    ),
  },
  {
    href: "/dashboard/decisions",
    label: "Decision Lab",
    shortLabel: "Lab",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-[18px] w-[18px]">
        <path d="M7.5 3h5M8.5 3v4.5L4 15a2 2 0 0 0 1.7 3h8.6a2 2 0 0 0 1.7-3l-4.5-7.5V3" />
        <path d="M6.5 13h7" />
      </svg>
    ),
  },
];

const MOBILE_PRIMARY_HREFS = [
  "/dashboard",
  "/dashboard/holdings",
  "/dashboard/cards",
  "/dashboard/activity",
];

function isRouteActive(pathname: string, href: string) {
  return href === "/dashboard"
    ? pathname === "/dashboard"
    : pathname.startsWith(href);
}

function BrandMark({ compactMobile = false }: { compactMobile?: boolean }) {
  return (
    <span className="flex items-center gap-2.5">
      <span
        aria-hidden="true"
        className="relative flex h-8 w-8 items-center justify-center rounded-lg bg-[#0E1525] text-[#E0B15A] shadow-sm ring-1 ring-[#E0B15A]/30 dark:bg-[#162033]"
      >
        <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4">
          <path d="M4 14.5 8 9l3 3.5L16 5.5" />
        </svg>
      </span>
      <span className={`dw-display whitespace-nowrap text-[17px] font-bold tracking-tight text-slate-900 dark:text-slate-50 ${compactMobile ? "hidden sm:inline" : ""}`}>
        D-worth
      </span>
    </span>
  );
}

function SidebarNav({
  pathname,
  onNavigate,
}: {
  pathname: string;
  onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Dashboard sections" className="flex flex-col gap-0.5">
      {NAV_ITEMS.map((item) => {
        const active = isRouteActive(pathname, item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={`group relative flex min-h-10 items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] font-medium transition-colors ${
              active
                ? "bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                : "text-slate-600 hover:bg-black/5 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-100"
            }`}
          >
            {active ? (
              <span
                aria-hidden="true"
                className="absolute left-0 top-2 bottom-2 w-[3px] rounded-full bg-[var(--dw-accent)] dark:bg-[var(--dw-accent-ink)]"
              />
            ) : null}
            <span
              aria-hidden="true"
              className={
                active
                  ? "text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                  : "text-slate-400 transition-colors group-hover:text-slate-600 dark:text-slate-500 dark:group-hover:text-slate-300"
              }
            >
              {item.icon}
            </span>
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}

function UserMenu({
  email,
  signingOut,
  onSignOut,
}: {
  email: string;
  signingOut: boolean;
  onSignOut: () => void;
}) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    function handlePointerDown(event: MouseEvent | TouchEvent) {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    }
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const initials = email.slice(0, 2).toUpperCase();

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`Account menu for ${email}`}
        className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-slate-300 bg-[#0E1525] text-xs font-semibold text-[#E0B15A] transition-opacity hover:opacity-90 dark:border-slate-700 dark:bg-slate-800"
      >
        {initials}
      </button>
      {open ? (
        <div
          role="menu"
          aria-label="Account"
          className="absolute right-0 top-11 z-40 w-60 rounded-xl border border-slate-200 bg-white p-2 shadow-xl dark:border-slate-700 dark:bg-[#101726]"
        >
          <p className="truncate px-2.5 py-2 text-xs font-medium text-slate-700 dark:text-slate-300">
            {email}
          </p>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onSignOut();
            }}
            disabled={signingOut}
            className="mt-1 flex min-h-10 w-full items-center rounded-lg px-2.5 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-60 dark:text-red-400 dark:hover:bg-red-950/60"
          >
            {signingOut ? "Signing out…" : "Sign out"}
          </button>
        </div>
      ) : null}
    </div>
  );
}

/** Authenticated shell with architectural sidebar and non-overflowing mobile nav drawer. */
export function DashboardShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<UserOut | null>(null);
  const [status, setStatus] = useState<SessionStatus>("checking");
  const [error, setError] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);
  const [dataVersion, setDataVersion] = useState(0);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [fixtureMode, setFixtureMode] = useState<boolean | null>(null);
  const [calendarAttention, setCalendarAttention] = useState(0);

  const checkSession = useCallback(async () => {
    setStatus("checking");
    setError(null);
    try {
      const me = await getMe();
      setUser(me);
      setStatus("ready");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        router.replace("/sign-in");
        return;
      }
      setError(err instanceof Error ? err.message : "Unable to load your session.");
      setStatus("error");
    }
  }, [router]);

  useEffect(() => {
    void checkSession();
  }, [checkSession]);

  useEffect(() => {
    let active = true;
    void getHealth()
      .then((health) => {
        if (active) setFixtureMode(health.fixture_mode);
      })
      .catch(() => {
        if (active) setFixtureMode(null);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (status !== "ready") return;
    let active = true;
    void getCalendarBadge()
      .then((b) => {
        if (active) setCalendarAttention(b.attention_count);
      })
      .catch(() => {
        if (active) setCalendarAttention(0);
      });
    return () => {
      active = false;
    };
  }, [status, dataVersion, pathname]);

  const bumpDataVersion = useCallback(() => {
    setDataVersion((value) => value + 1);
  }, []);

  const marketRefresh = useMarketRefresh(bumpDataVersion);
  const [amountsHidden, setAmountsHidden] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.privacyHidden = amountsHidden ? "true" : "false";
    return () => {
      delete document.documentElement.dataset.privacyHidden;
    };
  }, [amountsHidden]);

  const handleUnauthorized = useCallback(() => {
    router.replace("/sign-in");
  }, [router]);

  const openAddInvestment = useCallback(() => {
    setWizardOpen(true);
  }, []);

  async function handleSignOut() {
    if (signingOut) return;
    setSigningOut(true);
    try {
      await logout();
    } catch {
      // Navigate to sign-in even if session already expired.
    } finally {
      setSigningOut(false);
      router.replace("/sign-in");
    }
  }

  if (status === "checking") {
    return (
      <main id="main-content" className="mx-auto max-w-6xl px-4 py-12 sm:px-6 lg:px-8">
        <LoadingState label="Opening your vault…" />
      </main>
    );
  }

  if (status === "error" || !user) {
    return (
      <main id="main-content" className="mx-auto max-w-2xl px-4 py-12 sm:px-6 lg:px-8">
        <ErrorState
          title="Unable to load your session"
          message={error ?? "Please try again."}
          onRetry={() => void checkSession()}
        />
      </main>
    );
  }

  const primaryMobileItems = MOBILE_PRIMARY_HREFS.map(
    (href) => NAV_ITEMS.find((n) => n.href === href)!,
  );

  return (
    <DashboardProvider
      value={{
        user,
        amountsHidden,
        setAmountsHidden,
        marketRefresh,
        dataVersion,
        bumpDataVersion,
        openAddInvestment,
        handleUnauthorized,
        fixtureMode,
      }}
    >
      <div className="min-h-screen bg-[var(--dw-canvas)]" data-privacy-hidden={amountsHidden ? "true" : "false"}>
        {/* Desktop left rail (solid architectural surface) */}
        <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 flex-col border-r border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-3.5 py-5 md:flex">
          <Link href="/dashboard" className="rounded-lg px-2 py-1">
            <BrandMark />
          </Link>
          <p className="mt-1 px-2 text-xs text-[var(--dw-muted)]">
            Wealth ledger
          </p>

          <div className="mt-6 flex-1 overflow-y-auto">
            <SidebarNav pathname={pathname} />
          </div>

          <div className="border-t border-[var(--dw-border-color)] pt-3.5">
            <p className="truncate px-2 text-xs text-[var(--dw-muted)]">
              {user.email}
            </p>
            <button
              type="button"
              onClick={handleSignOut}
              disabled={signingOut}
              className="mt-2 flex min-h-9 w-full items-center justify-center rounded-lg border border-[var(--dw-border-color)] bg-transparent px-3 text-xs font-medium text-[var(--dw-ink)] transition-colors hover:bg-black/5 disabled:opacity-60 dark:hover:bg-white/5"
            >
              {signingOut ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </aside>

        <div className="flex min-h-screen flex-col md:pl-60">
          {/* Top header */}
          <header className="sticky top-0 z-30 border-b border-[var(--dw-border-color)] bg-[var(--dw-canvas)]">
            <div className="mx-auto flex max-w-6xl items-center justify-between gap-2 px-3 py-3 sm:gap-3 sm:px-6 lg:px-8">
              <Link href="/dashboard" aria-label="D-worth home" className="shrink-0 md:hidden">
                <BrandMark compactMobile />
              </Link>
              <div className="hidden md:block" aria-hidden="true" />
              <div className="flex shrink-0 items-center gap-1 sm:gap-2">
                <button
                  type="button"
                  onClick={openAddInvestment}
                  className="inline-flex min-h-9 items-center gap-1 rounded-lg bg-[var(--dw-accent)] px-2.5 py-1.5 text-xs font-medium text-white shadow-sm transition-colors hover:bg-[var(--dw-accent-hover)] sm:gap-1.5 sm:px-3.5 sm:text-sm"
                >
                  <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="h-3.5 w-3.5">
                    <path d="M10 4v12M4 10h12" />
                  </svg>
                  <span className="hidden sm:inline">Add investment</span>
                  <span className="sm:hidden">Add</span>
                </button>
                <button
                  type="button"
                  onClick={() => setAmountsHidden((v) => !v)}
                  aria-pressed={amountsHidden}
                  aria-label={amountsHidden ? "Show monetary amounts" : "Hide monetary amounts"}
                  title={amountsHidden ? "Show amounts" : "Hide amounts"}
                  className={`inline-flex h-9 w-9 items-center justify-center rounded-md border transition-colors ${
                    amountsHidden
                      ? "border-[var(--dw-accent)] bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
                  }`}
                >
                  {amountsHidden ? (
                    <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4">
                      <path d="M3 3l14 14M8.5 8.5a2.1 2.1 0 0 0 3 3M6.2 6.3C4.3 7.5 3 9.2 2.5 10c1.4 2.4 4.2 5 7.5 5 1.3 0 2.5-.3 3.6-.9M12.2 5.3A8 8 0 0 1 17.5 10c-.4.7-1.1 1.6-2 2.4" />
                    </svg>
                  ) : (
                    <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4">
                      <path d="M2.5 10c1.4-2.8 4.2-5 7.5-5s6.1 2.2 7.5 5c-1.4 2.8-4.2 5-7.5 5s-6.1-2.2-7.5-5Z" />
                      <circle cx="10" cy="10" r="2.2" />
                    </svg>
                  )}
                </button>
                <RefreshPricesButton variant="header" />
                <Link
                  href="/dashboard/calendar"
                  aria-label={
                    calendarAttention > 0
                      ? `Financial Command Calendar (${calendarAttention} upcoming)`
                      : "Financial Command Calendar"
                  }
                  title="Financial Command Calendar"
                  className={`relative inline-flex h-9 w-9 items-center justify-center rounded-md border transition-colors ${
                    pathname.startsWith("/dashboard/calendar")
                      ? "border-[var(--dw-accent)] bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                      : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
                  }`}
                >
                  <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className="h-4.5 w-4.5">
                    <rect x="3" y="4" width="14" height="13" rx="2" />
                    <path d="M7 2.5v3M13 2.5v3M3 8h14" />
                  </svg>
                  {calendarAttention > 0 ? (
                    <span
                      aria-hidden="true"
                      className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-600 px-1 text-[10px] font-bold text-white"
                    >
                      {calendarAttention > 9 ? "9+" : calendarAttention}
                    </span>
                  ) : null}
                </Link>
                <ThemeToggle />
                <UserMenu email={user.email} signingOut={signingOut} onSignOut={handleSignOut} />
              </div>
            </div>
          </header>

          <main
            id="main-content"
            className="dw-sheet-in mx-auto w-full max-w-6xl flex-1 px-4 pb-24 pt-7 sm:px-6 md:pb-12 lg:px-8"
          >
            {children}

            <footer className="mt-12 border-t border-slate-200/80 pt-4 text-xs text-slate-500 dark:border-slate-800/80 dark:text-slate-400">
              <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                <p>
                  Reporting currency {user.base_currency}. Indian stock and mutual-fund prices reflect end-of-day data, not live quotes.
                  {fixtureMode === true ? " Fixture mode active." : ""}
                </p>
                <p className="text-slate-500 dark:text-slate-500">
                  Signed in as {user.email}
                </p>
              </div>
            </footer>
          </main>
        </div>

        {/* Mobile bottom nav: 4 primary destinations + More sheet */}
        <nav
          aria-label="Primary mobile navigation"
          className="fixed inset-x-0 bottom-0 z-30 border-t border-[var(--dw-border-color)] bg-[var(--dw-surface)] md:hidden"
          style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
        >
          <div className="grid grid-cols-5">
            {primaryMobileItems.map((item) => {
              const active = isRouteActive(pathname, item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium transition-colors ${
                    active
                      ? "text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                      : "text-slate-500 dark:text-slate-400"
                  }`}
                >
                  {item.icon}
                  <span>{item.shortLabel ?? item.label}</span>
                </Link>
              );
            })}
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="More sections"
              className="flex min-h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium text-slate-500 dark:text-slate-400"
            >
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" className="h-[18px] w-[18px]">
                <path d="M4 6h12M4 10h12M4 14h12" />
              </svg>
              <span>More</span>
            </button>
          </div>
        </nav>

        {/* Mobile slide-up drawer */}
        {mobileMenuOpen ? (
          <div className="fixed inset-0 z-50 md:hidden" role="dialog" aria-modal="true" aria-label="All sections">
            <div
              className="absolute inset-0 bg-black/65"
              onClick={() => setMobileMenuOpen(false)}
            />
            <div className="absolute inset-x-0 bottom-0 max-h-[82vh] overflow-y-auto rounded-t-2xl border-t border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-4 pb-8 pt-4 shadow-2xl">
              <div className="mb-3 flex items-center justify-between">
                <span className="dw-display text-base font-semibold text-slate-900 dark:text-slate-50">
                  All sections
                </span>
                <button
                  type="button"
                  onClick={() => setMobileMenuOpen(false)}
                  aria-label="Close menu"
                  className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  ✕
                </button>
              </div>
              <SidebarNav
                pathname={pathname}
                onNavigate={() => setMobileMenuOpen(false)}
              />
            </div>
          </div>
        ) : null}
      </div>

      {wizardOpen ? <AddInvestmentWizard onClose={() => setWizardOpen(false)} /> : null}
    </DashboardProvider>
  );
}
