"use client";

import { useState } from "react";

import type { MMCompanionMood, MMCompanionStateOut } from "@/lib/types";

interface MascotSvgProps {
  mood: MMCompanionMood;
  accessory?: string;
  size?: number;
}

/**
 * Karu — D-worth's original anime-inspired finance companion.
 * One consistent SVG silhouette across all 7 animated expressions and poses,
 * styled in the D-worth Obsidian Charcoal + Heritage Emerald + Antique Brass palette.
 */
export function KaruMascotSvg({ mood, accessory = "none", size = 84 }: MascotSvgProps) {
  const animClass = `karu-${mood}`;
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 110 110"
      fill="none"
      role="img"
      aria-label={`Karu finance companion feeling ${mood}`}
      className="select-none overflow-visible"
    >
      {/* Celebrating confetti particles */}
      {mood === "celebrating" ? (
        <g aria-hidden="true">
          <rect x="18" y="28" width="5" height="5" rx="1" fill="#D4AC54" className="karu-confetti" />
          <circle cx="88" cy="24" r="3" fill="#4CD4A4" className="karu-confetti" style={{ animationDelay: "0.25s" }} />
          <rect x="82" y="34" width="4" height="6" rx="1" fill="#D4AC54" className="karu-confetti" style={{ animationDelay: "0.45s" }} />
          <circle cx="24" cy="40" r="2.8" fill="#4CD4A4" className="karu-confetti" style={{ animationDelay: "0.65s" }} />
        </g>
      ) : null}

      {/* Sleeping Zzz */}
      {mood === "sleeping" ? (
        <g aria-hidden="true" fill="#D4AC54" fontSize="11" fontWeight="700">
          <text x="76" y="34" className="karu-zzz">Z</text>
          <text x="85" y="26" fontSize="9" className="karu-zzz" style={{ animationDelay: "0.8s" }}>z</text>
        </g>
      ) : null}

      {/* Thinking dot bubble */}
      {mood === "thinking" ? (
        <g aria-hidden="true">
          <circle cx="84" cy="26" r="2.5" fill="#D4AC54" opacity="0.85" />
          <circle cx="91" cy="18" r="4" fill="#16805F" stroke="#D4AC54" strokeWidth="1" />
          <text x="89" y="21" fill="#EDEBE4" fontSize="6" fontWeight="700">?</text>
        </g>
      ) : null}

      {/* Ground shadow */}
      <ellipse cx="55" cy="96" rx="25" ry="5.5" fill="currentColor" opacity="0.14" />

      <g className={animClass}>
        {/* Rounded leaf tuft / antenna on top */}
        <path
          d="M55 24 C55 15, 65 10, 71 13 C67 20, 60 22, 55 24 Z"
          fill="#4CD4A4"
          stroke="#0D5C46"
          strokeWidth="1.5"
        />
        <path d="M55 24 C52 17, 47 15, 43 17" stroke="#0D5C46" strokeWidth="2.2" strokeLinecap="round" />

        {/* Cute ears */}
        <path
          d="M31 39 L24 22 L41 31 Z"
          fill="#16805F"
          stroke="#0D5C46"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <path d="M31 36 L27 26 L37 32 Z" fill="#D4AC54" opacity="0.55" />
        <path
          d="M79 39 L86 22 L69 31 Z"
          fill="#16805F"
          stroke="#0D5C46"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <path d="M79 36 L83 26 L73 32 Z" fill="#D4AC54" opacity="0.55" />

        {/* Small body torso */}
        <path
          d="M35 68 C33 84, 38 92, 55 92 C72 92, 77 84, 75 68 Z"
          fill="#0D5C46"
          stroke="#093F30"
          strokeWidth="2"
        />
        {/* Brass belly coin emblem */}
        <circle cx="55" cy="80" r="8" fill="#D4AC54" stroke="#8F6A26" strokeWidth="1.5" />
        <text
          x="55"
          y="83.5"
          textAnchor="middle"
          fill="#121517"
          fontSize="9.5"
          fontWeight="800"
        >
          ₹
        </text>

        {/* Left Arm */}
        {mood === "celebrating" ? (
          <path d="M36 71 Q22 57 24 44" stroke="#16805F" strokeWidth="7" strokeLinecap="round" />
        ) : mood === "thinking" ? (
          <path d="M37 73 Q31 67 43 63" stroke="#16805F" strokeWidth="7" strokeLinecap="round" />
        ) : (
          <path d="M36 72 Q25 76 28 84" stroke="#16805F" strokeWidth="6.5" strokeLinecap="round" />
        )}

        {/* Right Arm (animated for happy wave / encouraging thumbs up / celebrating) */}
        {mood === "celebrating" ? (
          <path d="M74 71 Q88 57 86 44" stroke="#16805F" strokeWidth="7" strokeLinecap="round" />
        ) : mood === "encouraging" ? (
          <g>
            <path d="M74 71 Q87 68 85 57" stroke="#16805F" strokeWidth="7" strokeLinecap="round" />
            <circle cx="85" cy="54" r="4.5" fill="#4CD4A4" stroke="#0D5C46" strokeWidth="1.3" />
            <path d="M85 52 L85 46" stroke="#D4AC54" strokeWidth="3" strokeLinecap="round" />
          </g>
        ) : mood === "happy" ? (
          <path
            d="M74 71 Q86 64 84 53"
            stroke="#16805F"
            strokeWidth="6.5"
            strokeLinecap="round"
            className="karu-arm-wave"
          />
        ) : (
          <path d="M74 72 Q85 76 82 84" stroke="#16805F" strokeWidth="6.5" strokeLinecap="round" />
        )}

        {/* Unlockable Scarf */}
        {accessory === "scarf" ? (
          <g>
            <rect x="33" y="65" width="44" height="9" rx="4.5" fill="#D4AC54" stroke="#8F6A26" strokeWidth="1.4" />
            <path d="M64 73 L69 87 L61 88 L59 73 Z" fill="#D4AC54" stroke="#8F6A26" strokeWidth="1.2" />
          </g>
        ) : null}

        {/* Unlockable Badge */}
        {accessory === "badge" ? (
          <g>
            <circle cx="43" cy="77" r="4.5" fill="#4CD4A4" stroke="#093F30" strokeWidth="1.2" />
            <path d="M43 74.2 L44.1 76.4 L46.4 76.7 L44.7 78.2 L45.1 80.5 L43 79.4 L40.9 80.5 L41.3 78.2 L39.6 76.7 L41.9 76.4 Z" fill="#D4AC54" />
          </g>
        ) : null}

        {/* Head */}
        <ellipse
          cx="55"
          cy="47"
          rx="27"
          ry="23"
          fill="#16805F"
          stroke="#0D5C46"
          strokeWidth="2"
        />
        {/* Soft face mask */}
        <ellipse cx="55" cy="51" rx="21" ry="16" fill="#F5F4EF" />

        {/* Rosy cheeks */}
        {mood !== "sad" ? (
          <>
            <ellipse cx="39" cy="55" rx="4.2" ry="2.2" fill="#E8A598" opacity={mood === "celebrating" || mood === "happy" ? "0.75" : "0.42"} />
            <ellipse cx="71" cy="55" rx="4.2" ry="2.2" fill="#E8A598" opacity={mood === "celebrating" || mood === "happy" ? "0.75" : "0.42"} />
          </>
        ) : null}

        {/* Expressive anime eyes */}
        {mood === "happy" || mood === "celebrating" ? (
          <g>
            <path d="M40 49 Q45 43 50 49" stroke="#121517" strokeWidth="2.8" strokeLinecap="round" fill="none" />
            <path d="M60 49 Q65 43 70 49" stroke="#121517" strokeWidth="2.8" strokeLinecap="round" fill="none" />
            {mood === "celebrating" ? (
              <>
                <circle cx="45" cy="43" r="1.4" fill="#D4AC54" />
                <circle cx="65" cy="43" r="1.4" fill="#D4AC54" />
              </>
            ) : null}
          </g>
        ) : mood === "sleeping" ? (
          <g>
            <path d="M40 50 Q45 53 50 50" stroke="#121517" strokeWidth="2.3" strokeLinecap="round" fill="none" />
            <path d="M60 50 Q65 53 70 50" stroke="#121517" strokeWidth="2.3" strokeLinecap="round" fill="none" />
          </g>
        ) : mood === "sad" ? (
          <g>
            <path d="M40 44 L49 46" stroke="#121517" strokeWidth="2" strokeLinecap="round" />
            <path d="M70 44 L61 46" stroke="#121517" strokeWidth="2" strokeLinecap="round" />
            <ellipse cx="45" cy="51" rx="3.4" ry="4" fill="#121517" />
            <ellipse cx="65" cy="51" rx="3.4" ry="4" fill="#121517" />
            <circle cx="44" cy="49.5" r="1.2" fill="#FFFFFF" />
            <circle cx="64" cy="49.5" r="1.2" fill="#FFFFFF" />
          </g>
        ) : mood === "worried" ? (
          <g>
            <path d="M40 43 L49 41" stroke="#121517" strokeWidth="2" strokeLinecap="round" />
            <path d="M70 43 L61 41" stroke="#121517" strokeWidth="2" strokeLinecap="round" />
            <circle cx="45" cy="49" r="4" fill="#121517" />
            <circle cx="65" cy="49" r="4" fill="#121517" />
            <circle cx="44" cy="47.5" r="1.5" fill="#FFFFFF" />
            <circle cx="64" cy="47.5" r="1.5" fill="#FFFFFF" />
            {/* Sweat drop */}
            <path d="M77 35 Q81 42 77 44 Q73 42 77 35 Z" fill="#6BB6D6" className="karu-sweat" />
          </g>
        ) : mood === "thinking" ? (
          <g>
            <circle cx="45" cy="48" r="4.2" fill="#121517" />
            <circle cx="65" cy="48" r="4.2" fill="#121517" />
            <circle cx="46.5" cy="46.5" r="1.7" fill="#FFFFFF" />
            <circle cx="66.5" cy="46.5" r="1.7" fill="#FFFFFF" />
            <circle cx="43.5" cy="49.5" r="0.8" fill="#4CD4A4" />
            <circle cx="63.5" cy="49.5" r="0.8" fill="#4CD4A4" />
          </g>
        ) : (
          /* encouraging */
          <g>
            <circle cx="45" cy="48.5" r="4.5" fill="#121517" />
            <circle cx="65" cy="48.5" r="4.5" fill="#121517" />
            <circle cx="43.5" cy="46.8" r="1.8" fill="#FFFFFF" />
            <circle cx="63.5" cy="46.8" r="1.8" fill="#FFFFFF" />
            <circle cx="46.5" cy="50" r="1" fill="#4CD4A4" />
            <circle cx="66.5" cy="50" r="1" fill="#4CD4A4" />
          </g>
        )}

        {/* Mouth expressions */}
        {mood === "celebrating" ? (
          <path d="M49 56 Q55 64 61 56 Z" fill="#C96B5E" stroke="#121517" strokeWidth="1.5" strokeLinejoin="round" />
        ) : mood === "happy" || mood === "encouraging" ? (
          <path d="M50 56 Q55 61 60 56" stroke="#121517" strokeWidth="2.1" strokeLinecap="round" fill="none" />
        ) : mood === "worried" ? (
          <path d="M50 59 Q53 56 55 58 Q57 60 60 57" stroke="#121517" strokeWidth="1.9" strokeLinecap="round" fill="none" />
        ) : mood === "sad" ? (
          <path d="M50 60 Q55 56 60 60" stroke="#121517" strokeWidth="2" strokeLinecap="round" fill="none" />
        ) : (
          <path d="M52 57.5 H58" stroke="#121517" strokeWidth="1.9" strokeLinecap="round" />
        )}

        {/* Unlockable Glasses */}
        {accessory === "glasses" ? (
          <g stroke="#D4AC54" strokeWidth="2" fill="none">
            <circle cx="45" cy="49" r="7.2" />
            <circle cx="65" cy="49" r="7.2" />
            <path d="M52.2 49 H57.8" />
          </g>
        ) : null}

        {/* Unlockable Headset */}
        {accessory === "headset" ? (
          <g>
            <path d="M29 45 C29 22, 81 22, 81 45" stroke="#121517" strokeWidth="3" fill="none" />
            <rect x="24" y="42" width="7" height="12" rx="3" fill="#D4AC54" stroke="#8F6A26" strokeWidth="1" />
            <rect x="79" y="42" width="7" height="12" rx="3" fill="#D4AC54" stroke="#8F6A26" strokeWidth="1" />
          </g>
        ) : null}

        {/* Unlockable Crown */}
        {accessory === "crown" ? (
          <path
            d="M42 26 L44 15 L51 22 L55 12 L59 22 L66 15 L68 26 Z"
            fill="#D4AC54"
            stroke="#8F6A26"
            strokeWidth="1.4"
            strokeLinejoin="round"
          />
        ) : null}
      </g>
    </svg>
  );
}

