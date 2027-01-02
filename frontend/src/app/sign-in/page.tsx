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
      className="flex min-h-screen flex-col bg-[var(--dw-canvas)] lg:grid lg:grid-cols-12"
    >
      {/* Classic solid charcoal vault panel (zero glowing orbs, zero blur, zero purple/blue gradients) */}
      <div className="relative hidden flex-col justify-between overflow-hidden border-r border-[#24292D] bg-[#0E1113] p-12 text-[#EDEBE4] lg:col-span-6 lg:flex">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#181C1F] text-[#D4AC54] ring-1 ring-[#D4AC54]/30">
            <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4.5 w-4.5">
              <path d="M4 14.5 8 9l3 3.5L16 5.5" />
            </svg>
          </span>
          <span className="dw-display text-xl font-semibold tracking-tight">D-worth</span>
        </div>

        {/* Calm 3D stacked ledger plate */}
        <div className="dw-perspective my-10 flex items-center justify-center">
          <div className="dw-float-slow dw-preserve-3d relative h-56 w-80">
            <div
              className="absolute inset-0 rounded-2xl border border-[#2A3035] bg-[#161A1D] p-5 shadow-2xl"
              style={{ transform: "translateZ(-36px) translateY(20px) translateX(18px)" }}
            />
            <div
              className="absolute inset-0 rounded-2xl border border-[#D4AC54]/30 bg-[#121618] p-6 shadow-[0_28px_60px_-18px_rgba(0,0,0,0.9)]"
              style={{ transform: "translateZ(0px)" }}
            >
              <div className="flex items-center justify-between text-xs text-[#939A95]">
                <span>Consolidated wealth</span>
                <span className="font-medium text-[#D4AC54]">INR</span>
              </div>
              <p className="dw-display mt-5 text-3xl font-medium tracking-tight text-white">
                Private ledger
              </p>
              <p className="mt-2 text-xs leading-relaxed text-[#939A95]">
                Equities, mutual funds, ESOPs, liabilities, and Card Catcher stored locally.
              </p>
              <div className="mt-8 flex items-center justify-between border-t border-white/10 pt-3 text-[11px] text-[#939A95]">
                <span>End-of-day provenance</span>
                <span className="font-medium text-[#4CD4A4]">PostgreSQL</span>
              </div>
            </div>
          </div>
        </div>

        <p className="text-xs text-[#939A95]">
          Self-hosted personal ledger. No third-party credentials stored.
        </p>
      </div>

      {/* Sign-in form column */}
      <div className="flex flex-1 flex-col justify-center px-6 py-12 lg:col-span-6 lg:px-16">
        <div className="mx-auto w-full max-w-sm">
          <div className="mb-8 flex items-center justify-between">
            <div className="flex items-center gap-2.5 lg:hidden">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#121517] text-[#D4AC54]">
                <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4">
                  <path d="M4 14.5 8 9l3 3.5L16 5.5" />
                </svg>
              </span>
              <span className="dw-display text-lg font-semibold text-[var(--dw-ink)]">
                D-worth
              </span>
            </div>
            <div className="ml-auto">
              <ThemeToggle />
            </div>
          </div>

          <h1 className="dw-display text-3xl font-semibold tracking-tight text-[var(--dw-ink)]">
            Sign in
          </h1>
          <p className="mt-1.5 text-sm text-[var(--dw-muted)]">
            Access your local D-worth wealth vault.
          </p>

          <div className="mt-6 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-6 shadow-sm">
            <SignInForm />
          </div>
        </div>
      </div>
    </main>
  );
}
