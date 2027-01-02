"use client";

import { useEffect, useState, type FormEvent } from "react";

import { Modal } from "@/components/ui/Modal";
import {
  getMMPreferences,
  setMMOpeningBalance,
  updateMMPreferences,
} from "@/lib/api";

export function MoneySettingsModal({
  open,
  onClose,
  periodKey,
  currentOpening,
  onSaved,
}: {
  open: boolean;
  onClose: () => void;
  periodKey: string;
  currentOpening: string;
  onSaved: () => void;
}) {
  const [cycleMode, setCycleMode] = useState<"calendar" | "salary">("calendar");
  const [salaryDay, setSalaryDay] = useState(1);
  const [cycleStartDay, setCycleStartDay] = useState(1);
  const [emergencyMonths, setEmergencyMonths] = useState(6);
  const [emergencyManual, setEmergencyManual] = useState("");
  const [openingBalance, setOpeningBalance] = useState(currentOpening);
  const [companionEnabled, setCompanionEnabled] = useState(true);
  const [companionMuted, setCompanionMuted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setOpeningBalance(currentOpening);
    setError(null);
    void getMMPreferences()
      .then((pref) => {
        setCycleMode(pref.cycle_mode);
        setSalaryDay(pref.salary_day);
        setCycleStartDay(pref.cycle_start_day);
        setEmergencyMonths(pref.emergency_target_months);
        setEmergencyManual(pref.emergency_manual_target ?? "");
        setCompanionEnabled(pref.companion_enabled);
        setCompanionMuted(pref.companion_muted);
      })
      .catch(() => setError("Unable to load preferences."));
  }, [open, currentOpening]);

  async function handleSave(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await updateMMPreferences({
        cycle_mode: cycleMode,
        salary_day: salaryDay,
        cycle_start_day: cycleStartDay,
        emergency_target_months: emergencyMonths,
        emergency_manual_target: emergencyManual.trim() ? emergencyManual.trim() : null,
        companion_enabled: companionEnabled,
        companion_muted: companionMuted,
        dismiss_hours: companionEnabled ? 0 : undefined,
      });
      await setMMOpeningBalance(periodKey, openingBalance.trim() || "0");
      onSaved();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open={open} onClose={onClose} labelledBy="mm-settings-title" panelClassName="max-w-lg">
      <div className="flex items-center justify-between border-b border-[var(--dw-border-color)] px-6 py-4">
        <h2 id="mm-settings-title" className="dw-display text-xl font-semibold text-slate-900 dark:text-slate-50">
          Money Manager settings
        </h2>
        <button type="button" onClick={onClose} aria-label="Close" className="rounded-lg p-1.5 text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)]">
          ✕
        </button>
      </div>
      <form onSubmit={handleSave} className="space-y-4 px-6 py-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
              Financial cycle mode
            </label>
            <select
              value={cycleMode}
              onChange={(e) => setCycleMode(e.target.value as "calendar" | "salary")}
              className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm text-[var(--dw-ink)]"
            >
              <option value="calendar">Calendar month (1st to end)</option>
              <option value="salary">Custom salary cycle</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
              Expected salary day (1–31)
            </label>
            <input
              type="number"
              min={1}
              max={31}
              value={salaryDay}
              onChange={(e) => setSalaryDay(Number(e.target.value))}
              className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm tabular-nums text-[var(--dw-ink)]"
            />
          </div>
        </div>

        {cycleMode === "salary" ? (
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
              Cycle start day (1–28)
            </label>
            <input
              type="number"
              min={1}
              max={28}
              value={cycleStartDay}
              onChange={(e) => setCycleStartDay(Number(e.target.value))}
              className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm tabular-nums text-[var(--dw-ink)]"
            />
          </div>
        ) : null}

        <div className="rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-3">
          <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
            Explicit opening balance for {periodKey} (₹)
          </label>
          <input
            type="number"
            min="0"
            step="0.01"
            value={openingBalance}
            onChange={(e) => setOpeningBalance(e.target.value)}
            className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-surface)] px-3 py-2 text-sm tabular-nums text-[var(--dw-ink)]"
          />
          <p className="mt-1.5 text-[11px] text-[var(--dw-muted)]">
            Unused balances never carry forward automatically from prior months. Only an explicit entry here sets the starting balance for {periodKey}.
          </p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
              Emergency fund months
            </label>
            <input
              type="number"
              min={1}
              max={36}
              value={emergencyMonths}
              onChange={(e) => setEmergencyMonths(Number(e.target.value))}
              className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm tabular-nums text-[var(--dw-ink)]"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--dw-ink)]">
              Manual emergency target (optional ₹)
            </label>
            <input
              type="number"
              min="0"
              step="0.01"
              value={emergencyManual}
              onChange={(e) => setEmergencyManual(e.target.value)}
              placeholder="Auto from essentials"
              className="w-full rounded-lg border border-[var(--dw-border-color)] bg-[var(--dw-canvas)] px-3 py-2 text-sm tabular-nums text-[var(--dw-ink)]"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-4 pt-1 text-xs">
          <label className="inline-flex items-center gap-2 text-[var(--dw-ink)]">
            <input
              type="checkbox"
              checked={companionEnabled}
              onChange={(e) => setCompanionEnabled(e.target.checked)}
            />
            Show Karu companion
          </label>
          <label className="inline-flex items-center gap-2 text-[var(--dw-ink)]">
            <input
              type="checkbox"
              checked={companionMuted}
              onChange={(e) => setCompanionMuted(e.target.checked)}
            />
            Mute companion messages
          </label>
        </div>

        {error ? <p className="text-xs text-red-600 dark:text-red-400">{error}</p> : null}

        <div className="flex justify-end gap-2 border-t border-[var(--dw-border-color)] pt-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-[var(--dw-border-color)] px-4 py-2 text-xs font-medium text-[var(--dw-ink)]"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-[var(--dw-accent)] px-5 py-2 text-xs font-semibold text-white hover:bg-[var(--dw-accent-hover)] disabled:opacity-60"
          >
            {saving ? "Saving…" : "Save settings"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
