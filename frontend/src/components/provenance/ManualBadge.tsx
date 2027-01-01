interface ManualBadgeProps {
  className?: string;
}

/** Marks a value as manually entered (D-004), never merged with automatic prices. */
export function ManualBadge({ className = "" }: ManualBadgeProps) {
  return (
    <span
      title="Manually entered value"
      className={`inline-flex items-center rounded-full bg-violet-100 px-2 py-0.5 text-xs font-semibold text-violet-900 ring-1 ring-inset ring-violet-700/20 ${className}`}
    >
      Manual
    </span>
  );
}
