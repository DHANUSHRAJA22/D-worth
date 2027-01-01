interface SourceLabelProps {
  source: string;
  label?: string;
  className?: string;
}

/** Shows the recorded data source for a value (e.g. "fixture", a provider or "manual"). */
export function SourceLabel({ source, label = "Source", className = "" }: SourceLabelProps) {
  const trimmed = source.trim();
  return (
    <span data-source={trimmed} className={`text-xs text-slate-600 ${className}`}>
      {label}: <span className="font-medium text-slate-800">{trimmed || "unknown"}</span>
    </span>
  );
}
