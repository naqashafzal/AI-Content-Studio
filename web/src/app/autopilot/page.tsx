"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Bot, Play, Pause, Trash2, RefreshCw, Plus, Coins, Cpu, KeyRound, Users, Rocket,
  ExternalLink, Upload, Tv, LoaderCircle, ChevronDown, ChevronUp, Film, FileText, Newspaper, Smartphone,
} from "lucide-react";
import { apiFetch, API_BASE_URL, getMediaUrl } from "@/lib/api";
import { ScriptVideoForm, BlogVideoForm, errorText } from "./SingleVideo";
import PictureQuality, { type PictureStatus } from "./PictureQuality";
import DailyPlan, { type DailyStatus, type YoutubeStatus } from "./DailyPlan";

type Bible = {
  channel_name?: string; tagline?: string; audience?: string; tone?: string; visual_style?: string;
  recurring_character?: string; content_pillars?: string[]; title_formula?: string; made_for_kids?: boolean;
};
type Channel = {
  id: string; name: string; idea: string; format: string; length: string; language: string;
  videos_per_day: number; upload: string; voice: string; active: boolean; next_run: number;
  bible: Bible | null; plan_error?: string; waiting_reason?: string; youtube?: { title: string } | null;
  youtube_connected: boolean; youtube_uses_main_account: boolean; videos_today: number;
  topics_done_count: number; recent_topics: string[]; product_info?: string;
  also_short?: boolean; source_kind?: string; visuals?: string;
};
type Episode = {
  id: string; channel_id: string; job_id: string; status: string; stage: string; topic: string; title: string;
  plan: string; tokens_used: number; video_path: string; youtube_url: string; error: string; created_at: number;
  last_log: string; trigger: string;
  source?: string; short_path?: string; short_youtube_url?: string; upload_state?: string;
  quality?: { ok: boolean; score: number; critical: string[]; warnings: string[] };
};
type Overview = {
  channels: Channel[]; episodes: Episode[]; plan_today: string;
  budget: { daily_budget: number; used_today: number; remaining: number; tokens_per_video: number; videos_possible_today: number };
  history: { date: string; tokens: number }[];
  providers: Record<string, { connected: boolean; month_tokens?: number; error?: string }>;
  settings: { daily_token_budget: number; autopilot_enabled: boolean; provider_order: string; freellmapi_key_set: boolean; youtube_client_set: boolean };
  youtube?: YoutubeStatus;
  daily?: DailyStatus;
  pictures?: PictureStatus;
};
type Options = {
  formats: Record<string, string>; lengths: string[]; uploads: string[]; voices: string[];
  agents: { key: string; name: string; emoji: string; skill: string }[];
  movie_format?: string; movie_length?: string;
};
type ProviderKey = { id: number; platform: string; label: string; status: string; keyless: boolean; month_tokens: number };

const PROVIDER_HELP: { platform: string; label: string; hint: string; url: string }[] = [
  { platform: "cloudflare", label: "Cloudflare Workers AI (best free pictures: FLUX)", hint: "account_id:api_token", url: "https://dash.cloudflare.com/profile/api-tokens" },
  { platform: "pollinations", label: "Pollinations (pictures, faster with a key)", hint: "your Pollinations token", url: "https://auth.pollinations.ai" },
  { platform: "groq", label: "Groq (fast text)", hint: "gsk_...", url: "https://console.groq.com/keys" },
  { platform: "cerebras", label: "Cerebras (fast text)", hint: "csk-...", url: "https://cloud.cerebras.ai" },
  { platform: "openrouter", label: "OpenRouter (free models)", hint: "sk-or-...", url: "https://openrouter.ai/keys" },
  { platform: "mistral", label: "Mistral (text)", hint: "Mistral API key", url: "https://console.mistral.ai/api-keys" },
  { platform: "github", label: "GitHub Models (text)", hint: "GitHub token", url: "https://github.com/settings/tokens" },
  { platform: "nvidia", label: "NVIDIA NIM (text)", hint: "nvapi-...", url: "https://build.nvidia.com" },
  { platform: "huggingface", label: "Hugging Face (text, pictures)", hint: "hf_...", url: "https://huggingface.co/settings/tokens" },
  { platform: "google", label: "Google AI Studio (Gemini)", hint: "AIza...", url: "https://aistudio.google.com/apikey" },
];

const SHORT_LENGTH = "Short (YouTube Short, ~45 s)";
const LOOKS: [string, string][] = [
  ["", "Automatic (3D and 2D cartoon in turn)"],
  ["3d", "3D cartoon animation"],
  ["2d", "2D cartoon animation (flat, outlines)"],
  ["pictures", "Explainer with pictures and photos"],
];
type Tab = "channel" | "script" | "blog";
const TABS: { key: Tab; label: string; icon: typeof Bot }[] = [
  { key: "channel", label: "Daily channel", icon: Bot },
  { key: "script", label: "My script", icon: FileText },
  { key: "blog", label: "Blog post", icon: Newspaper },
];

