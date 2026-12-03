"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { api, ApiError } from "@/lib/api";

import { Alert, Button, Card, Input, Label, Logo, Select } from "./ui";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const params = useSearchParams();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [userTypes, setUserTypes] = useState<{ key: string; label: string }[]>([]);

  useEffect(() => {
    if (mode === "register") api<{ user_types: { key: string; label: string }[] }>("/domains").then((d) => setUserTypes(d.user_types)).catch(() => {});
  }, [mode]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setLoading(true);
    const f = new FormData(e.currentTarget);
    try {
      const body: Record<string, string> = { email: String(f.get("email")), password: String(f.get("password")) };
      if (mode === "register") {
        body.full_name = String(f.get("full_name") || "");
        body.user_type = String(f.get("user_type") || "");
      }
      await api(`/auth/${mode}`, { method: "POST", json: body });
      const next = params.get("next");
      router.replace(next && next.startsWith("/app") ? next : "/app");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reach the server.");
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <Link href="/" className="mb-8 flex justify-center">
          <Logo className="text-lg" />
        </Link>
        <Card className="p-6">
          <h1 className="text-lg font-semibold">{mode === "login" ? "Welcome back" : "Create your account"}</h1>
          <p className="mb-5 mt-1 text-sm text-muted">{mode === "login" ? "Log in to your engineering workspace." : "Free during the beta. No credit card."}</p>
          <form onSubmit={onSubmit} className="space-y-4">
            {mode === "register" && (
              <div>
                <Label htmlFor="full_name">Full name</Label>
                <Input id="full_name" name="full_name" autoComplete="name" maxLength={200} />
              </div>
            )}
            <div>
              <Label htmlFor="email">Email</Label>
              <Input id="email" name="email" type="email" autoComplete="email" required />
            </div>
            <div>
              <Label htmlFor="password" hint={mode === "register" ? "(8+ characters, letters and numbers)" : undefined}>
                Password
              </Label>
              <Input id="password" name="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={8} />
            </div>
            {mode === "register" && (
              <div>
                <Label htmlFor="user_type">I am a…</Label>
                <Select id="user_type" name="user_type" defaultValue="">
                  <option value="">Select (optional)</option>
                  {userTypes.map((u) => (
                    <option key={u.key} value={u.key}>
                      {u.label}
                    </option>
                  ))}
                </Select>
              </div>
            )}
            {error && <Alert tone="error">{error}</Alert>}
            <Button type="submit" className="w-full" loading={loading}>
              {mode === "login" ? "Log in" : "Create account"}
            </Button>
          </form>
        </Card>
        <p className="mt-4 text-center text-sm text-muted">
          {mode === "login" ? (
            <>
              New to ASPEN.AI?{" "}
              <Link href="/register" className="font-medium text-accent hover:underline">
                Create an account
              </Link>
            </>
          ) : (
            <>
              Already registered?{" "}
              <Link href="/login" className="font-medium text-accent hover:underline">
                Log in
              </Link>
            </>
          )}
        </p>
      </div>
    </div>
  );
}
