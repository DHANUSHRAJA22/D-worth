"use client";

import { useCallback, useEffect, useState } from "react";

import { KaruMascotSvg } from "@/components/money/AnimeCompanion";
import { MoneyNavHeader } from "@/components/money/MoneyNavHeader";
import { TransactionFormModal } from "@/components/money/TransactionFormModal";
import { ErrorState, LoadingState } from "@/components/ui/States";
import {
  getMMCategories,
  getMMOverview,
  updateMMPreferences,
} from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import type {
  MMAccessory,
  MMCategoryOut,
  MMCompanionMood,
  MMOverviewOut,
  MMTxType,
} from "@/lib/types";

const ALL_MOODS: { mood: MMCompanionMood; label: string; trigger: string }[] = [
  { mood: "happy", label: "Happy", trigger: "Balanced & within budgets" },
  { mood: "encouraging", label: "Encouraging", trigger: "Prompting first savings" },
  { mood: "worried", label: "Worried", trigger: "Budget past 80%" },
  { mood: "sad", label: "Sad", trigger: "Budget exceeded 100%" },
  { mood: "celebrating", label: "Celebrating", trigger: "25%+ savings or goal done" },
  { mood: "thinking", label: "Thinking", trigger: "Fresh cycle ready" },
  { mood: "sleeping", label: "Sleeping", trigger: "Quiet / resting" },
];

