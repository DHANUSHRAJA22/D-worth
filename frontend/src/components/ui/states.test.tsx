import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { EmptyState, ErrorState, LoadingState, Notice, StatusPill } from "@/components/ui/States";

describe("LoadingState", () => {
  it("announces loading status", () => {
    render(<LoadingState label="Loading valuation…" />);
    const status = screen.getByRole("status");
    expect(status).toHaveAttribute("aria-live", "polite");
    expect(status).toHaveTextContent("Loading valuation…");
  });
});

describe("EmptyState", () => {
  it("renders a title, description and optional action", () => {
    render(
      <EmptyState
        title="No positions to value yet"
        description="Create an account and record a valuation."
        action={<button type="button">Get started</button>}
      />,
    );
    expect(screen.getByText("No positions to value yet")).toBeInTheDocument();
    expect(screen.getByText("Create an account and record a valuation.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Get started" })).toBeInTheDocument();
  });
});

describe("ErrorState", () => {
  it("announces the error and calls retry from the keyboard-accessible button", async () => {
    const onRetry = vi.fn();
    const user = userEvent.setup();
    render(
      <ErrorState title="Unable to load valuation" message="Network unavailable" onRetry={onRetry} />,
    );
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Unable to load valuation");
    expect(alert).toHaveTextContent("Network unavailable");
    const retry = screen.getByRole("button", { name: "Try again" });
    retry.focus();
    await user.keyboard("{Enter}");
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("omits the retry button when no handler is supplied", () => {
    render(<ErrorState message="Something failed" />);
    expect(screen.getByText("Something went wrong")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });
});

describe("Notice", () => {
  it("uses an alert role for errors and a status role for other tones", () => {
    const { rerender } = render(
      <Notice tone="warning" title="Partial total">
        Some positions are excluded.
      </Notice>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Partial total");
    rerender(
      <Notice tone="error" title="Sync failed">
        Adapter error
      </Notice>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Sync failed");
  });
});

describe("StatusPill", () => {
  it("renders readable status labels", () => {
    const { rerender } = render(<StatusPill status="succeeded" />);
    expect(screen.getByText("Succeeded")).toHaveAttribute("data-status", "succeeded");
    rerender(<StatusPill status="partial" />);
    expect(screen.getByText("Partial")).toHaveAttribute("data-status", "partial");
    rerender(<StatusPill status="superseded" />);
    expect(screen.getByText("Superseded")).toHaveAttribute("data-status", "superseded");
  });
});
