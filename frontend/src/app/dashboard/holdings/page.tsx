import type { Metadata } from "next";

import { HoldingsView } from "@/components/dashboard/HoldingsView";

export const metadata: Metadata = {
  title: "Holdings · D-worth",
};

export default function HoldingsPage() {
  return <HoldingsView />;
}