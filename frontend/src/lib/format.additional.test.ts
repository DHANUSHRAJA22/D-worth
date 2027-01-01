import { describe, expect, it } from "vitest";

import {
  compareDecimalStrings,
  formatCurrency,
  formatDate,
  formatDateTime,
  formatInr,
  percentDisplay,
  percentToDecimalFraction,
  trimTrailingZeros,
} from "@/lib/format";

describe("D-worth display helpers", () => {
  it("formats INR with Indian grouping and two decimals", () => {
    expect(formatInr("1234567.891")).toBe("₹12,34,567.891");
  });

  it("keeps the sign before the rupee symbol", () => {
    expect(formatInr("-1000.5")).toBe("-₹1,000.5");
  });

  it("groups values below one lakh without a leading comma", () => {
    expect(formatInr("100000")).toBe("₹1,00,000");
  });

  it("formats date-only values deterministically in UTC", () => {
    expect(formatDate("2026-12-31")).toBe("31 Dec 2026");
    expect(formatDate("2027-01-01T18:30:00Z")).toBe("01 Jan 2027");
  });

  it("formats timestamps with a UTC suffix", () => {
    expect(formatDateTime("2026-12-31T18:30:00Z")).toBe("31 Dec 2026, 18:30 UTC");
  });

  it("returns non-ISO input unchanged", () => {
    expect(formatDate("not-a-date")).toBe("not-a-date");
  });

  it("trims trailing zeros from decimal strings", () => {
    expect(trimTrailingZeros("12.00000000")).toBe("12");
    expect(trimTrailingZeros("100.50000000")).toBe("100.5");
  });

  it("appends one percent suffix and null for missing values", () => {
    expect(percentDisplay("12.5")).toBe("12.5%");
    expect(percentDisplay("12.5%")).toBe("12.5%");
    expect(percentDisplay(null)).toBeNull();
    expect(percentDisplay("  ")).toBeNull();
  });

  it("converts percentage strings to decimal fractions without floats", () => {
    expect(percentToDecimalFraction("12.5")).toBe("0.125");
    expect(percentToDecimalFraction("-4.2")).toBe("-0.042");
    expect(percentToDecimalFraction("100")).toBe("1");
    expect(percentToDecimalFraction("0")).toBe("0");
    expect(percentToDecimalFraction("abc")).toBeNull();
  });

  it("orders decimal strings exactly without floating point", () => {
    expect(compareDecimalStrings("0.1", "0.1000000001")).toBe(-1);
    expect(compareDecimalStrings("100000000000000000000", "99999999999999999999")).toBe(1);
    expect(compareDecimalStrings("-2", "-1")).toBe(-1);
    expect(compareDecimalStrings("5", "5.0")).toBe(0);
  });

  it("formats other currencies with their code", () => {
    expect(formatCurrency("12.5", "usd")).toBe("USD 12.5");
  });
});
