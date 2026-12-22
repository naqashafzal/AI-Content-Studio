"use client";

import { useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ShieldCheck, Loader2 } from "lucide-react";
import { API_BASE_URL } from "@/lib/api";

export default function Login() {
  const router = useRouter();
  const [token, setToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/api/session`, {
        method: "POST",
        credentials: "include",
        headers: { Accept: "application/json" },
        body: new URLSearchParams({ token: token.trim() }),
      });
      if (!response.ok) throw new Error("Sign-in failed. Check your Studio token.");
      // Confirm the cookie was accepted before leaving the sign-in screen.
      const session = await fetch(`${API_BASE_URL}/api/config`, { credentials: "include", cache: "no-store" });
      if (!session.ok) {
        throw new Error("Session could not be established. For localhost HTTP, set STUDIO_SECURE_COOKIES=false on the backend; use HTTPS in production.");
      }
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not connect to Studio.");
    } finally {
      setToken("");
      setLoading(false);
    }
  }

  return (
    <div className="min-h-[70vh] grid place-items-center">
      <form onSubmit={signIn} className="glass-card max-w-md w-full p-7 space-y-5">
        <div className="flex items-center gap-3">
          <ShieldCheck className="h-8 w-8 text-[#66fcf1]" />
          <div>
            <h1 className="text-xl font-bold text-white">Unlock AI Content Studio</h1>
            <p className="text-xs text-zinc-400">Your private Studio workspace</p>
          </div>
        </div>
        <p className="text-sm text-zinc-300">Use your configured Studio token. For a local installation, find the generated token in <code className="text-[#66fcf1]">data/studio-token</code> in the project folder.</p>
        <label className="block text-xs font-bold text-zinc-300">
          Studio token
          <input className="modern-input mt-2" type="password" value={token} onChange={event => setToken(event.target.value)} autoComplete="current-password" required />
        </label>
        {error && <p role="alert" className="text-sm text-rose-300">{error}</p>}
        <button type="submit" disabled={loading || !token.trim()} className="btn-primary disabled:opacity-50">
          {loading && <Loader2 className="h-4 w-4 animate-spin" />} Sign in
        </button>
      </form>
    </div>
  );
}
