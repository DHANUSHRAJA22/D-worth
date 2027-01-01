import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  AsOfTimestamp,
  FreshnessBadge,
  ManualBadge,
  SourceLabel,
  UnpricedWarning,
} from "@/components/provenance";

describe("FreshnessBadge", () => {
  it("renders each recorded freshness distinctively and never relabels EOD as live", () => {
    const { rerender } = render(<FreshnessBadge freshness="eod" />);
    const eod = screen.getByText("EOD");
    expect(eod).toHaveAttribute("data-freshness", "eod");
    expect(eod).toHaveAttribute("title", "End-of-day data, not live");
    expect(screen.queryByText("Live")).not.toBeInTheDocument();

    rerender(<FreshnessBadge freshness="live" />);
    expect(screen.getByText("Live")).toHaveAttribute("data-freshness", "live");

    rerender(<FreshnessBadge freshness="delayed" />);
    expect(screen.getByText("Delayed")).toHaveAttribute("data-freshness", "delayed");

    rerender(<FreshnessBadge freshness="manual" />);
    expect(screen.getByText("Manual")).toHaveAttribute("data-freshness", "manual");

    rerender(<FreshnessBadge freshness="intraday" />);
    expect(screen.getByText("Intraday")).toHaveAttribute("data-freshness", "intraday");
  });
});

describe("SourceLabel", () => {
  it("shows the recorded source verbatim", () => {
    const { container } = render(<SourceLabel source="fixture" />);
    expect(screen.getByText("fixture")).toBeInTheDocument();
    const label = container.querySelector("[data-source]");
    expect(label).toHaveAttribute("data-source", "fixture");
    expect(label).toHaveTextContent("Source: fixture");
  });

  it("supports a custom label and handles blank sources", () => {
    const { rerender } = render(<SourceLabel source="amfi" label="NAV source" />);
    expect(screen.getByText("amfi").parentElement).toHaveTextContent("NAV source: amfi");
    rerender(<SourceLabel source="   " />);
    expect(screen.getByText("unknown")).toBeInTheDocument();
  });
});

describe("AsOfTimestamp", () => {
  it("renders UTC timestamps inside a semantic time element", () => {
    render(<AsOfTimestamp asOf="2026-12-29T10:00:00Z" />);
    const time = screen.getByText("29 Dec 2026, 10:00 UTC");
    expect(time.tagName).toBe("TIME");
    expect(time).toHaveAttribute("datetime", "2026-12-29T10:00:00Z");
    expect(time.parentElement).toHaveTextContent("As of 29 Dec 2026, 10:00 UTC");
  });

  it("renders date-only values and custom prefixes", () => {
    const { rerender } = render(<AsOfTimestamp asOf="2026-12-29" label="Fetched" />);
    expect(screen.getByText("29 Dec 2026")).toHaveAttribute("datetime", "2026-12-29");
    expect(screen.getByText("29 Dec 2026").parentElement).toHaveTextContent(
      "Fetched 29 Dec 2026",
    );
    rerender(<AsOfTimestamp asOf="2027-01-15" />);
    expect(screen.getByText("15 Jan 2027")).toBeInTheDocument();
  });
});

describe("ManualBadge", () => {
  it("labels manually entered values", () => {
    render(<ManualBadge />);
    const badge = screen.getByText("Manual");
    expect(badge).toHaveAttribute("title", "Manually entered value");
  });
});

describe("UnpricedWarning", () => {
  it("renders nothing for a clean priced position", () => {
    const { container } = render(<UnpricedWarning status="priced" warning={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders the backend warning for unpriced positions", () => {
    render(
      <UnpricedWarning
        status="unpriced"
        warning="No price available for Fixture Alpha on or before 2026-12-29"
      />,
    );
    const note = screen.getByRole("note");
    expect(note).toHaveAttribute("data-status", "unpriced");
    expect(note).toHaveTextContent("Unpriced:");
    expect(note).toHaveTextContent("No price available for Fixture Alpha");
  });

  it("has an explicit fallback instead of showing zero", () => {
    render(<UnpricedWarning status="unpriced" warning={null} />);
    const note = screen.getByRole("note");
    expect(note).toHaveTextContent("excluded from the total");
    expect(note).not.toHaveTextContent("0.00");
  });

  it("renders an explicit unconvertible warning", () => {
    render(
      <UnpricedWarning
        status="unconvertible"
        warning="No USD/INR FX rate available on or before 2026-12-29"
      />,
    );
    const note = screen.getByRole("note");
    expect(note).toHaveAttribute("data-status", "unconvertible");
    expect(note).toHaveTextContent("Unconvertible:");
    expect(note).toHaveTextContent("No USD/INR FX rate available");
  });

  it("renders stale warnings for priced positions without relabelling freshness", () => {
    render(
      <UnpricedWarning
        status="priced"
        stale
        warning="Price is stale: fixture eod_close as of 2026-12-29"
      />,
    );
    const note = screen.getByRole("note");
    expect(note).toHaveAttribute("data-stale", "true");
    expect(note).toHaveTextContent("Stale: Price is stale: fixture eod_close as of 2026-12-29");
    expect(note).not.toHaveTextContent("Live");
  });

  it("renders a fallback stale warning when only the stale flag is set", () => {
    render(<UnpricedWarning status="priced" stale />);
    expect(screen.getByRole("note")).toHaveTextContent(
      "Stale: This value is stale but is still included in the total.",
    );
  });
});
