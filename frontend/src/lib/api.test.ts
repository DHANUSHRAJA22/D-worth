import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  API_BASE,
  ApiError,
  CSRF_HEADER_NAME,
  apiRequest,
  clearCsrfToken,
  login,
  logout,
} from "@/lib/api";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function clearCookies(): void {
  document.cookie = "dworth_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
}

describe("API client", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    clearCsrfToken();
    clearCookies();
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("sends cookies on GET requests and no CSRF header", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ status: "ok" }));
    await apiRequest("/health");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/health`);
    expect(init.method).toBe("GET");
    expect(init.credentials).toBe("include");
    const headers = init.headers as Record<string, string>;
    expect(headers[CSRF_HEADER_NAME]).toBeUndefined();
    expect(headers.Accept).toBe("application/json");
  });

  it("sends the CSRF double-submit header from the cookie on mutations", async () => {
    document.cookie = "dworth_csrf=csrf-from-cookie; path=/";
    fetchMock.mockResolvedValueOnce(jsonResponse({ id: "p1" }));
    await apiRequest("/portfolios", { method: "POST", body: { name: "Main" } });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/portfolios`);
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    const headers = init.headers as Record<string, string>;
    expect(headers[CSRF_HEADER_NAME]).toBe("csrf-from-cookie");
    expect(headers["Content-Type"]).toBe("application/json");
    expect(init.body).toBe(JSON.stringify({ name: "Main" }));
  });

  it("issues a CSRF token from the API when the cookie is missing, then caches it in memory", async () => {
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ csrf_token: "issued-token" }))
      .mockResolvedValueOnce(jsonResponse({ id: "a1" }));
    await apiRequest("/accounts", { method: "POST", body: { label: "Cash" } });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [csrfUrl, csrfInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(csrfUrl).toBe(`${API_BASE}/auth/csrf`);
    expect(csrfInit.credentials).toBe("include");
    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/accounts`);
    expect((init.headers as Record<string, string>)[CSRF_HEADER_NAME]).toBe("issued-token");

    // The in-memory token is reused for the next mutation without another round trip.
    fetchMock.mockResolvedValueOnce(jsonResponse({ id: "a2" }));
    await apiRequest("/accounts", { method: "POST", body: {} });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    const [thirdUrl, thirdInit] = fetchMock.mock.calls[2] as [string, RequestInit];
    expect(thirdUrl).toBe(`${API_BASE}/accounts`);
    expect((thirdInit.headers as Record<string, string>)[CSRF_HEADER_NAME]).toBe("issued-token");
  });

  it("does not require CSRF for login and reuses the returned token for logout", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        user: {
          id: "u1",
          email: "owner@example.com",
          base_currency: "INR",
          timezone: "Asia/Kolkata",
          is_active: true,
          created_at: "2026-12-29T00:00:00Z",
        },
        csrf_token: "login-token",
      }),
    );
    const result = await login("owner@example.com", "correct horse battery staple");
    expect(result.user.email).toBe("owner@example.com");
    const [loginUrl, loginInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(loginUrl).toBe(`${API_BASE}/auth/login`);
    expect(loginInit.credentials).toBe("include");
    expect((loginInit.headers as Record<string, string>)[CSRF_HEADER_NAME]).toBeUndefined();

    fetchMock.mockResolvedValueOnce(jsonResponse({ message: "Signed out" }));
    await logout();
    const [logoutUrl, logoutInit] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(logoutUrl).toBe(`${API_BASE}/auth/logout`);
    expect(logoutInit.credentials).toBe("include");
    expect((logoutInit.headers as Record<string, string>)[CSRF_HEADER_NAME]).toBe("login-token");
    expect(clearCsrfToken).toBeTypeOf("function");
  });

  it("surfaces the sanitized error envelope as ApiError", async () => {
    document.cookie = "dworth_csrf=csrf-abc; path=/";
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        {
          error: {
            code: "validation_error",
            message: "Invalid request",
            details: [{ field: "name", message: "String should have at least 1 character" }],
          },
        },
        422,
      ),
    );
    let caught: unknown;
    try {
      await apiRequest("/portfolios", { method: "POST", body: { name: "" } });
    } catch (err) {
      caught = err;
    }
    expect(caught).toBeInstanceOf(ApiError);
    const apiError = caught as ApiError;
    expect(apiError.status).toBe(422);
    expect(apiError.code).toBe("validation_error");
    expect(apiError.message).toBe("Invalid request");
    expect(apiError.details).toEqual([
      { field: "name", message: "String should have at least 1 character" },
    ]);
  });

  it("handles non-JSON error bodies and 401 responses", async () => {
    fetchMock.mockResolvedValueOnce(new Response("upstream unavailable", { status: 503 }));
    await expect(apiRequest("/health")).rejects.toMatchObject({
      status: 503,
      code: "http_503",
    });

    fetchMock.mockResolvedValueOnce(
      jsonResponse({ error: { code: "unauthenticated", message: "Authentication required" } }, 401),
    );
    await expect(apiRequest("/auth/me")).rejects.toMatchObject({
      status: 401,
      code: "unauthenticated",
    });
  });

  it("never writes tokens to localStorage or sessionStorage", async () => {
    document.cookie = "dworth_csrf=csrf-abc; path=/";
    const localSpy = vi.spyOn(Storage.prototype, "setItem");
    fetchMock
      .mockResolvedValueOnce(jsonResponse({ id: "p1" }))
      .mockResolvedValueOnce(jsonResponse({ id: "a1" }));
    await apiRequest("/portfolios", { method: "POST", body: { name: "Main" } });
    await apiRequest("/accounts", { method: "POST", body: { label: "Cash" } });
    expect(localSpy).not.toHaveBeenCalled();
  });
});
