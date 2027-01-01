import { describe, expect, it } from "vitest";

import { formatInr, formatDecimal, trimTrailingZeros } from "@/lib/format";

describe("D-worth decimal formatting", () => {
  it("formats large and small values without float conversion", () => {
    expect(formatDecimal("99999999999999999999.99")).toBe("9,99,99,99,99,99,99,99,99,999.99");
    expect(formatDecimal("0.00000001")).toBe("0.00000001");
    expect(formatDecimal("-0.5")).toBe("-0.5");
  });

  it("leaves non-decimal input unchanged", () => {
    expect(formatDecimal("1,000")).toBe("1,000");
    expect(formatDecimal("")).toBe("");
  });

  it("does not invent cents when the backend sends fewer", () => {
    expect(formatInr("0")).toBe("₹0");
  });

  it("treats negative zero as non-negative for display", () => {
    expect(trimTrailingZeros("-0.000")).toBe("0");
  });
});