interface CompanionWidgetProps {
  companion: MMCompanionStateOut;
  onDismiss: () => void;
  onToggleMute: () => void;
  onHide: () => void;
  compact?: boolean;
}

export function AnimeCompanionWidget({
  companion,
  onDismiss,
  onToggleMute,
  onHide,
  compact = false,
}: CompanionWidgetProps) {
  const [showHistory, setShowHistory] = useState(false);

  if (!companion.enabled || companion.dismissed) {
    return null;
  }

  const moodLabel: Record<MMCompanionMood, string> = {
    happy: "Happy",
    encouraging: "Encouraging",
    worried: "Cautious",
    sad: "Concerned",
    celebrating: "Celebrating",
    thinking: "Ready",
    sleeping: "Resting",
  };

  return (
    <div className="rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] p-4 shadow-sm">
      <div className="flex items-start gap-3">
        <div className="shrink-0 rounded-xl border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] p-1.5 text-slate-900 dark:text-slate-100">
          <KaruMascotSvg
            mood={companion.mood}
            accessory={companion.active_accessory}
            size={compact ? 64 : 78}
          />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="dw-display text-sm font-semibold text-slate-900 dark:text-slate-50">
                Karu
              </span>
              <span className="rounded-md border border-[var(--dw-border-color)] bg-[var(--dw-surface-subtle)] px-1.5 py-0.5 text-[11px] font-medium text-[var(--dw-accent)] dark:text-[var(--dw-accent-ink)]">
                {moodLabel[companion.mood]}
              </span>
              <span className="text-[11px] tabular-nums text-[var(--dw-muted)]">
                Lv {companion.level} · {companion.streak_days}d streak
              </span>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setShowHistory((v) => !v)}
                className="rounded px-1.5 py-0.5 text-[11px] text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
              >
                {showHistory ? "Close" : "Log"}
              </button>
              <button
                type="button"
                onClick={onToggleMute}
                className="rounded px-1.5 py-0.5 text-[11px] text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
              >
                {companion.muted ? "Unmute" : "Mute"}
              </button>
              <button
                type="button"
                onClick={onDismiss}
                aria-label="Snooze companion for 6 hours"
                className="rounded px-1.5 py-0.5 text-[11px] text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
              >
                Snooze
              </button>
              <button
                type="button"
                onClick={onHide}
                aria-label="Hide companion"
                className="rounded px-1.5 py-0.5 text-[11px] text-[var(--dw-muted)] hover:bg-[var(--dw-surface-subtle)] hover:text-[var(--dw-ink)]"
              >
                Hide
              </button>
            </div>
          </div>

          <p className="mt-1.5 text-[13px] leading-relaxed text-slate-700 dark:text-slate-200">
            {companion.muted ? "Messages paused. Karu is quietly tracking your progress." : companion.message}
          </p>

          <div className="mt-2.5 flex items-center gap-2">
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-[var(--dw-surface-subtle)]">
              <div
                className="h-full rounded-full bg-[var(--dw-accent)] transition-all duration-500"
                style={{ width: `${Math.min(100, Math.max(2, Number(companion.xp_progress_pct)))}%` }}
              />
            </div>
            <span className="text-[11px] tabular-nums text-[var(--dw-muted)]">
              {companion.xp} XP · {companion.xp_for_next_level} to next
            </span>
          </div>
        </div>
      </div>

      {showHistory ? (
        <div className="mt-3 max-h-40 space-y-1.5 overflow-y-auto border-t border-[var(--dw-border-color)] pt-2.5">
          {companion.recent_logs.length === 0 ? (
            <p className="text-xs text-[var(--dw-muted)]">No messages recorded yet.</p>
          ) : (
            companion.recent_logs.map((entry) => (
              <div key={entry.id} className="flex items-start justify-between gap-2 text-xs">
                <span className="text-slate-700 dark:text-slate-300">{entry.message}</span>
                <span className="shrink-0 text-[10px] text-[var(--dw-muted)]">
                  {entry.mood}
                </span>
              </div>
            ))
          )}
        </div>
      ) : null}
    </div>
  );
}
