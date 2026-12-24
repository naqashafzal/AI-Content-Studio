"use client";

import { useState } from "react";
import { ImageIcon, LoaderCircle, KeyRound, ExternalLink, Trash2 } from "lucide-react";
import { apiFetch, API_BASE_URL } from "@/lib/api";
import { errorText } from "./SingleVideo";

export type PictureStatus = {
  order: string[]; active: string; active_name: string; quality: string; hf_token_set: boolean;
  pollinations_token_set?: boolean; paused: Record<string, string>;
};
type TestResult = { engine: string; engine_name: string; size: string; seconds: number; image: string; status: PictureStatus };

const post = (url: string, body?: unknown) => apiFetch(`${API_BASE_URL}${url}`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body),
});

/** Shows which engine draws the pictures and lets the user add the free token for the sharp one. */
export default function PictureQuality({ status, onChanged }: { status?: PictureStatus; onChanged: () => void }) {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [test, setTest] = useState<TestResult | null>(null);
  const [showSteps, setShowSteps] = useState(false);
  const current = test?.status || status;
  const quality = current?.quality || "";
  const sharp = quality === "high" || quality === "good";
  const badge = sharp ? "Sharp pictures" : quality === "limited" ? "Sharp, but only a few pictures per day"
    : quality === "none" ? "No engine available" : quality === "basic" ? "Basic pictures" : "Depends on your keys";

  const run = async (name: string, fn: () => Promise<void>) => {
    setBusy(name); setError("");
    try { await fn(); onChanged(); }
    catch (e) { setError(errorText(e)); }
    finally { setBusy(""); }
  };

  const drawTest = () => run("test", async () => { setTest(await (await post("/api/autopilot/pictures/test")).json()); });
  const saveToken = (e: React.FormEvent) => {
    e.preventDefault();
    void run("save", async () => {
      await post("/api/autopilot/settings", { hf_token: token.trim() });
      setToken(""); setShowSteps(false);
      setTest(await (await post("/api/autopilot/pictures/test")).json());
    });
  };
  const removeToken = () => {
    if (!confirm("Remove the Hugging Face token?")) return;
    void run("remove", async () => { await post("/api/autopilot/settings", { hf_token: "" }); setTest(null); });
  };

  return (
    <div className="glass-card p-6 space-y-4">
      <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 flex items-center gap-2">
        <ImageIcon className="h-4 w-4 text-[#66fcf1]" /> Picture quality
      </h2>
      <div className="flex flex-wrap items-center gap-3">
        <span className={`px-2.5 py-1 rounded-lg border text-xs font-bold ${sharp ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300" : "border-amber-500/40 bg-amber-500/10 text-amber-300"}`}>
          {badge}
        </span>
        <span className="text-sm text-zinc-300">Drawn by: <b className="text-white">{current?.active_name || "…"}</b></span>
        <button onClick={drawTest} disabled={busy !== ""} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
          {busy === "test" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <ImageIcon className="h-3.5 w-3.5" />} Draw a test picture
        </button>
      </div>
      {current?.paused?.flux_space && <p className="text-xs text-amber-300">Sharp engine (FLUX) is resting: {current.paused.flux_space}.</p>}
      <p className="text-xs text-zinc-400">
        Every picture is checked before it goes into a video: it must show what the voice is talking about. If the drawn picture
        is wrong, the tool looks for a free real photo (NASA, Wikimedia Commons, iNaturalist), and if nothing fits it shows an
        animated graphic instead of a wrong picture.
      </p>
      <p className="text-xs text-zinc-400">
        The sharp engine (FLUX) is free, but without an account it only draws a few pictures per day. After that explainer
        videos use real photos and animated graphics; the basic engine (soft pictures, one every 45 seconds) is only used
        for story videos with drawn characters. <b className="text-zinc-200">A free Hugging Face token gives the sharp engine more pictures per day.</b>
      </p>

      {current?.hf_token_set ? (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <span className="text-emerald-300">Hugging Face token is saved.</span>
          <button onClick={removeToken} disabled={busy !== ""} className="px-2.5 py-1 rounded-lg bg-white/5 border border-white/10 text-xs font-bold text-rose-300 flex items-center gap-1.5"><Trash2 className="h-3 w-3" /> Remove</button>
        </div>
      ) : (
        <>
          <button onClick={() => setShowSteps(s => !s)} className="text-sm font-bold text-[#66fcf1] flex items-center gap-1.5"><KeyRound className="h-4 w-4" /> Add a free Hugging Face token (2 minutes)</button>
          {showSteps && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <ol className="text-sm text-zinc-300 space-y-1.5 list-decimal pl-5">
                <li>Open <a className="text-[#66fcf1] underline" href="https://huggingface.co/join" target="_blank" rel="noreferrer">huggingface.co/join <ExternalLink className="inline h-3 w-3" /></a> and make a free account.</li>
                <li>Open <a className="text-[#66fcf1] underline" href="https://huggingface.co/settings/tokens" target="_blank" rel="noreferrer">Settings → Access Tokens <ExternalLink className="inline h-3 w-3" /></a>.</li>
                <li>Press <b>Create new token</b>, choose type <b>Read</b>, give any name, press Create.</li>
                <li>Copy the token (it starts with <code>hf_</code>) and paste it here.</li>
              </ol>
              <form onSubmit={saveToken} className="space-y-3">
                <input className="modern-input" type="password" autoComplete="off" required value={token} onChange={e => setToken(e.target.value)} placeholder="hf_…" />
                <button type="submit" disabled={busy !== ""} className="btn-primary !w-auto px-5 py-2.5 text-xs flex items-center gap-2">
                  {busy === "save" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />} Save and test
                </button>
                <p className="text-[11px] text-zinc-500">The token stays on your own server. It is only sent to Hugging Face when a picture is drawn.</p>
              </form>
            </div>
          )}
        </>
      )}

      {error && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{error}</div>}
      {test && (
        <div className="space-y-2">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={test.image} alt="Test picture" className="rounded-xl border border-white/10 max-h-72" />
          <p className="text-xs text-zinc-400">Test picture by <b className="text-white">{test.engine_name}</b> · {test.size} · {test.seconds} s</p>
        </div>
      )}
    </div>
  );
}
