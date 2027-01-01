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
import { RefreshPricesButton, useMarketRefresh } from "@/components/dashboard/RefreshPricesButton";
import { ThemeToggle } from "@/components/ThemeToggle";
import { ErrorState, LoadingState } from "@/components/ui/States";
import { ApiError, getHealth, getMe, logout } from "@/lib/api";
import type { UserOut } from "@/lib/types";

type SessionStatus = "checking" | "ready" | "error";

interface NavItem {
  href: string;
  label: string;
  icon: ReactNode;
}

const NAV_ITEMS: NavItem[] = [
  {
    href: "/dashboard",
    label: "Overview",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path d="M3 4.5A1.5 1.5 0 0 1 4.5 3h4A1.5 1.5 0 0 1 10 4.5v4A1.5 1.5 0 0 1 8.5 10h-4A1.5 1.5 0 0 1 3 8.5v-4Zm0 8A1.5 1.5 0 0 1 4.5 11h4a1.5 1.5 0 0 1 1.5 1.5v3A1.5 1.5 0 0 1 8.5 17h-4A1.5 1.5 0 0 1 3 15.5v-3Zm8-8A1.5 1.5 0 0 1 12.5 3h3A1.5 1.5 0 0 1 17 4.5v3A1.5 1.5 0 0 1 15.5 9h-3A1.5 1.5 0 0 1 11 7.5v-3Zm0 8A1.5 1.5 0 0 1 12.5 11h3a1.5 1.5 0 0 1 1.5 1.5v3a1.5 1.5 0 0 1-1.5 1.5h-3a1.5 1.5 0 0 1-1.5-1.5v-3Z" />
      </svg>
    ),
  },
  {
    href: "/dashboard/holdings",
    label: "Holdings",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path
          fillRule="evenodd"
          d="M6.5 3A2.5 2.5 0 0 0 4 5.5V6H3a2 2 0 0 0-2 2v7.5a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-1v-.5A2.5 2.5 0 0 0 13.5 3h-7ZM6 6v-.5A1.5 1.5 0 0 1 7.5 4h5A1.5 1.5 0 0 1 14 5.5V6H6Zm-3 3.5h14V9H3v-.5Z"
          clipRule="evenodd"
        />
      </svg>
    ),
  },
  {
    href: "/dashboard/activity",
    label: "Activity",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path d="M3 5a1 1 0 0 1 1-1h12a1 1 0 1 1 0 2H4a1 1 0 0 1-1-1Zm0 5a1 1 0 0 1 1-1h12a1 1 0 1 1 0 2H4a1 1 0 0 1-1-1Zm1 4a1 1 0 1 0 0 2h8a1 1 0 1 0 0-2H4Z" />
      </svg>
    ),
  },
  {
    href: "/dashboard/analytics",
    label: "Analytics",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path d="M2 11a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v5a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1v-5Zm6-4a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V7Zm6-3a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1h-2a1 1 0 0 1-1-1V4Z" />
      </svg>
    ),
  },
  {
    href: "/dashboard/goals",
    label: "Goals",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path
          fillRule="evenodd"
          d="M10 18a8 8 0 1 0 0-16 8 8 0 0 0 0 16Zm0-3a5 5 0 1 0 0-10 5 5 0 0 0 0 10Zm0-2.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z"
          clipRule="evenodd"
        />
      </svg>
    ),
  },
  {
    href: "/dashboard/reports",
    label: "Reports",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path
          fillRule="evenodd"
          d="M4 3a2 2 0 0 1 2-2h5.586a1 1 0 0 1 .707.293l3.414 3.414A1 1 0 0 1 16 5.414V17a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V3Zm3 6a1 1 0 0 1 1-1h4a1 1 0 1 1 0 2H8a1 1 0 0 1-1-1Zm0 4a1 1 0 0 1 1-1h4a1 1 0 1 1 0 2H8a1 1 0 0 1-1-1Z"
          clipRule="evenodd"
        />
      </svg>
    ),
  },
  {
    href: "/dashboard/connections",
    label: "Connections",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path d="M8.5 5.5a3.5 3.5 0 1 1 7 0c0 1.57-.98 2.91-2.36 3.45a5.52 5.52 0 0 1 3.27 2.32l1.6-1.6a1.25 1.25 0 0 1 1.77 1.77l-2.83 2.83a1.25 1.25 0 0 1-1.77 0l-1.6-1.6A5.5 5.5 0 0 1 8.5 5.5Zm3.5 2a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM2 12.75A2.75 2.75 0 0 1 4.75 10h3.5A2.75 2.75 0 0 1 11 12.75v2.5A2.75 2.75 0 0 1 8.25 18h-3.5A2.75 2.75 0 0 1 2 15.25v-2.5Z" />
      </svg>
    ),
  },
  {
    href: "/dashboard/recurring",
    label: "Recurring",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path d="M10 2a4 4 0 0 0-4 4v1a5 5 0 0 0 5 5h1a5 5 0 0 0 5-5V6a4 4 0 0 0-4-4h-2a2 2 0 0 1-2-2 2 2 0 0 1-2 2h-2Zm0 12a2 2 0 0 0-2-2v-1a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v1a2 2 0 0 0-2 2v2a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-2Z" />
      </svg>
    ),
  },
  {
    href: "/dashboard/liabilities",
    label: "Liabilities",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path d="M10 2a4 4 0 0 0-4 4v1a5 5 0 0 0 5 5h1a5 5 0 0 0 5-5V6a4 4 0 0 0-4-4h-2a2 2 0 0 1-2-2 2 2 0 0 1-2 2h-2Zm0 12a2 2 0 0 0-2-2v-1a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v1a2 2 0 0 0-2 2v2a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-2Z" />
      </svg>
    ),
  },
  {
    href: "/dashboard/esop",
    label: "ESOP",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
        <path
          fillRule="evenodd"
          d="M10 2a3 3 0 0 0-3 3v1H5a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-2V5a3 3 0 0 0-3-3Zm-1 4V5a1 1 0 1 1 2 0v1h-2Z"
          clipRule="evenodd"
        />
      </svg>
    ),
  },
];

