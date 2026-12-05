import { Suspense } from "react";

import { ChatWorkspace } from "@/components/chat/chat-workspace";
import { SimTabs } from "@/components/simulation/sim-tabs";

export const metadata = { title: "Process Simulation" };

export default function SimulationPage() {
  return (
    <div className="flex h-full flex-col">
      <SimTabs />
      <div className="min-h-0 flex-1">
        <Suspense>
          <ChatWorkspace defaultMode="simulation" lockMode />
        </Suspense>
      </div>
    </div>
  );
}
