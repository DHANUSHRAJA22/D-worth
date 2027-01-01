import { describe, expect, it } from "vitest";

import {
  countValue,
  formatDate,
  formatDateTime,
  formatDecimal,
  formatInr,
  humanize,
  trimTrailingZeros,
} from "@/lib/format";

describe("display formatting", () => {
  it("groups decimal strings with the Indian digit system without changing precision", () => {
    expect(formatDecimal("230892.8795")).toBe("2,30,892.8795");
    expect(formatDecimal("1250.2500")).toBe("1,250.2500");
    expect(formatDecimal("12345678.90")).toBe("1,23,45,678.90");
    expect(formatDecimal("999")).toBe("999");
    expect(formatDecimal("1000")).toBe("1,000");
    expect(formatDecimal("-12345.5")).toBe("-12,345.5");
    expect(formatDecimal("not-a-number")).toBe("not-a-number");
  });

  it("formats INR amounts as strings without rounding", () => {
    expect(formatInr("230892.8795")).toBe("₹2,30,892.8795");
    expect(formatInr("0.0000")).toBe("₹0.0000");
    expect(formatInr("-5.0000")).toBe("-₹5.0000");
  });

  it("trims insignificant trailing zeros for compact quantity display", () => {
    expect(trimTrailingZeros("12.00000000")).toBe("12");
    expect(trimTrailingZeros("100.50000000")).toBe("100.5");
    expect(trimTrailingZeros("0.00000000")).toBe("0");
    expect(trimTrailingZeros("12")).toBe("12");
    expect(trimTrailingZeros("100.0000")).toBe("100");
  });

  it("formats UTC dates and timestamps deterministically", () => {
    expect(formatDate("2026-12-29")).toBe("29 Dec 2026");
    expect(formatDateTime("2026-12-29T10:00:00Z")).toBe("29 Dec 2026, 10:00 UTC");
    expect(formatDateTime("2026-12-29T15:30:00+05:30")).toBe("29 Dec 2026, 10:00 UTC");
    expect(formatDateTime("2026-12-29")).toBe("29 Dec 2026");
  });

  it("humanizes snake_case tokens and safely reads counts", () => {
    expect(humanize("fixed_deposit")).toBe("Fixed deposit");
    expect(humanize("eod_close")).toBe("Eod close");
    expect(countValue(3)).toBe(3);
    expect(countValue("3")).toBe(0);
    expect(countValue(-1)).toBe(0);
    expect(countValue(null)).toBe(0);
  });
});
