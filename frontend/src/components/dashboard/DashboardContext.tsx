"use client";

import { createContext, useContext } from "react";

import type { Dispatch, SetStateAction } from "react";
import type { useMarketRefresh } from "./RefreshPricesButton";
import type { UserOut } from "@/lib/types";

export interface DashboardContextValue {
  user: UserOut;
  amountsHidden: boolean;
  setAmountsHidden: Dispatch<SetStateAction<boolean>>;
  marketRefresh: ReturnType<typeof useMarketRefresh>;
  /** Bumped after any mutation or market refresh so views refetch fresh data. */
  dataVersion: number;
  bumpDataVersion: () => void;
  /** Opens the global Add-investment wizard from anywhere in the shell. */
  openAddInvestment: () => void;
  /** Redirects to sign-in when the API reports the session expired. */
  handleUnauthorized: () => void;
  /** health.fixture_mode; null until health loads. Drives the fixture banner. */
  fixtureMode: boolean | null;
}

const DashboardContext = createContext<DashboardContextValue | null>(null);

export const DashboardProvider = DashboardContext.Provider;

/** Access the shared dashboard shell state; must be used inside DashboardShell. */
export function useDashboard(): DashboardContextValue {
  const value = useContext(DashboardContext);
  if (!value) {
    throw new Error("useDashboard must be used within a DashboardProvider");
  }
  return value;
}