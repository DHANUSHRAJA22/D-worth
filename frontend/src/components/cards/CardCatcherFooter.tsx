"use client";

import { useEffect, useState } from "react";

import { listCatalogueSources } from "@/lib/api";
import type { CardSyncSourceOut } from "@/lib/types";

export function CardCatcherFooter() {
  const [source, setSource] = useState<CardSyncSourceOut | null>(null);

  useEffect(() => {
    let active = true;
    void listCatalogueSources()
      .then((rows) => {
        if (active && rows.length > 0) setSource(rows[0]);
      })
      .catch(() => {
        // Silent fallback so attribution remains visible.
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <footer className="mt-10 border-t border-slate-200 pt-4 text-xs leading-relaxed text-slate-600 dark:border-slate-800 dark:text-slate-400">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <p>
          Credit card facts sourced from{" "}
          <a
            href="https://cardadvisor.in/data"
            target="_blank"
            rel="noreferrer"
            className="font-medium text-blue-700 underline underline-offset-2 hover:text-blue-600 dark:text-blue-400 dark:hover:text-blue-300"
          >
            CardAdvisor Open Dataset
          </a>{" "}
          ({source?.license_name ?? "CC BY 4.0"})
          {source ? `, ${source.cards_imported} cards and ${source.benefits_imported} benefits` : ""}
          {source?.snapshot_as_of ? `, snapshot ${source.snapshot_as_of}` : ""}.
        </p>
        <p className="text-slate-500 dark:text-slate-400">
          Short-term merchant offers vary by issuer; confirm terms before paying.
        </p>
      </div>
    </footer>
  );
}
