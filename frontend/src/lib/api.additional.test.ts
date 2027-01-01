import { describe, expect, it } from "vitest";

import { apiRequest, getCsrfToken } from "@/lib/api";

describe("D-worth API client", () => {
  it("raises ApiError for non-2xx responses with the backend code", async () => {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = (async () =>
      new Response(JSON.stringify({ error: { code: "unauthorized", message: "Nope" } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      })) as typeof fetch;

    try {
      const error = await apiRequest("/auth/me").catch((caught: unknown) => caught);
      expect(error).toMatchObject({
        name: "ApiError",
        status: 401,
        code: "unauthorized",
        message: "Nope",
      });
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("wraps network failures in ApiError", async () => {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = (async () => {
      throw new TypeError("offline");
    }) as typeof fetch;

    try {
      const error = await apiRequest("/auth/me").catch((caught: unknown) => caught);
      expect(error).toMatchObject({ name: "ApiError", status: 0, code: "network_error" });
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  it("does not attach a CSRF header to safe requests", async () => {
    const originalFetch = globalThis.fetch;
    let seenHeaders: Record<string, string> | undefined;
    globalThis.fetch = (async (_input: RequestInfo | URL, init?: RequestInit) => {
      seenHeaders = (init?.headers ?? {}) as Record<string, string>;
      return new Response(JSON.stringify({ csrf_token: "x" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }) as typeof fetch;

    try {
      await getCsrfToken();
      expect(seenHeaders?.["X-CSRF-Token"]).toBeUndefined();
    } finally {
      globalThis.fetch = originalFetch;
    }
  });
});