function BrandMark() {
  return (
    <span className="flex items-center gap-2.5">
      <span
        aria-hidden="true"
        className="flex h-8 w-8 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm"
      >
        <svg viewBox="0 0 20 20" fill="currentColor" className="h-4.5 w-4.5">
          <path d="M3 16.5a1 1 0 0 1 1-1h1.2l1.6-4.8a1 1 0 0 1 1.9 0l1.5 4.4 2.3-8.6a1 1 0 0 1 1.9-.1l1.7 5.6h.9a1 1 0 1 1 0 2h-1.6a1 1 0 0 1-1-.7l-.9-3-2.4 8.9a1 1 0 0 1-1.9.1l-1.7-5-1 3a1 1 0 0 1-1 .7H4a1 1 0 0 1-1-1Z" />
        </svg>
      </span>
      <span className="text-base font-bold tracking-tight text-slate-900 dark:text-slate-50">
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
    <nav aria-label="Dashboard sections" className="flex flex-col gap-1">
      {NAV_ITEMS.map((item) => {
        const active =
          item.href === "/dashboard"
            ? pathname === "/dashboard"
            : pathname.startsWith(item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            className={`flex min-h-11 items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
              active
                ? "bg-blue-50 text-blue-800 dark:bg-blue-950 dark:text-blue-200"
                : "text-slate-700 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-slate-100"
            }`}
          >
            <span aria-hidden="true" className={active ? "text-blue-700 dark:text-blue-300" : "text-slate-500 dark:text-slate-400"}>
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
  const menuRef = useRef<HTMLDivElement>(null);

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

  useEffect(() => {
    if (open) {
      menuRef.current?.querySelector<HTMLButtonElement>("button")?.focus();
    }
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
        className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white hover:bg-slate-700 dark:bg-slate-200 dark:text-slate-900 dark:hover:bg-white"
      >
        {initials}
      </button>
      {open ? (
        <div
          ref={menuRef}
          role="menu"
          aria-label="Account"
          className="absolute right-0 top-11 z-40 w-64 rounded-lg border border-slate-200 bg-white p-2 shadow-lg dark:border-slate-700 dark:bg-slate-900"
        >
          <p className="truncate px-2 py-1.5 text-sm font-medium text-slate-900 dark:text-slate-100">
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
            className="mt-1 flex min-h-11 w-full items-center rounded-md px-2 text-sm font-medium text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-60 dark:text-red-400 dark:hover:bg-red-950"
          >
            {signingOut ? "Signing out…" : "Sign out"}
          </button>
        </div>
      ) : null}
    </div>
  );
}

/** Authenticated shell: session check, sidebar/header navigation and global actions. */
export function DashboardShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<UserOut | null>(null);
  const [status, setStatus] = useState<SessionStatus>("checking");
  const [error, setError] = useState<string | null>(null);
  const [signingOut, setSigningOut] = useState(false);
  const [dataVersion, setDataVersion] = useState(0);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [fixtureMode, setFixtureMode] = useState<boolean | null>(null);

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

  // Health is informational (fixture banner only); failures stay silent here.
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

  const bumpDataVersion = useCallback(() => {
    setDataVersion((value) => value + 1);
  }, []);

  const marketRefresh = useMarketRefresh(bumpDataVersion);
  const [amountsHidden, setAmountsHidden] = useState(false);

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
      // Navigate to sign-in even if the session had already expired.
    } finally {
      setSigningOut(false);
      router.replace("/sign-in");
    }
  }

  if (status === "checking") {
    return (
      <main id="main-content" className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
        <LoadingState label="Checking your session…" />
      </main>
    );
  }

  if (status === "error" || !user) {
    return (
      <main id="main-content" className="mx-auto max-w-3xl px-4 py-10 sm:px-6 lg:px-8">
        <ErrorState
          title="Unable to load your session"
          message={error ?? "Please try again."}
          onRetry={() => void checkSession()}
        />
      </main>
    );
  }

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
      <div className="min-h-screen bg-slate-100 dark:bg-slate-950">
        {/* Desktop sidebar */}
        <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-slate-200 bg-white px-4 py-5 dark:border-slate-800 dark:bg-slate-900 md:flex">
          <Link
            href="/dashboard"
            className="rounded-md px-1 py-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700"
          >
            <BrandMark />
          </Link>
          <p className="mt-1 px-1 text-xs text-slate-500 dark:text-slate-400">
            Personal portfolio tracker
          </p>
          <div className="mt-6 flex-1">
            <SidebarNav pathname={pathname} />
          </div>
          <div className="border-t border-slate-200 pt-4 dark:border-slate-800">
            <p className="truncate px-1 text-xs font-medium text-slate-700 dark:text-slate-300">
              {user.email}
            </p>
            <button
              type="button"
              onClick={handleSignOut}
              disabled={signingOut}
              className="mt-2 flex min-h-11 w-full items-center justify-center rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-900 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
            >
              {signingOut ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </aside>

        <div className="flex min-h-screen flex-col md:pl-64">
          {/* Header */}
          <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95">
            <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6 lg:px-8">
              <Link
                href="/dashboard"
                aria-label="D-worth home"
                className="rounded-md md:hidden focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700"
              >
                <BrandMark />
              </Link>
              <div className="hidden md:block" aria-hidden="true" />
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={openAddInvestment}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-md bg-blue-600 px-3 py-2 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-700"
                >
                  <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" className="h-4 w-4">
                    <path d="M10.75 4.75a.75.75 0 0 0-1.5 0v4.5h-4.5a.75.75 0 0 0 0 1.5h4.5v4.5a.75.75 0 0 0 1.5 0v-4.5h4.5a.75.75 0 0 0 0-1.5h-4.5v-4.5Z" />
                  </svg>
                  <span className="hidden sm:inline">Add investment</span>
                  <span className="sm:hidden">Add</span>
                </button>
                <RefreshPricesButton variant="header" />
                <ThemeToggle />
                <UserMenu email={user.email} signingOut={signingOut} onSignOut={handleSignOut} />
              </div>
            </div>
          </header>

          <main
            id="main-content"
            className="mx-auto w-full max-w-6xl flex-1 px-4 pb-24 pt-6 sm:px-6 md:pb-10 lg:px-8"
          >
            {children}

            <footer className="mt-10 border-t border-slate-200 pt-4 text-xs text-slate-600 dark:border-slate-800 dark:text-slate-400">
              <p className="flex items-center gap-2">
                Reporting currency INR · Indian stock and mutual-fund prices are end-of-day (EOD),
                not live · D-worth is a personal-use tracker, not investment advice.
                {fixtureMode === true && (
                  <span className="ml-2 text-[10px] font-medium text-slate-400 uppercase tracking-wider">
                    Fixture mode
                  </span>
                )}
              </p>
              <p className="mt-1">
                Signed in as <span className="font-medium text-slate-800 dark:text-slate-200">{user.email}</span> ·
                Base currency {user.base_currency}
              </p>
            </footer>
          </main>
        </div>

        {/* Mobile bottom navigation */}
        <nav
          aria-label="Dashboard sections"
          className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900 md:hidden"
          style={{ paddingBottom: "env(safe-area-inset-bottom)" }}
        >
          <div className="flex overflow-x-auto">
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/dashboard"
                  ? pathname === "/dashboard"
                  : pathname.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={`flex min-h-14 min-w-[4.5rem] flex-1 shrink-0 flex-col items-center justify-center gap-1 whitespace-nowrap px-1 py-2 text-[11px] font-medium ${
                    active
                      ? "text-blue-700 dark:text-blue-300"
                      : "text-slate-600 dark:text-slate-400"
                  }`}
                >
                  {item.icon}
                  {item.label}
                </Link>
              );
            })}
          </div>
        </nav>
      </div>

      {wizardOpen ? <AddInvestmentWizard onClose={() => setWizardOpen(false)} /> : null}
    </DashboardProvider>
  );
}