import { Suspense } from "react";

import { ChatWorkspace } from "@/components/chat/chat-workspace";

export const metadata = { title: "Process Simulation" };

export default function SimulationPage() {
  return (
    <div className="h-full">
      <Suspense>
        <ChatWorkspace defaultMode="simulation" lockMode />
      </Suspense>
    </div>
  );
}
