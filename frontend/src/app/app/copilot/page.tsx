import { Suspense } from "react";

import { ChatWorkspace } from "@/components/chat/chat-workspace";

export const metadata = { title: "AI Copilot" };

export default function CopilotPage() {
  return (
    <div className="h-full">
      <Suspense>
        <ChatWorkspace />
      </Suspense>
    </div>
  );
}
