"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  '[tabindex]:not([tabindex="-1"])',
].join(", ");

function focusableElements(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
    (element) => element.offsetParent !== null || element === document.activeElement,
  );
}

interface ModalProps {
  open: boolean;
  onClose: () => void;
  /** Accessible name for the dialog; wire to the visible title id. */
  labelledBy: string;
  children: ReactNode;
  /** Extra width classes for the panel (default max-w-lg). */
  panelClassName?: string;
  /** Close when the backdrop is clicked (default true). */
  closeOnBackdrop?: boolean;
  /** Element to focus when the dialog opens (defaults to first focusable). */
  initialFocus?: React.RefObject<HTMLElement | null>;
}

/**
 * Accessible modal dialog: focus trap, Escape to close, focus restoration and
 * background scroll lock. Rendered inline (no portal needed for this app).
 */
export function Modal({
  open,
  onClose,
  labelledBy,
  children,
  panelClassName = "max-w-lg",
  closeOnBackdrop = true,
  initialFocus,
}: ModalProps) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const panel = panelRef.current;
    if (!panel) return;

    const previouslyFocused =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;

    // Default to the dialog panel itself (tabindex=-1): screen readers
    // announce the dialog via aria-labelledby and the user tabs into the
    // content, avoiding accidental activation of the first control (e.g. the
    // close button) by a stray Enter keypress.
    const target = initialFocus?.current ?? panel;
    target.focus();

    function handleKeyDown(event: KeyboardEvent) {
      // Re-read the ref inside the handler: the narrowed `panel` const is not
      // guaranteed by control-flow analysis inside hoisted function bodies.
      const container = panelRef.current;
      if (!container) return;
      if (event.key === "Escape") {
        // Let inner widgets (e.g. a combobox listbox) consume Escape first.
        event.stopPropagation();
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== "Tab") return;
      const elements = focusableElements(container);
      if (elements.length === 0) {
        event.preventDefault();
        container.focus();
        return;
      }
      const first = elements[0];
      const last = elements[elements.length - 1];
      const active = document.activeElement;
      if (event.shiftKey) {
        if (active === first || !container.contains(active)) {
          event.preventDefault();
          last.focus();
        }
      } else if (active === last || !container.contains(active)) {
        event.preventDefault();
        first.focus();
      }
    }

    // Bubble phase so inner widgets (e.g. a combobox listbox) can consume
    // Escape with stopPropagation before the dialog closes.
    document.addEventListener("keydown", handleKeyDown);
    const previousBodyOverflow = document.body.style.overflow;
    const previousHtmlOverflow = document.documentElement.style.overflow;
    document.body.style.overflow = "hidden";
    document.documentElement.style.overflow = "hidden";

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousBodyOverflow;
      document.documentElement.style.overflow = previousHtmlOverflow;
      previouslyFocused?.focus();
    };
  }, [open, onClose, initialFocus]);

  if (!open || typeof document === "undefined") return null;

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/70 p-0 sm:items-center sm:p-4">
      <div
        className="absolute inset-0"
        aria-hidden="true"
        onClick={closeOnBackdrop ? onClose : undefined}
      />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={labelledBy}
        tabIndex={-1}
        className={`relative flex max-h-[92dvh] w-full flex-col overflow-hidden rounded-t-2xl border border-[var(--dw-border-color)] bg-[var(--dw-surface)] shadow-2xl outline-none sm:rounded-2xl ${panelClassName}`}
      >
        {children}
      </div>
    </div>,
    document.body,
  );
}