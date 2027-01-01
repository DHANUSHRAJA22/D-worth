import type { Metadata } from "next";

import { ConnectionsView } from "@/components/dashboard/ConnectionsView";

export const metadata: Metadata = {
  title: "Connections · D-worth",
};

export default function ConnectionsPage() {
  return <ConnectionsView />;
}