const fmtNum = (n: number) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)}M` : n >= 1000 ? `${Math.round(n / 1000)}k` : `${n}`);
const fmtTime = (t: number) => (t ? new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "—");

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    done: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    running: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    queued: "bg-zinc-500/15 text-zinc-300 border-zinc-500/30",
    failed: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  };
  return <span className={`px-2 py-0.5 rounded-md border text-[11px] font-bold uppercase ${map[status] || map.queued}`}>{status}</span>;
}

export default function AutopilotPage() {
  const [data, setData] = useState<Overview | null>(null);
  const [opts, setOpts] = useState<Options | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [keys, setKeys] = useState<ProviderKey[] | null>(null);
  const [showKeys, setShowKeys] = useState(false);

  // new channel form
  const [idea, setIdea] = useState("");
  const [name, setName] = useState("");
  const [format, setFormat] = useState("Infographic Explainer");
  const [length, setLength] = useState("Medium (~3 min)");
  const [language, setLanguage] = useState("English");
  const [perDay, setPerDay] = useState("1");
  const [upload, setUpload] = useState("private");
  const [voice, setVoice] = useState("");
  const [productInfo, setProductInfo] = useState("");
  const [postAs, setPostAs] = useState<"video" | "short" | "both">("video");
  const [look, setLook] = useState("");
  const [tab, setTab] = useState<Tab>("channel");
  const [scriptSeed, setScriptSeed] = useState("");
  const [formNotice, setFormNotice] = useState("");

  // free AI settings
  const [budgetInput, setBudgetInput] = useState("");
  const [newKeyPlatform, setNewKeyPlatform] = useState("cloudflare");
  const [newKey, setNewKey] = useState("");
  const [testResult, setTestResult] = useState("");

  const load = useCallback(async () => {
    try {
      const r = await apiFetch(`${API_BASE_URL}/api/autopilot/overview`);
      const d: Overview = await r.json();
      setData(d);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const loadKeys = useCallback(async () => {
    try {
      const r = await apiFetch(`${API_BASE_URL}/api/autopilot/provider-keys`);
      setKeys((await r.json()).keys || []);
    } catch (e) {
      setKeys([]);
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    let alive = true;
    apiFetch(`${API_BASE_URL}/api/autopilot/options`).then(r => r.json()).then(o => { if (alive) setOpts(o); }).catch(() => {});
    const tick = () => { if (alive) void load(); };
    tick();
    const t = setInterval(tick, 8000);
    return () => { alive = false; clearInterval(t); };
  }, [load]);

  const act = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(label);
    try { await fn(); await load(); }
    catch (e) { alert(errorText(e)); }
    finally { setBusy(""); }
  };

  const post = (url: string, body?: unknown, method = "POST") => apiFetch(`${API_BASE_URL}${url}`, {
    method, headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body),
  });

  // A pasted full script is not a channel idea: move it to the "My script" tab.
  const moveToScript = () => {
    setScriptSeed(idea); setIdea(""); setTab("script");
    setFormNotice("Your text was moved here, because it is a full script. Press “Check what will be spoken”.");
  };

  const isFilm = Boolean(opts?.movie_format) && format === opts?.movie_format;
  const createChannel = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy("create"); setFormNotice("");
    try {
      await post("/api/autopilot/channels", {
        idea, name, format, length: isFilm ? (opts?.movie_length || length) : postAs === "short" ? SHORT_LENGTH : length, language,
        videos_per_day: parseFloat(perDay) || 1, upload, voice, product_info: productInfo, start_now: true,
        also_short: postAs === "both" && !isFilm, visuals: look,
      });
      setIdea(""); setName(""); setProductInfo("");
      await load();
    } catch (err) {
      const text = errorText(err);
      if (text.includes("full video script")) moveToScript();
      else alert(text);
    } finally { setBusy(""); }
  };

  const accounts = (data?.channels || []).filter(c => c.youtube_connected && !c.source_kind)
    .map(c => ({ id: c.id, name: c.youtube?.title || c.name || "Channel account" }));
  const channels = (data?.channels || []).filter(c => !c.source_kind);
  // the channels the daily plan works for (single videos never wait for the switch)
  const dailyChannels = channels.filter(c => c.active && c.videos_per_day > 0);
  const planOn = Boolean(data?.daily?.active);
  const shareTotal = dailyChannels.filter(c => c.format !== opts?.movie_format).reduce((n, c) => n + c.videos_per_day, 0);
  // in the daily plan a channel's number is its share of the day's videos
  const shareText = (c: Channel) => {
    if (c.format === opts?.movie_format) return `the daily short film (${data?.daily?.plan.movies ?? 1} a day)`;
    const part = shareTotal > 0 ? Math.round(((data?.daily?.plan.videos ?? 0) * c.videos_per_day) / shareTotal) : 0;
    return `about ${part} of the ${data?.daily?.plan.videos ?? 0} daily videos`;
  };
  const addFilmChannel = () => void act("film", () => post("/api/autopilot/channels", {
    idea: "Short animated films: funny, warm adventure stories with two cartoon friends, for the whole family",
    name: "Daily Short Film", format: opts?.movie_format || "Short Movie", length: opts?.movie_length || "Medium (~3 min)",
    language: "English", videos_per_day: 1, upload: dailyChannels[0]?.upload || "private", start_now: true,
  }));

  // YouTube: Google keys box + result of the Google sign-in (the callback returns here with ?youtube=...).
  const [ytSetup, setYtSetup] = useState(false);
  const [ytId, setYtId] = useState("");
  const [ytSecret, setYtSecret] = useState("");
  const [ytNotice, setYtNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const result = q.get("youtube");
    if (!result) return;
    const reason = q.get("reason") || "";
    const notice = result === "connected"
      ? { ok: true, text: "YouTube is connected. New videos can now be uploaded automatically." }
      : result === "cancelled"
        ? { ok: false, text: reason === "access_denied"
            ? "Google sign-in was cancelled, or this Google account is not allowed yet. In Google Cloud, open \"Audience\" and add your Gmail address under Test users (or press Publish app), then try again."
            : `Google sign-in was not finished (${reason || "cancelled"}).` }
        : { ok: false, text: reason || "Google sign-in failed. Please try again." };
    window.history.replaceState(null, "", window.location.pathname);
    // Shown once, after the page has drawn (the address is already cleaned, so a re-run finds nothing).
    const t = setTimeout(() => setYtNotice(notice), 0);
    return () => clearTimeout(t);
  }, []);

  const yt = data?.youtube;
  const ytReady = Boolean(yt?.client_set);

  const connectYoutube = (cid: string) => {
    if (!ytReady) {
      setYtSetup(true);
      setTimeout(() => document.getElementById("youtube-setup")?.scrollIntoView({ behavior: "smooth", block: "center" }), 50);
      return;
    }
    void act("yt" + cid, async () => {
      const q = cid ? `target=${encodeURIComponent(cid)}` : "back=autopilot";
      const r = await apiFetch(`${API_BASE_URL}/api/social/youtube/auth?${q}`);
      const d = await r.json();
      if (d.auth_url) window.location.href = d.auth_url;
    });
  };

  const saveYoutubeKeys = (e: React.FormEvent) => {
    e.preventDefault();
    void act("ytkeys", async () => {
      await post("/api/autopilot/settings", { youtube_client_id: ytId, youtube_client_secret: ytSecret });
      setYtId(""); setYtSecret(""); setYtSetup(false);
      setYtNotice({ ok: true, text: "Google keys saved. Now press Connect YouTube." });
    });
  };

  const disconnectYoutube = (cid: string) => {
    if (!confirm("Disconnect this YouTube account? Videos will no longer be uploaded to it.")) return;
    void act("ytoff" + cid, () => post(`/api/social/youtube/disconnect?target=${encodeURIComponent(cid)}`));
  };

  const copyRedirect = () => {
    void navigator.clipboard?.writeText(yt?.redirect_uri || "").then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000); });
  };

  const b = data?.budget;
  const usedPct = b ? Math.min(100, Math.round((b.used_today / Math.max(1, b.daily_budget)) * 100)) : 0;
  const maxHist = Math.max(1, ...(data?.history || []).map(h => h.tokens));
  const channelName = (id: string) => {
    const c = data?.channels.find(x => x.id === id);
    return c ? (c.source_kind === "script" ? "From my script" : c.source_kind === "blog" ? "From a blog post" : c.name || c.bible?.channel_name || c.idea.slice(0, 30)) : "deleted channel";
  };

  return (
    <div className="max-w-[1500px] mx-auto animate-in fade-in duration-500 space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold text-white tracking-tight flex items-center gap-3">
            <Bot className="h-8 w-8 text-[#66fcf1]" /> YouTube Autopilot
          </h1>
          <p className="text-zinc-400 mt-1 max-w-3xl">
            The AI team writes, animates, voices, edits and uploads videos by itself, using only free AI tokens: a
            {" "}<b className="text-zinc-200">daily plan</b> of cartoon videos, Shorts and one short film, plus single videos from
            {" "}<b className="text-zinc-200">your own script</b> or a <b className="text-zinc-200">blog post</b>.
          </p>
        </div>
      </div>

      {error && <div className="glass-card p-4 border border-rose-500/40 text-rose-300 text-sm">{error}</div>}

      {data && (
        <DailyPlan daily={data.daily} enabled={data.settings.autopilot_enabled} youtube={yt}
          uploadModes={dailyChannels.map(c => c.upload)}
          tokens={b ? { used: b.used_today, budget: b.daily_budget } : undefined} busy={busy}
          save={(label, body) => void act(label, () => post("/api/autopilot/settings", body))}
          addFilmChannel={addFilmChannel} reconnect={() => connectYoutube("")} />
      )}

      {/* ---------- status cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="glass-card p-5">
          <div className="text-xs font-bold text-zinc-500 uppercase tracking-wider flex items-center gap-2"><Coins className="h-4 w-4 text-[#66fcf1]" /> Free tokens today</div>
          <div className="text-2xl font-black text-white mt-2">{b ? `${fmtNum(b.used_today)} / ${fmtNum(b.daily_budget)}` : "…"}</div>
          <div className="h-2 rounded-full bg-white/5 mt-3 overflow-hidden"><div className="h-full bg-gradient-to-r from-[#66fcf1] to-sky-400" style={{ width: `${usedPct}%` }} /></div>
          <div className="text-xs text-zinc-400 mt-2">
            {b ? <>About <b className="text-white">{b.videos_possible_today}</b> more videos fit today (~{fmtNum(b.tokens_per_video)} tokens each). Plan: <b className="text-white">{data?.plan_today}</b></> : ""}
          </div>
        </div>
        <div className="glass-card p-5">
          <div className="text-xs font-bold text-zinc-500 uppercase tracking-wider flex items-center gap-2"><Cpu className="h-4 w-4 text-[#66fcf1]" /> Free AI providers</div>
          <div className="mt-3 space-y-1.5 text-sm">
            {data && Object.entries(data.providers).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between">
                <span className="flex items-center gap-2"><span className={`h-2 w-2 rounded-full ${v.connected ? "bg-emerald-400" : "bg-rose-400"}`} />{{ freellmapi: "FreeLLMAPI", omniroute: "OmniRoute", gemini: "Gemini (direct)" }[k] || k}</span>
                <span className="text-zinc-500 text-xs">{v.connected ? (v.month_tokens != null ? `${fmtNum(v.month_tokens)} this month` : "ready") : "not connected"}</span>
              </div>
            ))}
          </div>
          <div className="text-[11px] text-zinc-500 mt-2">Order: {data?.settings.provider_order}</div>
        </div>
        <div className="glass-card p-5">
          <div className="text-xs font-bold text-zinc-500 uppercase tracking-wider flex items-center gap-2"><Tv className="h-4 w-4 text-[#66fcf1]" /> YouTube upload</div>
          {!ytReady ? (
            <>
              <p className="text-sm text-amber-300 mt-3">Not connected yet. Step 1: add your two Google keys (one time only).</p>
              <button onClick={() => setYtSetup(true)} className="mt-3 px-3 py-2 rounded-lg bg-[#66fcf1]/15 border border-[#66fcf1]/40 text-[#66fcf1] text-xs font-bold flex items-center gap-1.5">
                <KeyRound className="h-3.5 w-3.5" /> Add Google keys
              </button>
            </>
          ) : yt?.needs_reconnect ? (
            <>
              <p className="text-sm text-rose-300 mt-3"><b>Sign-in expired.</b> Google ended it, so uploads wait in the queue.</p>
              <button onClick={() => connectYoutube("")} className="mt-3 px-3 py-2 rounded-lg bg-white text-black text-xs font-bold flex items-center gap-1.5">
                {busy === "yt" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Tv className="h-3.5 w-3.5" />} Reconnect YouTube
              </button>
            </>
          ) : yt?.main_connected ? (
            <>
              <p className="text-sm text-emerald-300 mt-3">Connected{yt.main_title ? <>: <b>{yt.main_title}</b></> : ""}</p>
              <p className="text-[11px] text-zinc-400 mt-1">{yt.uploads_today ?? 0} uploaded today{yt.waiting ? ` · ${yt.waiting} waiting` : ""}</p>
              <p className="text-[11px] text-zinc-500 mt-1">All channels upload here unless a channel has its own account.</p>
              <div className="flex flex-wrap gap-2 mt-3">
                <button onClick={() => connectYoutube("")} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold">Change account</button>
                <button onClick={() => disconnectYoutube("")} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold text-rose-300">Disconnect</button>
              </div>
            </>
          ) : (
            <>
              <p className="text-sm text-amber-300 mt-3">Google keys are saved. Step 2: sign in with the Google account that owns your YouTube channel.</p>
              <button onClick={() => connectYoutube("")} className="mt-3 px-3 py-2 rounded-lg bg-[#66fcf1]/15 border border-[#66fcf1]/40 text-[#66fcf1] text-xs font-bold flex items-center gap-1.5">
                {busy === "yt" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Tv className="h-3.5 w-3.5" />} Connect YouTube
              </button>
            </>
          )}
          {ytReady && <button onClick={() => setYtSetup(v => !v)} className="mt-2 text-[11px] text-zinc-500 underline">Change Google keys</button>}
        </div>
        <div className="glass-card p-5">
          <div className="text-xs font-bold text-zinc-500 uppercase tracking-wider">Last 14 days (tokens)</div>
          <div className="flex items-end gap-1 h-20 mt-3">
            {(data?.history || []).map(h => (
              <div key={h.date} title={`${h.date}: ${h.tokens.toLocaleString()} tokens`} className="flex-1 bg-[#66fcf1]/60 rounded-t" style={{ height: `${Math.max(4, (h.tokens / maxHist) * 100)}%` }} />
            ))}
          </div>
        </div>
      </div>

      {ytNotice && (
        <div className={`glass-card p-4 text-sm flex items-start justify-between gap-4 ${ytNotice.ok ? "text-emerald-300" : "text-amber-300"}`}>
          <span>{ytNotice.text}</span>
          <button onClick={() => setYtNotice(null)} className="text-xs text-zinc-500 underline shrink-0">Hide</button>
        </div>
      )}

      {ytSetup && (
        <div id="youtube-setup" className="glass-card p-6 space-y-4">
          <div className="flex items-center justify-between gap-4">
            <h2 className="text-sm font-bold text-white uppercase tracking-widest flex items-center gap-2"><Tv className="h-4 w-4 text-[#66fcf1]" /> Connect YouTube: add your Google keys</h2>
            <button onClick={() => setYtSetup(false)} className="text-xs text-zinc-500 underline">Close</button>
          </div>
          <p className="text-sm text-zinc-400">
            Google only lets an app upload to YouTube if the app has its own free &quot;Client ID&quot; and &quot;Client Secret&quot;. You make them once (about 5 minutes), paste them here, and after that connecting is one click.
          </p>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <ol className="text-sm text-zinc-300 space-y-2 list-decimal pl-5">
              <li>Open <a className="text-[#66fcf1] underline" href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noreferrer">Google Cloud → New project</a> and create a project (any name).</li>
              <li>Open <a className="text-[#66fcf1] underline" href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noreferrer">YouTube Data API v3</a> and press <b>Enable</b>.</li>
              <li>Open <a className="text-[#66fcf1] underline" href="https://console.cloud.google.com/auth/overview" target="_blank" rel="noreferrer">Google Auth Platform</a> → <b>Get started</b>. App name: anything. Audience: <b>External</b>. Then in <b>Audience → Test users</b> add your own Gmail address.</li>
              <li>Open <a className="text-[#66fcf1] underline" href="https://console.cloud.google.com/auth/clients" target="_blank" rel="noreferrer">Clients</a> → <b>Create client</b> → type <b>Web application</b>.</li>
              <li>
                Under <b>Authorized redirect URIs</b> press Add URI and paste exactly this:
                <div className="mt-1.5 flex items-center gap-2">
                  <code className="text-[11px] bg-black/50 border border-white/10 rounded px-2 py-1.5 text-[#66fcf1] break-all">{yt?.redirect_uri}</code>
                  <button type="button" onClick={copyRedirect} className="px-2 py-1.5 rounded bg-white/5 border border-white/10 text-[11px] font-bold shrink-0">{copied ? "Copied" : "Copy"}</button>
                </div>
              </li>
              <li>Press <b>Create</b>. Google shows the <b>Client ID</b> and <b>Client secret</b>. Paste both on the right.</li>
            </ol>
            <form onSubmit={saveYoutubeKeys} className="space-y-3">
              <div>
                <label className="block text-[11px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Client ID</label>
                <input value={ytId} onChange={e => setYtId(e.target.value)} required autoComplete="off" className="modern-input" placeholder={yt?.client_id_hint ? `${yt.client_id_hint} (saved)` : "1234567890-abc….apps.googleusercontent.com"} />
              </div>
              <div>
                <label className="block text-[11px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Client secret</label>
                <input value={ytSecret} onChange={e => setYtSecret(e.target.value)} required type="password" autoComplete="new-password" className="modern-input" placeholder="GOCSPX-…" />
              </div>
              <button type="submit" disabled={busy === "ytkeys"} className="btn-primary !w-auto px-5 py-2.5 text-xs flex items-center gap-2">
                {busy === "ytkeys" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />} Save keys
              </button>
              <p className="text-[11px] text-zinc-500">
                The keys stay on your own server. Important: in Google Cloud → Google Auth Platform → <b>Audience</b> press <b>Publish app</b>.
                While the app is in &quot;Testing&quot;, Google ends your sign-in every 7 days and uploads stop until you connect again.
              </p>
            </form>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-8">
        {/* ---------- new channel */}
        <div className="xl:col-span-4 space-y-6">
          <div className="glass-card p-2 grid grid-cols-3 gap-1.5">
            {TABS.map(t => (
              <button key={t.key} type="button" onClick={() => { setTab(t.key); setFormNotice(""); }}
                className={`px-2 py-2.5 rounded-xl text-xs font-bold flex items-center justify-center gap-1.5 transition-all ${tab === t.key ? "bg-white text-black" : "text-zinc-400 hover:bg-white/5"}`}>
                <t.icon className="h-4 w-4" /> {t.label}
              </button>
            ))}
          </div>

          {tab === "script" && (
            <div className="glass-card p-6 space-y-4">
              <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 flex items-center gap-2"><FileText className="h-4 w-4 text-[#66fcf1]" /> My script → video</h2>
              {formNotice && <div className="rounded-xl border border-sky-500/40 bg-sky-500/10 p-3 text-sm text-sky-200">{formNotice}</div>}
              <ScriptVideoForm key={scriptSeed} initialText={scriptSeed} opts={opts} accounts={accounts} onStarted={() => { setScriptSeed(""); void load(); }} />
            </div>
          )}
          {tab === "blog" && (
            <div className="glass-card p-6 space-y-4">
              <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 flex items-center gap-2"><Newspaper className="h-4 w-4 text-[#66fcf1]" /> Blog post → video</h2>
              <BlogVideoForm opts={opts} accounts={accounts} onStarted={() => void load()} />
            </div>
          )}

          {tab === "channel" && <form onSubmit={createChannel} className="glass-card p-6 space-y-4">
            <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 flex items-center gap-2"><Plus className="h-4 w-4 text-[#66fcf1]" /> New daily channel</h2>
            <div>
              <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Your channel idea</label>
              <textarea className="modern-textarea min-h-[110px]" required value={idea} onChange={e => setIdea(e.target.value)}
                placeholder="e.g. Animated what-if videos about the human body and space, like infographic explainers" />
              {idea.length > 500 && (
                <p className="text-xs text-amber-300 mt-1.5">
                  This is a long text. If it is a full script for one video, do not put it here.{" "}
                  <button type="button" onClick={moveToScript} className="underline font-bold">Use it as my script instead</button>
                </p>
              )}
            </div>
            <div>
              <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Type of videos</label>
              <select className="modern-select" value={format} onChange={e => setFormat(e.target.value)}>
                {Object.keys(opts?.formats || { [format]: "" }).map(f => <option key={f} className="bg-black" value={f}>{f}</option>)}
              </select>
              <p className="text-xs text-zinc-500 mt-1.5">{opts?.formats[format]}</p>
            </div>
            {format === "Product Explainer" && (
              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">About your product</label>
                <textarea className="modern-textarea min-h-[90px]" value={productInfo} onChange={e => setProductInfo(e.target.value)}
                  placeholder="Name, website, what it does, price, who it is for. The agents only use these facts." />
              </div>
            )}
            <div>
              <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Look</label>
              <select className="modern-select" value={look} onChange={e => setLook(e.target.value)}>
                {LOOKS.map(([value, text]) => <option key={value} className="bg-black" value={value}>{text}</option>)}
              </select>
            </div>
            {isFilm && <p className="text-xs text-sky-200">A short film is a wide video of about 5 minutes with a full story and &quot;The End&quot;. One is made every day.</p>}
            {!isFilm && <div>
              <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Post on YouTube as</label>
              <div className="grid grid-cols-3 gap-1.5">
                {([["video", "Normal video", Film], ["short", "Shorts only", Smartphone], ["both", "Video + Short", Rocket]] as const).map(([key, text, Icon]) => (
                  <button key={key} type="button" onClick={() => setPostAs(key)}
                    className={`px-2 py-2 rounded-lg border text-xs font-bold flex items-center justify-center gap-1.5 ${postAs === key ? "bg-[#66fcf1]/15 border-[#66fcf1]/50 text-[#66fcf1]" : "bg-white/5 border-white/10 text-zinc-400"}`}>
                    <Icon className="h-3.5 w-3.5" /> {text}
                  </button>
                ))}
              </div>
              <p className="text-xs text-zinc-500 mt-1.5">
                {postAs === "video" ? "A wide video (16:9)." : postAs === "short" ? "A vertical video under 1 minute, posted as a YouTube Short with #Shorts."
                  : "A wide video, plus a vertical teaser Short (under 1 minute) cut from it. Both are uploaded."}
              </p>
            </div>}
            <div className="grid grid-cols-2 gap-3">
              {postAs !== "short" && !isFilm && (
                <div>
                  <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Length</label>
                  <select className="modern-select" value={length} onChange={e => setLength(e.target.value)}>
                    {(opts?.lengths || [length]).filter(l => l !== SHORT_LENGTH && l !== opts?.movie_length).map(l => <option key={l} className="bg-black" value={l}>{l}</option>)}
                  </select>
                </div>
              )}
              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Language</label>
                <input className="modern-input" value={language} onChange={e => setLanguage(e.target.value)} />
              </div>
              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">{planOn ? "Share of the daily videos" : "Videos per day"}</label>
                <input className="modern-input" type="number" min="0.2" max="10" step="0.5" value={perDay} onChange={e => setPerDay(e.target.value)} />
              </div>
              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Upload as</label>
                <select className="modern-select" value={upload} onChange={e => setUpload(e.target.value)}>
                  <option className="bg-black" value="off">Don&apos;t upload (review first)</option>
                  <option className="bg-black" value="private">Private</option>
                  <option className="bg-black" value="unlisted">Unlisted</option>
                  <option className="bg-black" value="public">Public</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Voice</label>
                <select className="modern-select" value={voice} onChange={e => setVoice(e.target.value)}>
                  <option className="bg-black" value="">Best for this type</option>
                  {(opts?.voices || []).map(v => <option key={v} className="bg-black" value={v}>{v}</option>)}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Name (optional)</label>
                <input className="modern-input" value={name} onChange={e => setName(e.target.value)} placeholder="AI picks one" />
              </div>
            </div>
            <button type="submit" disabled={busy === "create"} className="w-full py-3 bg-white text-black font-bold rounded-xl hover:bg-zinc-200 transition-all flex items-center justify-center gap-2">
              {busy === "create" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Rocket className="h-4 w-4" />} Create channel and start
            </button>
            <p className="text-[11px] text-zinc-500">The strategist plans the channel first (about 1 minute). Then the first video starts.</p>
          </form>}

          {/* ---------- agent team */}
          <div className="glass-card p-6">
            <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 mb-4 flex items-center gap-2"><Users className="h-4 w-4 text-[#66fcf1]" /> The agent team</h2>
            <div className="space-y-3">
              {(opts?.agents || []).map(a => (
                <div key={a.key} className="flex gap-3">
                  <div className="text-xl leading-6">{a.emoji}</div>
                  <div><div className="text-sm font-bold text-white">{a.name}</div><div className="text-xs text-zinc-400">{a.skill}</div></div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* ---------- channels + episodes */}
        <div className="xl:col-span-8 space-y-6">
          <div className="glass-card p-6">
            <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 mb-4">Your channels ({channels.length})</h2>
            {!channels.length && <p className="text-zinc-500 text-sm py-10 text-center">No channels yet. Describe an idea on the left.</p>}
            <div className="space-y-4">
              {channels.map(c => (
                <div key={c.id} className="rounded-2xl border border-white/10 bg-black/30 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className={`h-2.5 w-2.5 rounded-full ${c.active ? "bg-emerald-400" : "bg-zinc-600"}`} />
                        <span className="font-bold text-white text-lg">{c.name || c.bible?.channel_name || "Planning…"}</span>
                        <span className="studio-badge text-[10px]">{c.format}</span>
                        <span className="studio-badge text-[10px]">{c.length}</span>
                        {c.also_short && c.length !== SHORT_LENGTH && <span className="studio-badge text-[10px]">+ Short</span>}
                        {c.bible?.made_for_kids && <span className="studio-badge text-[10px]">Made for kids</span>}
                      </div>
                      <p className="text-xs text-zinc-400 mt-1 line-clamp-2">{c.bible?.tagline || c.idea}</p>
                      <p className="text-xs text-zinc-500 mt-1">
                        {planOn
                          ? <>{c.videos_today} today{c.active && c.videos_per_day > 0 ? <> · {shareText(c)}</> : ""}</>
                          : <>{c.videos_today}/{Math.max(1, Math.round(c.videos_per_day))} today</>}
                        {" "}· {c.topics_done_count} made · upload: <b>{c.upload}</b>
                        {c.active && !planOn && <> · next: {c.next_run ? fmtTime(c.next_run) : "soon"}</>}
                      </p>
                      {c.plan_error && <p className="text-xs text-rose-300 mt-1">Planning failed: {c.plan_error}</p>}
                      {c.waiting_reason && <p className="text-xs text-amber-300 mt-1">{c.waiting_reason}</p>}
                      <p className="text-xs mt-1">
                        {c.youtube_connected
                          ? <span className="text-emerald-300">YouTube: {c.youtube?.title || "connected"}</span>
                          : c.youtube_uses_main_account
                            ? <span className="text-sky-300">YouTube: uses the main account{yt?.main_title ? ` (${yt.main_title})` : ""}</span>
                            : <span className="text-amber-300">YouTube not connected</span>}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button onClick={() => act("run" + c.id, () => post(`/api/autopilot/channels/${c.id}/run`))} className="px-3 py-1.5 rounded-lg bg-[#66fcf1]/15 border border-[#66fcf1]/40 text-[#66fcf1] text-xs font-bold flex items-center gap-1.5">
                        {busy === "run" + c.id ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Film className="h-3.5 w-3.5" />} Make a video now
                      </button>
                      <button onClick={() => act("act" + c.id, () => post(`/api/autopilot/channels/${c.id}`, { active: !c.active }, "PATCH"))} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
                        {c.active ? <><Pause className="h-3.5 w-3.5" /> Pause</> : <><Play className="h-3.5 w-3.5" /> Start daily</>}
                      </button>
                      <button onClick={() => connectYoutube(c.id)} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
                        <Tv className="h-3.5 w-3.5" /> {c.youtube_connected ? "Reconnect YouTube" : c.youtube_uses_main_account ? "Use another YouTube" : "Connect YouTube"}
                      </button>
                      <button onClick={() => setOpen(o => ({ ...o, [c.id]: !o[c.id] }))} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
                        {open[c.id] ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />} Plan &amp; settings
                      </button>
                    </div>
                  </div>

                  {open[c.id] && (
                    <div className="mt-4 grid grid-cols-1 lg:grid-cols-2 gap-4 text-sm">
                      <div className="space-y-2 text-zinc-300">
                        {c.bible ? <>
                          <p><b className="text-white">Audience:</b> {c.bible.audience}</p>
                          <p><b className="text-white">Tone:</b> {c.bible.tone}</p>
                          <p><b className="text-white">Art style:</b> {c.bible.visual_style}</p>
                          {c.bible.recurring_character && <p><b className="text-white">Mascot:</b> {c.bible.recurring_character}</p>}
                          <p><b className="text-white">Series:</b> {(c.bible.content_pillars || []).join(" · ")}</p>
                          <p><b className="text-white">Titles:</b> {c.bible.title_formula}</p>
                        </> : <p className="text-zinc-500">The strategist is still planning…</p>}
                        {c.recent_topics.length > 0 && <p><b className="text-white">Recent topics:</b> {c.recent_topics.join(" · ")}</p>}
                      </div>
                      <div className="space-y-3">
                        <div className="grid grid-cols-2 gap-3">
                          <label className="text-xs text-zinc-500">{planOn ? "Share of the daily videos" : "Videos per day"}
                            <input className="modern-input mt-1" type="number" min="0" max="10" step="0.5" defaultValue={c.videos_per_day}
                              onBlur={e => act("vpd", () => post(`/api/autopilot/channels/${c.id}`, { videos_per_day: parseFloat(e.target.value) || 0 }, "PATCH"))} />
                          </label>
                          <label className="text-xs text-zinc-500">Upload as
                            <select className="modern-select mt-1" value={c.upload} onChange={e => act("up", () => post(`/api/autopilot/channels/${c.id}`, { upload: e.target.value }, "PATCH"))}>
                              {["off", "private", "unlisted", "public"].map(u => <option key={u} className="bg-black" value={u}>{u}</option>)}
                            </select>
                          </label>
                          <label className="text-xs text-zinc-500">Length
                            <select className="modern-select mt-1" value={c.length} onChange={e => act("len", () => post(`/api/autopilot/channels/${c.id}`, { length: e.target.value }, "PATCH"))}>
                              {(opts?.lengths || [c.length]).filter(l => (c.format === opts?.movie_format) === (l === opts?.movie_length) || l === c.length).map(l => <option key={l} className="bg-black" value={l}>{l}</option>)}
                            </select>
                          </label>
                          <label className="text-xs text-zinc-500 col-span-2">YouTube Short teaser of every video
                            <select className="modern-select mt-1" disabled={c.length === SHORT_LENGTH} value={c.also_short && c.length !== SHORT_LENGTH ? "yes" : "no"} onChange={e => act("short", () => post(`/api/autopilot/channels/${c.id}`, { also_short: e.target.value === "yes" }, "PATCH"))}>
                              <option className="bg-black" value="no">{c.length === SHORT_LENGTH ? "Every video is already a Short" : "No"}</option>
                              <option className="bg-black" value="yes">Yes, also make and upload a Short</option>
                            </select>
                          </label>
                          <label className="text-xs text-zinc-500 col-span-2">Look
                            <select className="modern-select mt-1" value={c.visuals || ""} onChange={e => act("visuals", () => post(`/api/autopilot/channels/${c.id}`, { visuals: e.target.value }, "PATCH"))}>
                              {LOOKS.map(([value, text]) => <option key={value} className="bg-black" value={value}>{text}</option>)}
                            </select>
                          </label>
                          <label className="text-xs text-zinc-500">Voice
                            <select className="modern-select mt-1" value={c.voice} onChange={e => act("voice", () => post(`/api/autopilot/channels/${c.id}`, { voice: e.target.value }, "PATCH"))}>
                              {Array.from(new Set([c.voice, ...(opts?.voices || [])])).map(v => <option key={v} className="bg-black" value={v}>{v}</option>)}
                            </select>
                          </label>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          <button onClick={() => act("replan", () => post(`/api/autopilot/channels/${c.id}/replan`))} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
                            {busy === "replan" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <RefreshCw className="h-3.5 w-3.5" />} Re-plan channel
                          </button>
                          <button onClick={() => { if (confirm("Delete this channel? Videos already made stay in All Videos.")) void act("del", () => post(`/api/autopilot/channels/${c.id}`, undefined, "DELETE")); }} className="px-3 py-1.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs font-bold flex items-center gap-1.5">
                            <Trash2 className="h-3.5 w-3.5" /> Delete
                          </button>
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="glass-card p-6">
            <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 mb-4">Videos</h2>
            {!data?.episodes.length && <p className="text-zinc-500 text-sm py-6 text-center">No videos yet.</p>}
            <div className="space-y-3">
              {data?.episodes.map(e => (
                <div key={e.id} className="rounded-xl border border-white/10 bg-black/20 p-3 flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <StatusBadge status={e.status} />
                      <span className="text-white font-semibold">{e.title || e.topic || "Choosing a topic…"}</span>
                      {e.short_path && e.short_path === e.video_path && <span className="studio-badge text-[10px]">Short</span>}
                    </div>
                    <div className="text-xs text-zinc-500 mt-1">
                      {channelName(e.channel_id)} · {fmtTime(e.created_at)} · {e.status === "running" || e.status === "queued" ? e.stage : e.plan ? `${e.plan} plan` : ""}
                      {e.tokens_used ? ` · ${fmtNum(e.tokens_used)} tokens` : ""}
                    </div>
                    {e.quality && (
                      <div className={`text-xs mt-1 ${e.quality.ok ? "text-emerald-300" : "text-rose-300"}`}>
                        Quality {e.quality.score}/100{[...e.quality.critical, ...e.quality.warnings].length ? ` · ${[...e.quality.critical, ...e.quality.warnings].join(" · ")}` : " · all checks passed"}
                      </div>
                    )}
                    {(e.status === "running" || e.status === "failed") && <div className={`text-xs mt-1 ${e.status === "failed" ? "text-rose-300" : "text-zinc-400"}`}>{e.status === "failed" ? e.error : e.last_log}</div>}
                    {e.upload_state?.startsWith("working") && <div className="text-xs mt-1 text-sky-300 flex items-center gap-1.5"><LoaderCircle className="h-3 w-3 animate-spin" /> {e.upload_state.replace(/^working: /, "")} {e.last_log}</div>}
                    {e.upload_state?.startsWith("waiting") && !e.youtube_url && <div className="text-xs mt-1 text-amber-300">In the upload queue: {e.upload_state.replace(/^waiting: /, "")}</div>}
                    {e.upload_state?.startsWith("failed") && <div className="text-xs mt-1 text-rose-300">{e.upload_state.replace(/^failed: /, "")}</div>}
                  </div>
                  <div className="flex flex-wrap gap-2 justify-end">
                    {e.video_path && <a href={getMediaUrl(e.video_path)} target="_blank" rel="noreferrer" className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5"><Play className="h-3.5 w-3.5" /> Watch</a>}
                    {e.youtube_url && <a href={e.youtube_url} target="_blank" rel="noreferrer" className="px-3 py-1.5 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-200 text-xs font-bold flex items-center gap-1.5"><ExternalLink className="h-3.5 w-3.5" /> YouTube</a>}
                    {e.status === "done" && e.video_path && !e.youtube_url && !e.upload_state?.startsWith("working") && (
                      <button onClick={() => act("upl" + e.id, () => post(`/api/autopilot/episodes/${e.id}/upload`))} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
                        {busy === "upl" + e.id ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />} {e.short_path === e.video_path ? "Upload as Short" : "Upload now"}
                      </button>
                    )}
                    {e.short_path && e.short_path !== e.video_path && <a href={getMediaUrl(e.short_path)} target="_blank" rel="noreferrer" className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5"><Smartphone className="h-3.5 w-3.5" /> Watch Short</a>}
                    {e.short_youtube_url && e.short_youtube_url !== e.youtube_url && <a href={e.short_youtube_url} target="_blank" rel="noreferrer" className="px-3 py-1.5 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-200 text-xs font-bold flex items-center gap-1.5"><ExternalLink className="h-3.5 w-3.5" /> Short on YouTube</a>}
                    {e.status === "done" && e.video_path && !e.short_path && !e.upload_state?.startsWith("working") && (
                      <button onClick={() => act("mks" + e.id, () => post(`/api/autopilot/episodes/${e.id}/short`, { upload: false }))} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
                        {busy === "mks" + e.id ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Smartphone className="h-3.5 w-3.5" />} Make a Short
                      </button>
                    )}
                    {e.status === "done" && e.short_path && e.short_path !== e.video_path && !e.short_youtube_url && !e.upload_state?.startsWith("working") && (
                      <button onClick={() => act("ups" + e.id, () => post(`/api/autopilot/episodes/${e.id}/short`, { upload: true }))} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
                        {busy === "ups" + e.id ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />} Upload Short
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <PictureQuality status={data?.pictures} onChanged={() => void load()} />

          {/* ---------- free AI settings */}
          <div className="glass-card p-6 space-y-4">
            <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 flex items-center gap-2"><KeyRound className="h-4 w-4 text-[#66fcf1]" /> Free AI settings and keys</h2>
            <div className="flex flex-wrap items-end gap-3">
              <label className="text-xs text-zinc-500">Daily token budget
                <input className="modern-input mt-1 w-48" type="number" min="10000" step="100000" placeholder={String(data?.settings.daily_token_budget || "")} value={budgetInput} onChange={e => setBudgetInput(e.target.value)} />
              </label>
              <button onClick={() => act("budget", async () => { await post("/api/autopilot/settings", { daily_token_budget: parseInt(budgetInput, 10) }); setBudgetInput(""); })} disabled={!budgetInput} className="px-4 py-2 rounded-xl bg-white text-black text-sm font-bold disabled:opacity-40">Save budget</button>
              <button onClick={() => act("test", async () => { setTestResult("…"); const r = await post("/api/autopilot/test-ai"); setTestResult((await r.json()).answer); })} className="px-4 py-2 rounded-xl bg-white/5 border border-white/10 text-sm font-bold">Test free AI</button>
              {testResult && <span className="text-sm text-emerald-300">{testResult}</span>}
            </div>
            <p className="text-xs text-zinc-400">
              This number is the studio&apos;s own daily limit for the free AI. The agents stop making new videos when it is used up, and continue the next day.
              More free keys in FreeLLMAPI = more free tokens. For sharper pictures see the box “Picture quality” above.
            </p>
            <button onClick={() => { setShowKeys(s => !s); if (!keys) void loadKeys(); }} className="text-sm font-bold text-[#66fcf1] flex items-center gap-1.5">
              {showKeys ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />} FreeLLMAPI provider keys
            </button>
            {showKeys && (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-2">
                  {(keys || []).map(k => (
                    <span key={k.id} className={`px-2.5 py-1 rounded-lg border text-xs flex items-center gap-1.5 ${k.status === "healthy" ? "border-emerald-500/30 text-emerald-300" : k.status === "unknown" ? "border-white/10 text-zinc-300" : "border-rose-500/30 text-rose-300"}`}>
                      {k.platform}{k.keyless ? " (no key)" : ""} · {k.status}
                      {!k.keyless && <button title="Remove" onClick={() => { if (confirm(`Remove the ${k.platform} key?`)) void act("rmk", async () => { await post(`/api/autopilot/provider-keys/${k.id}`, undefined, "DELETE"); await loadKeys(); }); }}><Trash2 className="h-3 w-3" /></button>}
                    </span>
                  ))}
                </div>
                <div className="grid grid-cols-1 md:grid-cols-[1fr_1fr_auto] gap-3 items-end">
                  <label className="text-xs text-zinc-500">Provider
                    <select className="modern-select mt-1" value={newKeyPlatform} onChange={e => setNewKeyPlatform(e.target.value)}>
                      {PROVIDER_HELP.map(p => <option key={p.platform} className="bg-black" value={p.platform}>{p.label}</option>)}
                    </select>
                  </label>
                  <label className="text-xs text-zinc-500">Key
                    <input className="modern-input mt-1" type="password" value={newKey} onChange={e => setNewKey(e.target.value)} placeholder={PROVIDER_HELP.find(p => p.platform === newKeyPlatform)?.hint} />
                  </label>
                  <button disabled={!newKey} onClick={() => act("addkey", async () => { await post("/api/autopilot/provider-keys", { platform: newKeyPlatform, key: newKey }); setNewKey(""); await loadKeys(); })} className="px-4 py-2.5 rounded-xl bg-white text-black text-sm font-bold disabled:opacity-40">Add key</button>
                </div>
                <a href={PROVIDER_HELP.find(p => p.platform === newKeyPlatform)?.url} target="_blank" rel="noreferrer" className="text-xs text-sky-300 inline-flex items-center gap-1">
                  Get a free {newKeyPlatform} key <ExternalLink className="h-3 w-3" />
                </a>
                {newKeyPlatform === "cloudflare" && (
                  <p className="text-xs text-zinc-400">Cloudflare: copy your <b>Account ID</b> (dashboard, right side), create an API token with the <b>Workers AI</b> permission, then paste them as <code>account_id:api_token</code>.</p>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
