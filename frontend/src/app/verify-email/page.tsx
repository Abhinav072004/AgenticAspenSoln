"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";

import { Alert, Card, Logo, Spinner } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

function Verify() {
  const token = useSearchParams().get("token") || "";
  const [state, setState] = useState<"loading" | "ok" | "error">("loading");
  const [msg, setMsg] = useState("");
  useEffect(() => {
    api("/auth/verify-email", { method: "POST", json: { token } })
      .then(() => setState("ok"))
      .catch((e) => {
        setState("error");
        setMsg(e instanceof ApiError ? e.message : "Verification failed.");
      });
  }, [token]);
  return (
    <div className="flex min-h-dvh items-center justify-center px-4">
      <Card className="w-full max-w-sm space-y-4 p-6">
        <Logo />
        {state === "loading" && <Spinner />}
        {state === "ok" && <Alert tone="success">Your email address is verified.</Alert>}
        {state === "error" && <Alert tone="error">{msg}</Alert>}
        <Link href="/app" className="block text-sm font-medium text-accent hover:underline">
          Continue to ASPEN.AI →
        </Link>
      </Card>
    </div>
  );
}

export default function VerifyEmailPage() {
  return (
    <Suspense>
      <Verify />
    </Suspense>
  );
}
