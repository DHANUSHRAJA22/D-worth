"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { errorMessage } from "@/lib/errors";

export type ResourceStatus = "idle" | "loading" | "ready" | "error";

export interface ApiResource<T> {
  /** Most recent successful payload; retained while refetching. */
  data: T | null;
  /** Message of the latest failed request, if any. */
  error: string | null;
  status: ResourceStatus;
  /** True while a background refetch runs with data already on screen. */
  refreshing: boolean;
  reload: () => void;
}

export interface ApiResourceOptions {
  /**
   * When false the request is not started (status stays "idle" until the
   * first enabled run). Useful for calculators that submit only on demand.
   */
  enabled?: boolean;
}

/**
 * Fetch-on-mount resource hook for client components.
 *
 * Race safety:
 * - Each effect run bumps a request id and creates an AbortController; the
 *   previous in-flight request is aborted when deps change or on unmount.
 * - Responses are applied only if their request id is still the latest, so a
 *   slow earlier response can never overwrite newer data.
 * - The last good payload stays visible during refetches (no skeleton flash);
 *   `refreshing` flags the background update.
 */
export function useApiResource<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  deps: ReadonlyArray<unknown>,
  options: ApiResourceOptions = {},
): ApiResource<T> {
  const enabled = options.enabled ?? true;
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<ResourceStatus>(enabled ? "loading" : "idle");
  const [refreshing, setRefreshing] = useState(false);
  const [reloadNonce, setReloadNonce] = useState(0);

  const fetcherRef = useRef(fetcher);
  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  const dataRef = useRef<T | null>(null);
  const requestIdRef = useRef(0);

  useEffect(() => {
    if (!enabled) return;
    const requestId = requestIdRef.current + 1;
    requestIdRef.current = requestId;
    const controller = new AbortController();
    const isFirstLoad = dataRef.current === null;
    if (isFirstLoad) {
      setStatus("loading");
      setError(null);
    } else {
      setRefreshing(true);
    }

    fetcherRef
      .current(controller.signal)
      .then((result) => {
        if (requestId !== requestIdRef.current) return;
        dataRef.current = result;
        setData(result);
        setError(null);
        setStatus("ready");
        setRefreshing(false);
      })
      .catch((err: unknown) => {
        if (requestId !== requestIdRef.current || controller.signal.aborted) return;
        setError(errorMessage(err, "Request failed. Please try again."));
        setStatus("error");
        setRefreshing(false);
      });

    return () => {
      controller.abort();
    };
    // The hook is intentionally parameterised by `deps`: callers pass the
    // values their fetcher closes over (filters, ranges, reload versions).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, reloadNonce, enabled]);

  const reload = useCallback(() => {
    setReloadNonce((value) => value + 1);
  }, []);

  return { data, error, status, refreshing, reload };
}