export default function CompanionPage() {
  const [data, setData] = useState<MMOverviewOut | null>(null);
  const [categories, setCategories] = useState<MMCategoryOut[]>([]);
  const [previewMood, setPreviewMood] = useState<MMCompanionMood | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [modalType, setModalType] = useState<MMTxType>("expense");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, cats] = await Promise.all([getMMOverview(), getMMCategories()]);
      setData(ov);
      setCategories(cats);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load companion.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !data) return <LoadingState label="Waking Karu…" />;
  if (error || !data) {
    return (
      <ErrorState
        title="Unable to load companion"
        message={error ?? "Please retry."}
        onRetry={() => void load()}
      />
    );
  }

  const c = data.companion;
  const displayedMood = previewMood ?? c.mood;

  return (
    <div className="space-y-6">
      <MoneyNavHeader
        title="Karu & Achievements"
        subtitle="Your animated finance companion reacts strictly to real recorded habits, never fake activity."
        onQuickExpense={() => {
          setModalType("expense");
          setModalOpen(true);
        }}
        onAddTransaction={() => {
          setModalType("savings");
          setModalOpen(true);
        }}
      />

      {/* Hero Stage */}
      <section className="grid gap-5 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-6 lg:grid-cols-12">
        <div className="flex flex-col items-center justify-center rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-6 lg:col-span-4">
          <KaruMascotSvg
            mood={displayedMood}
            accessory={c.active_accessory}
            size={150}
          />
          <p className="mt-3 text-xs font-medium text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
            {previewMood ? `Previewing: ${humanize(previewMood)}` : `Live mood: ${humanize(c.mood)}`}
          </p>
          {previewMood ? (
            <button
              type="button"
              onClick={() => setPreviewMood(null)}
              className="mt-1 text-[11px] text-[var(--dw-muted)] hover:underline"
            >
              Return to live mood
            </button>
          ) : null}
        </div>

        <div className="flex flex-col justify-between space-y-4 lg:col-span-8">
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="dw-display text-2xl font-semibold text-slate-900 dark:text-slate-50">
                Level {c.level} · {c.streak_days}-day tracking streak
              </h2>
              <div className="flex gap-2 text-xs">
                <button
                  type="button"
                  onClick={() =>
                    void updateMMPreferences({ companion_enabled: !c.enabled, dismiss_hours: 0 }).then(load)
                  }
                  className="rounded-lg border border-[var(--dw-border-color)] px-3 py-1.5 font-medium text-[var(--dw-ink)]"
                >
                  {c.enabled ? "Hide on Overview" : "Show on Overview"}
                </button>
                <button
                  type="button"
                  onClick={() =>
                    void updateMMPreferences({ companion_muted: !c.muted }).then(load)
                  }
                  className="rounded-lg border border-[var(--dw-border-color)] px-3 py-1.5 font-medium text-[var(--dw-ink)]"
                >
                  {c.muted ? "Unmute" : "Mute"}
                </button>
              </div>
            </div>
            <p className="mt-2 text-sm text-[var(--dw-ink)]">{c.message}</p>

            <div className="mt-4">
              <div className="flex justify-between text-xs tabular-nums text-[var(--dw-muted)]">
                <span>{c.xp} XP earned</span>
                <span>{c.xp_for_next_level} XP to Level {c.level + 1}</span>
              </div>
              <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
                <div
                  className="h-full rounded-full bg-[var(--dw-accent)] transition-all duration-500"
                  style={{ width: `${Math.min(100, Math.max(2, Number(c.xp_progress_pct)))}%` }}
                />
              </div>
            </div>
          </div>

          {/* Unlockable accessories */}
          <div>
            <p className="mb-2 text-xs font-semibold text-[var(--dw-ink)]">
              Accessories (unlocked via real milestones)
            </p>
            <div className="flex flex-wrap gap-2">
              {["none", "scarf", "glasses", "headset", "badge", "crown"].map((acc) => {
                const unlocked = c.unlocked_accessories.includes(acc);
                const active = c.active_accessory === acc;
                return (
                  <button
                    key={acc}
                    type="button"
                    disabled={!unlocked}
                    onClick={() =>
                      void updateMMPreferences({
                        companion_accessory: acc as MMAccessory,
                      }).then(load)
                    }
                    className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                      active
                        ? "border-[var(--dw-accent)] bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                        : unlocked
                          ? "border-[var(--dw-border-color)] text-[var(--dw-ink)] hover:bg-[var(--dw-surface-subtle)]"
                          : "cursor-not-allowed border-[var(--dw-border-color)] text-[var(--dw-muted)] opacity-50"
                    }`}
                  >
                    {humanize(acc)} {unlocked ? "" : "(locked)"}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Interactive mood selector to preview all 7 states */}
          <div>
            <p className="mb-2 text-xs font-semibold text-[var(--dw-ink)]">
              Expression states (click to preview animation)
            </p>
            <div className="flex flex-wrap gap-1.5">
              {ALL_MOODS.map((m) => (
                <button
                  key={m.mood}
                  type="button"
                  onClick={() => setPreviewMood(m.mood)}
                  title={m.trigger}
                  className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium ${
                    displayedMood === m.mood
                      ? "border-[var(--dw-accent)] bg-[var(--dw-accent-soft)] text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]"
                      : "border-[var(--dw-border-color)] text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)]"
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Achievements Grid */}
      <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
          Achievements
        </h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {c.achievements.map((a) => (
            <div
              key={a.code}
              className={`rounded-xl border p-4 ${
                a.unlocked
                  ? "border-[var(--dw-accent)]/50 bg-[var(--dw-accent-soft)]"
                  : "border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] opacity-70"
              }`}
            >
              <div className="flex items-center justify-between text-[11px] font-semibold">
                <span className="text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
                  +{a.xp_reward} XP
                </span>
                <span className="text-[var(--dw-muted)]">
                  {a.unlocked ? "Unlocked" : "Locked"}
                </span>
              </div>
              <p className="mt-1.5 text-sm font-semibold text-[var(--dw-ink)]">{a.title}</p>
              <p className="mt-0.5 text-xs text-[var(--dw-muted)]">{a.description}</p>
              {a.accessory_unlock ? (
                <p className="mt-2 text-[10px] font-medium text-[var(--dw-muted)]">
                  Unlocks accessory: {humanize(a.accessory_unlock)}
                </p>
              ) : null}
            </div>
          ))}
        </div>
      </section>

      {/* Message History */}
      <section className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-5">
        <h2 className="dw-display text-lg font-semibold text-slate-900 dark:text-slate-50">
          Recent message history
        </h2>
        <div className="mt-3 divide-y divide-[var(--dw-border-color)] text-xs">
          {c.recent_logs.length === 0 ? (
            <p className="py-4 text-[var(--dw-muted)]">No messages logged yet.</p>
          ) : (
            c.recent_logs.map((l) => (
              <div key={l.id} className="flex items-start justify-between gap-4 py-2.5">
                <div>
                  <span className="mr-2 rounded bg-[var(--dw-surface-subtle)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
                    {humanize(l.mood)}
                  </span>
                  <span className="text-[var(--dw-ink)]">{l.message}</span>
                </div>
                <span className="shrink-0 text-[11px] tabular-nums text-[var(--dw-muted)]">
                  {formatDateTime(l.created_at)}
                </span>
              </div>
            ))
          )}
        </div>
      </section>

      <TransactionFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        categories={categories}
        initialType={modalType}
        quickExpenseMode={modalType === "expense"}
        onSaved={() => void load()}
      />
    </div>
  );
}
