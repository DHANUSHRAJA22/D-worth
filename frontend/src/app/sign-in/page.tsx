import type { Metadata } from "next";

import { SignInForm } from "@/components/SignInForm";
import { ThemeToggle } from "@/components/ThemeToggle";

export const metadata: Metadata = {
  title: "Sign in · D-worth",
};

export default function SignInPage() {
  return (
    <main
      id="main-content"
      className="flex min-h-screen items-center justify-center bg-slate-100 px-4 py-12 dark:bg-slate-950"
    >
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center justify-center gap-3">
          <span
            aria-hidden="true"
            className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm"
          >
            <svg viewBox="0 0 20 20" fill="currentColor" className="h-5 w-5">
              <path d="M3 16.5a1 1 0 0 1 1-1h1.2l1.6-4.8a1 1 0 0 1 1.9 0l1.5 4.4 2.3-8.6a1 1 0 0 1 1.9-.1l1.7 5.6h.9a1 1 0 1 1 0 2h-1.6a1 1 0 0 1-1-.7l-.9-3-2.4 8.9a1 1 0 0 1-1.9.1l-1.7-5-1 3a1 1 0 0 1-1 .7H4a1 1 0 0 1-1-1Z" />
            </svg>
          </span>
          <div>
            <p className="text-sm font-semibold tracking-wide text-blue-800 uppercase dark:text-blue-300">
              D-worth
            </p>
            <h1 className="text-xl font-bold text-slate-900 dark:text-slate-50">Sign in</h1>
          </div>
          <div className="ml-auto">
            <ThemeToggle />
          </div>
        </div>
        <p className="mb-4 text-center text-sm text-slate-700 dark:text-slate-300">
          Personal wealth and portfolio tracking.
        </p>
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <SignInForm />
        </div>
        <p className="mt-4 text-center text-xs text-slate-600 dark:text-slate-400">
          Accounts are provisioned locally by an operator. There is no self-registration.
        </p>
      </div>
    </main>
  );
}