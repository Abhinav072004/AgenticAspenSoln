import { AppShell } from "@/components/app-shell";
import { AuthProvider } from "@/components/auth";
import { Spinner } from "@/components/ui";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthProvider
      fallback={
        <div className="flex h-dvh items-center justify-center">
          <Spinner className="size-6" />
        </div>
      }
    >
      <AppShell>{children}</AppShell>
    </AuthProvider>
  );
}
