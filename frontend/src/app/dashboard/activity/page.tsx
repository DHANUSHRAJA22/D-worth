import type { Metadata } from "next";

import { ActivityView } from "@/components/dashboard/ActivityView";

export const metadata: Metadata = {
  title: "Activity · D-worth",
};

export default function ActivityPage() {
  return <ActivityView />;
}