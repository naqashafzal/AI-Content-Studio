"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  LibraryBig, Play, Download, Trash2, RefreshCw, Search, Loader2, Hourglass, TriangleAlert, CircleCheck,
  ExternalLink, Upload, Smartphone, RotateCcw, X, Hand, Ban, ArrowRight, Film, SquareCheck, Square, HardDrive,
} from "lucide-react";
import { apiFetch, API_BASE_URL, getMediaUrl, errorText } from "@/lib/api";

/* ------------------------------------------------------------------ what the server sends */
interface VideoFile {
  label: string; role: string; path: string; size: number; modified: number;
  duration: number; width: number; height: number; vertical: boolean; thumb: string;
}
type Status = "ready" | "working" | "waiting" | "needs_you" | "failed" | "cancelled";
interface Item {
  id: string; title: string; source: string; source_label: string; open_href: string; open_label: string;
  status: Status; status_label: string; step: string; progress: number; note: string; error: string;
  time: number; created: number; videos: VideoFile[]; folder_size: number; job_id: string; episode_id: string;
  channel: string; youtube: { label: string; url: string }[]; upload_state: string; upload_privacy: string;
  can_upload: boolean; can_short: boolean; can_upload_short: boolean; quality: number | null;
  can_retry: boolean; can_cancel: boolean; can_delete: boolean;
}
interface LibraryData {
  items: Item[];
  summary: { total: number; videos: number; bytes: number };
  sources: { key: string; label: string; count: number }[];
  youtube_connected: boolean;
}

type Tab = "all" | "ready" | "progress" | "needs_you" | "failed";
type Sort = "new" | "old" | "name" | "size";

const TABS: { key: Tab; label: string; match: (s: Status) => boolean }[] = [
  { key: "all", label: "All", match: () => true },
  { key: "ready", label: "Ready", match: s => s === "ready" },
  { key: "progress", label: "Being made", match: s => s === "working" || s === "waiting" },
  { key: "needs_you", label: "Waiting for you", match: s => s === "needs_you" },
  { key: "failed", label: "Failed", match: s => s === "failed" || s === "cancelled" },
];

/* ------------------------------------------------------------------ small helpers */
function fmtDuration(seconds: number): string {
  if (!seconds) return "";
  const total = Math.round(seconds);
  const h = Math.floor(total / 3600), m = Math.floor((total % 3600) / 60), s = total % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}

function fmtSize(bytes: number): string {
  if (!bytes) return "";
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(1)} GB`;
  if (bytes >= 1024 ** 2) return `${Math.round(bytes / 1024 ** 2)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function fmtDate(epoch: number): string {
  if (!epoch) return "";
  const d = new Date(epoch * 1000), now = new Date();
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((day(now) - day(d)) / 86400000);
  const time = d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  if (days === 0) return `Today, ${time}`;
  if (days === 1) return `Yesterday, ${time}`;
  return `${d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: d.getFullYear() === now.getFullYear() ? undefined : "numeric" })}, ${time}`;
}

function fileName(item: Item, video: VideoFile): string {
  const base = item.title.replace(/[\\/:*?"<>|]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 80) || "video";
  const extra = video.role === "main" ? "" : ` - ${video.label.replace(/[\\/:*?"<>|]+/g, " ").trim().slice(0, 40)}`;
  return `${base}${extra}.${video.path.split(".").pop() || "mp4"}`;
}

const STATUS_STYLE: Record<Status, string> = {
  ready: "bg-emerald-500/10 text-emerald-300 border-emerald-500/25",
  working: "bg-sky-500/10 text-sky-300 border-sky-500/25",
  waiting: "bg-zinc-500/10 text-zinc-300 border-zinc-500/25",
  needs_you: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  failed: "bg-rose-500/10 text-rose-300 border-rose-500/25",
  cancelled: "bg-zinc-500/10 text-zinc-400 border-zinc-500/25",
};

function StatusIcon({ status, className }: { status: Status; className?: string }) {
  if (status === "ready") return <CircleCheck className={className} />;
  if (status === "working") return <Loader2 className={`${className} animate-spin`} />;
  if (status === "waiting") return <Hourglass className={className} />;
  if (status === "needs_you") return <Hand className={className} />;
  if (status === "cancelled") return <Ban className={className} />;
  return <TriangleAlert className={className} />;
}

async function fetchLibrary(): Promise<LibraryData> {
  const res = await apiFetch(`${API_BASE_URL}/api/library`);
  return res.json();
}

const postJson = (url: string, body?: unknown) => apiFetch(`${API_BASE_URL}${url}`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body),
});

/* ------------------------------------------------------------------ the page */
export default function AllVideosPage() {
  const [data, setData] = useState<LibraryData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [tab, setTab] = useState<Tab>("all");
  const [tool, setTool] = useState("all");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>("new");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [player, setPlayer] = useState<{ item: Item; index: number } | null>(null);
  const [toDelete, setToDelete] = useState<Item[] | null>(null);
  const [toUpload, setToUpload] = useState<{ item: Item; short: boolean } | null>(null);
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const items = useMemo(() => data?.items ?? [], [data]);
  // While something is being made or uploaded the list keeps itself fresh.
  const live = items.some(i => i.status === "working" || i.status === "waiting" || i.upload_state.startsWith("working"));

  useEffect(() => {
    let active = true;
    const tick = () => fetchLibrary()
      .then(d => { if (active) { setData(d); setLoadError(""); setLoading(false); } })
      .catch(e => { if (active) { setLoadError(errorText(e)); setLoading(false); } });
    tick();
    const timer = window.setInterval(tick, live ? 5000 : 30000);
    window.addEventListener("focus", tick);
    return () => { active = false; window.clearInterval(timer); window.removeEventListener("focus", tick); };
  }, [live]);

  const reload = async () => {
    try { setData(await fetchLibrary()); setLoadError(""); }
    catch (e) { setLoadError(errorText(e)); }
  };
  const refresh = async () => { setLoading(true); await reload(); setLoading(false); };

  const counts = useMemo(() => Object.fromEntries(
    TABS.map(t => [t.key, items.filter(i => t.match(i.status)).length])) as Record<Tab, number>, [items]);

  const shown = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    const match = TABS.find(t => t.key === tab)!.match;
    const list = items.filter(i => match(i.status) && (tool === "all" || i.source === tool)
      && words.every(w => `${i.title} ${i.source_label} ${i.channel}`.toLowerCase().includes(w)));
    const by: Record<Sort, (a: Item, b: Item) => number> = {
      new: (a, b) => b.time - a.time,
      old: (a, b) => a.time - b.time,
      name: (a, b) => a.title.localeCompare(b.title),
      size: (a, b) => b.folder_size - a.folder_size,
    };
    return [...list].sort(by[sort]);
  }, [items, tab, tool, query, sort]);

  const needsYou = items.filter(i => i.status === "needs_you");
  const chosen = items.filter(i => selected.has(i.id));
  const allShownChosen = shown.length > 0 && shown.every(i => selected.has(i.id));
  const filtered = tab !== "all" || tool !== "all" || query.trim() !== "";

  const toggle = (id: string) => setSelected(prev => {
    const next = new Set(prev);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });
  const toggleAllShown = () => setSelected(prev => {
    const next = new Set(prev);
    shown.forEach(i => { if (allShownChosen) next.delete(i.id); else next.add(i.id); });
    return next;
  });

  const act = async (key: string, work: () => Promise<string>) => {
    setBusy(key);
    setNotice(null);
    try { setNotice({ ok: true, text: await work() }); }
    catch (e) { setNotice({ ok: false, text: errorText(e) }); }
    await reload();
    setBusy("");
  };

  const doDelete = (list: Item[]) => act("delete", async () => {
    try {
      const res = await postJson("/api/library/delete", { ids: list.map(i => i.id) });
      const out: { deleted: string[]; skipped: { title?: string; reason: string }[] } = await res.json();
      setSelected(prev => { const next = new Set(prev); out.deleted.forEach(id => next.delete(id)); return next; });
      if (out.skipped.length) {
        throw new Error(`${out.deleted.length} deleted. Not deleted: ` + out.skipped.map(s => `${s.title || "one item"} (${s.reason})`).join("; "));
      }
      return out.deleted.length === 1 ? "Deleted." : `${out.deleted.length} videos deleted.`;
    } finally {
      setToDelete(null);  // the result is shown on the page, not behind the dialog
    }
  });

  const doUpload = (item: Item, short: boolean) => act(`upload:${item.id}`, async () => {
    setToUpload(null);
    const res = await postJson(`/api/autopilot/episodes/${item.episode_id}/${short ? "short" : "upload"}`, short ? { upload: true } : undefined);
    return (await res.json()).message || "Upload started.";
  });

  const makeShort = (item: Item) => act(`short:${item.id}`, async () => {
    const res = await postJson(`/api/autopilot/episodes/${item.episode_id}/short`, { upload: false });
    return (await res.json()).message || "Making the Short.";
  });

  const retry = (item: Item) => act(`retry:${item.id}`, async () => {
    await postJson(`/api/jobs/${item.job_id}/retry`);
    return `"${item.title}" is in the queue again.`;
  });

  const cancel = (item: Item) => act(`cancel:${item.id}`, async () => {
    await postJson(`/api/cancel/${item.job_id}`);
    return `"${item.title}" was cancelled.`;
  });

  return (
    <div className="max-w-[1500px] mx-auto space-y-6 animate-in fade-in duration-500 pb-24">

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-white/5 pb-6">
        <div>
          <h1 className="text-3xl font-black text-white tracking-tight flex items-center gap-3">
            <LibraryBig className="h-8 w-8 text-[#66fcf1]" /> All Videos
          </h1>
          <p className="text-zinc-400 text-sm mt-1 max-w-2xl">
            Every video from every tool in one place: finished, still being made, waiting for you, or failed.
          </p>
        </div>
        <div className="flex items-center gap-3 self-start sm:self-auto">
          {data && (
            <span className="text-xs text-zinc-400 font-semibold flex items-center gap-1.5">
              <HardDrive className="h-3.5 w-3.5" /> {data.summary.videos} video {data.summary.videos === 1 ? "file" : "files"} · {fmtSize(data.summary.bytes) || "0 MB"}
            </span>
          )}
          <button onClick={refresh} disabled={loading} className="btn-secondary !py-2 !px-3.5 text-xs">
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin text-[#66fcf1]" : ""}`} /> Refresh
          </button>
        </div>
      </div>

      {loadError && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200 flex items-start gap-2">
          <TriangleAlert className="h-4 w-4 mt-0.5 shrink-0" /> The list could not be loaded: {loadError}
        </div>
      )}

      {/* Storyboards and other things that wait for an answer */}
      {needsYou.length > 0 && (
        <section className="rounded-2xl border border-amber-500/30 bg-amber-500/[0.06] p-5 space-y-3">
          <h2 className="text-sm font-extrabold text-amber-200 flex items-center gap-2">
            <Hand className="h-4 w-4" /> {needsYou.length === 1 ? "1 video is waiting for you" : `${needsYou.length} videos are waiting for you`}
          </h2>
          {needsYou.map(i => (
            <div key={i.id} className="flex flex-col md:flex-row md:items-center justify-between gap-3 bg-black/30 border border-white/5 rounded-xl px-4 py-3">
              <div className="min-w-0">
                <p className="text-sm font-bold text-white truncate">{i.title}</p>
                <p className="text-xs text-zinc-400 mt-0.5">{i.source_label} · {i.note}</p>
              </div>
              <Link href={i.open_href} className="shrink-0 px-4 py-2 bg-[#66fcf1] hover:bg-[#45f3e5] text-black font-bold rounded-xl text-xs flex items-center justify-center gap-2">
                {i.open_label} <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          ))}
        </section>
      )}

      {/* Filters */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          {TABS.map(t => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              aria-pressed={tab === t.key}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold border transition-all flex items-center gap-2 ${
                tab === t.key ? "bg-[#66fcf1] text-black border-[#66fcf1]" : "bg-white/[0.03] text-zinc-300 border-white/10 hover:border-white/25"
              }`}
            >
              {t.label}
              <span className={`px-1.5 rounded-md text-[10px] font-black ${tab === t.key ? "bg-black/15" : "bg-white/10 text-zinc-400"}`}>{counts[t.key] ?? 0}</span>
            </button>
          ))}
        </div>

        <div className="flex flex-col lg:flex-row gap-3">
          <label className="relative flex-1">
            <span className="sr-only">Search videos by title</span>
            <Search className="h-4 w-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder="Search by title..."
              className="modern-input !pl-10 !py-2.5"
            />
          </label>
          <label className="lg:w-64">
            <span className="sr-only">Made with</span>
            <select value={tool} onChange={e => setTool(e.target.value)} className="modern-input !py-2.5">
              <option value="all">Made with: any tool</option>
              {(data?.sources ?? []).map(s => <option key={s.key} value={s.key}>{s.label} ({s.count})</option>)}
            </select>
          </label>
          <label className="lg:w-52">
            <span className="sr-only">Sort</span>
            <select value={sort} onChange={e => setSort(e.target.value as Sort)} className="modern-input !py-2.5">
              <option value="new">Newest first</option>
              <option value="old">Oldest first</option>
              <option value="name">Title A–Z</option>
              <option value="size">Largest first</option>
            </select>
          </label>
        </div>

        {shown.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
            <button onClick={toggleAllShown} className="flex items-center gap-2 text-zinc-300 hover:text-white font-semibold">
              {allShownChosen ? <SquareCheck className="h-4 w-4 text-[#66fcf1]" /> : <Square className="h-4 w-4" />}
              {allShownChosen ? "Unselect all" : `Select all ${shown.length} shown`}
            </button>
            {chosen.length > 0 && (
              <div className="flex items-center gap-2">
                <span className="text-zinc-300 font-semibold">{chosen.length} selected · {fmtSize(chosen.reduce((n, i) => n + i.folder_size, 0)) || "0 MB"}</span>
                <button onClick={() => setSelected(new Set())} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-zinc-300 hover:text-white font-bold">Clear</button>
                <button onClick={() => setToDelete(chosen)} className="px-3 py-1.5 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-200 hover:bg-rose-500/25 font-bold flex items-center gap-1.5">
                  <Trash2 className="h-3.5 w-3.5" /> Delete selected
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {notice && (
        <div role="status" className={`rounded-xl border px-4 py-3 text-sm flex items-start justify-between gap-3 ${
          notice.ok ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-100" : "border-rose-500/30 bg-rose-500/10 text-rose-100"}`}>
          <span>{notice.text}</span>
          <button onClick={() => setNotice(null)} aria-label="Close message" className="text-current opacity-70 hover:opacity-100"><X className="h-4 w-4" /></button>
        </div>
      )}

      {/* The videos */}
      {loading && !data ? (
        <div className="glass-card p-24 flex flex-col items-center justify-center gap-4 text-zinc-400">
          <Loader2 className="h-10 w-10 animate-spin text-[#66fcf1]" />
          <p className="text-sm font-medium">Collecting your videos...</p>
        </div>
      ) : items.length === 0 && !loadError ? (
        <div className="glass-card p-16 text-center space-y-4">
          <Film className="h-12 w-12 text-zinc-600 mx-auto" />
          <h3 className="text-lg font-bold text-white">No videos yet</h3>
          <p className="text-zinc-400 text-sm max-w-md mx-auto">Whatever you make with any tool will show up here by itself.</p>
          <div className="flex flex-wrap justify-center gap-2 pt-2">
            <Link href="/studio" className="px-4 py-2 rounded-xl bg-[#66fcf1] text-black text-xs font-bold">Quick Creator</Link>
            <Link href="/director" className="px-4 py-2 rounded-xl bg-white/5 border border-white/10 text-xs font-bold text-white">Director Mode</Link>
            <Link href="/autopilot" className="px-4 py-2 rounded-xl bg-white/5 border border-white/10 text-xs font-bold text-white">YouTube Autopilot</Link>
          </div>
        </div>
      ) : shown.length === 0 ? (
        <div className="glass-card p-14 text-center space-y-3">
          <Search className="h-10 w-10 text-zinc-600 mx-auto" />
          <h3 className="text-base font-bold text-white">Nothing matches</h3>
          {filtered && (
            <button onClick={() => { setTab("all"); setTool("all"); setQuery(""); }} className="text-xs font-bold text-[#66fcf1] hover:underline">Show all videos</button>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4 gap-5">
          {shown.map(item => (
            <VideoCard
              key={item.id}
              item={item}
              chosen={selected.has(item.id)}
              busy={busy}
              youtubeConnected={!!data?.youtube_connected}
              onToggle={() => toggle(item.id)}
              onPlay={index => setPlayer({ item, index })}
              onDelete={() => setToDelete([item])}
              onUpload={short => setToUpload({ item, short })}
              onShort={() => makeShort(item)}
              onRetry={() => retry(item)}
              onCancel={() => cancel(item)}
            />
          ))}
        </div>
      )}

      {/* Player */}
      {player && (
        <Modal onClose={() => setPlayer(null)} wide>
          <div className="flex items-start justify-between gap-4 mb-3">
            <div className="min-w-0">
              <p className="text-sm font-bold text-white truncate">{player.item.title}</p>
              <p className="text-[11px] text-zinc-400">{player.item.source_label} · {fmtDuration(player.item.videos[player.index].duration)} · {fmtSize(player.item.videos[player.index].size)}</p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <a href={getMediaUrl(player.item.videos[player.index].path)} download={fileName(player.item, player.item.videos[player.index])}
                className="px-3 py-1.5 rounded-lg bg-[#66fcf1] text-black text-xs font-bold flex items-center gap-1.5">
                <Download className="h-3.5 w-3.5" /> Download
              </a>
              <button onClick={() => setPlayer(null)} className="px-3 py-1.5 rounded-lg bg-white/5 text-xs text-zinc-300 hover:text-white">Close ✕</button>
            </div>
          </div>
          {player.item.videos.length > 1 && (
            <div className="flex flex-wrap gap-2 mb-3">
              {player.item.videos.map((v, idx) => (
                <button key={v.path} onClick={() => setPlayer({ item: player.item, index: idx })}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold border ${idx === player.index ? "bg-[#66fcf1]/15 text-[#66fcf1] border-[#66fcf1]/40" : "bg-white/5 text-zinc-300 border-white/10"}`}>
                  {v.label}{v.duration ? ` · ${fmtDuration(v.duration)}` : ""}
                </button>
              ))}
            </div>
          )}
          <video key={player.item.videos[player.index].path} src={getMediaUrl(player.item.videos[player.index].path)} controls autoPlay
            className="w-full max-h-[72vh] rounded-xl bg-black" />
        </Modal>
      )}

      {/* Delete: say exactly what is removed */}
      {toDelete && (
        <Modal onClose={() => busy !== "delete" && setToDelete(null)}>
          <h3 className="text-lg font-black text-white">
            {toDelete.length === 1 ? "Delete this video?" : `Delete ${toDelete.length} videos?`}
          </h3>
          <ul className="mt-3 max-h-40 overflow-y-auto space-y-1 text-sm text-zinc-300">
            {toDelete.slice(0, 8).map(i => <li key={i.id} className="truncate">• {i.title}</li>)}
            {toDelete.length > 8 && <li className="text-zinc-500">…and {toDelete.length - 8} more</li>}
          </ul>
          <p className="text-sm text-zinc-400 mt-4">
            The files are removed from the studio for good
            {toDelete.some(i => i.folder_size) ? ` (frees about ${fmtSize(toDelete.reduce((n, i) => n + i.folder_size, 0))})` : ""}. This cannot be undone.
          </p>
          {toDelete.some(i => i.youtube.length > 0) && (
            <p className="text-sm text-zinc-400 mt-2">Copies that are already on YouTube stay on YouTube.</p>
          )}
          <div className="flex justify-end gap-2 mt-6">
            <button onClick={() => setToDelete(null)} disabled={busy === "delete"} className="px-4 py-2 rounded-xl bg-white/5 border border-white/10 text-sm font-bold text-zinc-200">Keep</button>
            <button onClick={() => doDelete(toDelete)} disabled={busy === "delete"} className="px-4 py-2 rounded-xl bg-rose-500 hover:bg-rose-400 text-white text-sm font-bold flex items-center gap-2 disabled:opacity-60">
              {busy === "delete" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Trash2 className="h-4 w-4" />} Delete
            </button>
          </div>
        </Modal>
      )}

      {/* Upload: say where it goes and who can see it */}
      {toUpload && (
        <Modal onClose={() => setToUpload(null)}>
          <h3 className="text-lg font-black text-white">{toUpload.short ? "Upload the Short to YouTube?" : "Upload to YouTube?"}</h3>
          <p className="text-sm text-zinc-300 mt-3 truncate">{toUpload.item.title}</p>
          {data?.youtube_connected ? (
            <p className="text-sm text-zinc-400 mt-3">
              It goes to your connected YouTube channel as <b className="text-white">{toUpload.item.upload_privacy}</b>
              {toUpload.item.upload_privacy === "private" ? " (only you can see it until you change that on YouTube)." : "."}
            </p>
          ) : (
            <p className="text-sm text-amber-200 mt-3">
              YouTube is not connected yet. Connect it once on the <Link href="/autopilot" className="underline font-bold">YouTube Autopilot</Link> page, then come back.
            </p>
          )}
          <div className="flex justify-end gap-2 mt-6">
            <button onClick={() => setToUpload(null)} className="px-4 py-2 rounded-xl bg-white/5 border border-white/10 text-sm font-bold text-zinc-200">Not now</button>
            {data?.youtube_connected && (
              <button onClick={() => doUpload(toUpload.item, toUpload.short)} className="px-4 py-2 rounded-xl bg-[#66fcf1] hover:bg-[#45f3e5] text-black text-sm font-bold flex items-center gap-2">
                <Upload className="h-4 w-4" /> Upload
              </button>
            )}
          </div>
        </Modal>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ one video */
function VideoCard({ item, chosen, busy, youtubeConnected, onToggle, onPlay, onDelete, onUpload, onShort, onRetry, onCancel }: {
  item: Item; chosen: boolean; busy: string; youtubeConnected: boolean;
  onToggle: () => void; onPlay: (index: number) => void; onDelete: () => void;
  onUpload: (short: boolean) => void; onShort: () => void; onRetry: () => void; onCancel: () => void;
}) {
  const main = item.videos[0];
  const uploading = item.upload_state.startsWith("working");
  const uploadFailed = item.upload_state.startsWith("failed");
  const uploadWaiting = item.upload_state.startsWith("waiting") && item.youtube.length === 0;
  const small = "px-2.5 py-1.5 rounded-lg text-[11px] font-bold border flex items-center gap-1.5 transition-colors disabled:opacity-50";
  const quiet = `${small} bg-white/5 border-white/10 text-zinc-200 hover:bg-white/10 hover:text-white`;

  return (
    <article className={`glass-card flex flex-col ${chosen ? "!border-[#66fcf1]/60 shadow-[0_0_0_1px_rgba(102,252,241,0.35)]" : ""}`}>
      {/* Picture */}
      <div className="relative aspect-video bg-black/60 overflow-hidden group">
        {main ? (
          <button onClick={() => onPlay(0)} className="absolute inset-0 w-full h-full" aria-label={`Play ${item.title}`}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`${API_BASE_URL}${main.thumb}`} alt="" loading="lazy"
              className={`w-full h-full ${main.vertical ? "object-contain" : "object-cover"}`} />
            <span className="absolute inset-0 flex items-center justify-center bg-black/0 group-hover:bg-black/35 transition-colors">
              <span className="h-12 w-12 rounded-full bg-black/60 border border-white/20 flex items-center justify-center opacity-80 group-hover:opacity-100 group-hover:scale-110 transition-all">
                <Play className="h-5 w-5 text-white fill-white ml-0.5" />
              </span>
            </span>
          </button>
        ) : (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 px-6 text-center">
            <StatusIcon status={item.status} className={`h-8 w-8 ${item.status === "failed" ? "text-rose-400" : item.status === "needs_you" ? "text-amber-300" : item.status === "working" ? "text-sky-300" : "text-zinc-500"}`} />
            <p className="text-xs font-bold text-zinc-300">
              {item.status === "working" ? (item.step || "Being made...") : item.status === "waiting" ? "Waiting in line" : item.status === "needs_you" ? "Storyboard ready" : item.status_label}
            </p>
            {(item.status === "working" || item.status === "waiting") && (
              <div className="w-3/4 h-1.5 bg-white/10 rounded-full overflow-hidden" role="progressbar" aria-valuenow={item.progress} aria-valuemin={0} aria-valuemax={100}>
                <div className="h-full bg-[#66fcf1] transition-all duration-500" style={{ width: `${Math.max(3, item.progress)}%` }} />
              </div>
            )}
          </div>
        )}
        <button onClick={onToggle} aria-pressed={chosen} aria-label={chosen ? `Unselect ${item.title}` : `Select ${item.title}`}
          className={`absolute top-2 left-2 h-7 w-7 rounded-lg flex items-center justify-center border transition-opacity ${
            chosen ? "bg-[#66fcf1] border-[#66fcf1] text-black opacity-100" : "bg-black/60 border-white/20 text-white opacity-60 group-hover:opacity-100 focus:opacity-100"}`}>
          {chosen ? <SquareCheck className="h-4 w-4" /> : <Square className="h-4 w-4" />}
        </button>
        {main && (
          <div className="absolute bottom-2 right-2 flex items-center gap-1.5 pointer-events-none">
            {main.vertical && <span className="px-1.5 py-0.5 rounded bg-black/75 text-[10px] font-black text-white flex items-center gap-1"><Smartphone className="h-3 w-3" /> Short</span>}
            {main.duration > 0 && <span className="px-1.5 py-0.5 rounded bg-black/75 text-[10px] font-black text-white tabular-nums">{fmtDuration(main.duration)}</span>}
          </div>
        )}
      </div>

      {/* Words */}
      <div className="p-4 flex flex-col gap-3 flex-1">
        <div className="flex items-center justify-between gap-2">
          <span className="px-2 py-0.5 rounded-md bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/20 text-[10px] font-black uppercase tracking-wider truncate">{item.source_label}</span>
          <span className={`px-2 py-0.5 rounded-md border text-[10px] font-black uppercase tracking-wider flex items-center gap-1 shrink-0 ${STATUS_STYLE[item.status]}`}>
            <StatusIcon status={item.status} className="h-3 w-3" /> {item.status_label}
          </span>
        </div>

        <div>
          <h3 className="text-sm font-bold text-white leading-snug line-clamp-2" title={item.title}>{item.title}</h3>
          <p className="text-[11px] text-zinc-400 mt-1">
            {fmtDate(item.time)}{item.folder_size ? ` · ${fmtSize(item.folder_size)}` : ""}{item.channel ? ` · ${item.channel}` : ""}
          </p>
        </div>

        {item.error && <p className="text-xs text-rose-200 bg-rose-500/10 border border-rose-500/20 rounded-lg px-2.5 py-2">{item.error}</p>}
        {item.note && item.status === "ready" && <p className="text-xs text-amber-200 bg-amber-500/10 border border-amber-500/20 rounded-lg px-2.5 py-2">{item.note}</p>}
        {item.note && item.status !== "needs_you" && item.status !== "ready" && <p className="text-xs text-zinc-400">{item.note}</p>}
        {item.status === "needs_you" && <p className="text-xs text-amber-200/90">{item.note}</p>}
        {uploading && <p className="text-xs text-sky-200 flex items-center gap-1.5"><Loader2 className="h-3.5 w-3.5 animate-spin" /> {item.upload_state.replace(/^working:\s*/, "")}</p>}
        {uploadWaiting && <p className="text-xs text-amber-200">In the upload queue: {item.upload_state.replace(/^waiting:\s*/, "")}</p>}
        {uploadFailed && <p className="text-xs text-rose-200">Last upload did not work: {item.upload_state.replace(/^failed:\s*/, "")}</p>}

        {/* Extra files of the same project: the Short, or the clips */}
        {item.videos.length > 1 && (
          <div className="space-y-1.5">
            {item.videos.slice(1).map((v, idx) => (
              <div key={v.path} className="flex items-center justify-between gap-2 bg-black/30 border border-white/5 rounded-lg pl-2.5 pr-1.5 py-1.5">
                <span className="text-xs text-zinc-300 truncate flex items-center gap-1.5">
                  {v.vertical && <Smartphone className="h-3 w-3 shrink-0" />} {v.label}{v.duration ? ` · ${fmtDuration(v.duration)}` : ""}
                </span>
                <span className="flex items-center gap-1 shrink-0">
                  <button onClick={() => onPlay(idx + 1)} aria-label={`Play ${v.label}`} className="p-1.5 rounded-md bg-white/5 hover:bg-[#66fcf1]/20 hover:text-[#66fcf1] text-zinc-300"><Play className="h-3.5 w-3.5 fill-current" /></button>
                  <a href={getMediaUrl(v.path)} download={fileName(item, v)} aria-label={`Download ${v.label}`} className="p-1.5 rounded-md bg-white/5 hover:bg-white/10 text-zinc-300 hover:text-white"><Download className="h-3.5 w-3.5" /></a>
                </span>
              </div>
            ))}
          </div>
        )}

        {item.youtube.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {item.youtube.map(y => (
              <a key={y.url} href={y.url} target="_blank" rel="noreferrer" className="px-2 py-1 rounded-md bg-red-500/10 border border-red-500/25 text-[11px] font-bold text-red-200 hover:bg-red-500/20 flex items-center gap-1">
                {y.label} <ExternalLink className="h-3 w-3" />
              </a>
            ))}
          </div>
        )}

        {/* Buttons */}
        <div className="mt-auto pt-3 border-t border-white/5 flex flex-wrap items-center gap-1.5">
          {main && (
            <>
              <button onClick={() => onPlay(0)} className={`${small} bg-[#66fcf1] border-[#66fcf1] text-black hover:bg-[#45f3e5]`}><Play className="h-3.5 w-3.5 fill-current" /> Play</button>
              <a href={getMediaUrl(main.path)} download={fileName(item, main)} className={quiet}><Download className="h-3.5 w-3.5" /> Download</a>
            </>
          )}
          {item.status === "needs_you" && (
            <Link href={item.open_href} className={`${small} bg-[#66fcf1] border-[#66fcf1] text-black hover:bg-[#45f3e5]`}>{item.open_label} <ArrowRight className="h-3.5 w-3.5" /></Link>
          )}
          {item.can_upload && (
            <button onClick={() => onUpload(false)} disabled={busy === `upload:${item.id}`} className={quiet}><Upload className="h-3.5 w-3.5" /> {main?.label === "Short" ? "Upload as Short" : "Upload to YouTube"}</button>
          )}
          {item.can_short && (
            <button onClick={onShort} disabled={busy === `short:${item.id}`} className={quiet}>
              {busy === `short:${item.id}` ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Smartphone className="h-3.5 w-3.5" />} Make a Short
            </button>
          )}
          {item.can_upload_short && (
            <button onClick={() => onUpload(true)} disabled={busy === `upload:${item.id}`} className={quiet}><Upload className="h-3.5 w-3.5" /> Upload Short</button>
          )}
          {item.can_retry && (
            <button onClick={onRetry} disabled={busy === `retry:${item.id}`} className={`${small} bg-amber-500/15 border-amber-500/30 text-amber-200 hover:bg-amber-500/25`}>
              {busy === `retry:${item.id}` ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <RotateCcw className="h-3.5 w-3.5" />} Try again
            </button>
          )}
          {item.can_cancel && (
            <button onClick={onCancel} disabled={busy === `cancel:${item.id}`} className={quiet}><Ban className="h-3.5 w-3.5" /> Cancel</button>
          )}
          {item.status !== "needs_you" && item.status !== "ready" && (
            <Link href={item.open_href} className={quiet}>{item.open_label}</Link>
          )}
          {item.status === "ready" && item.source === "director" && item.job_id && (
            <Link href={item.open_href} className={quiet}>{item.open_label}</Link>
          )}
          {item.can_delete && (
            <button onClick={onDelete} aria-label={`Delete ${item.title}`} title="Delete" className={`${small} ml-auto bg-transparent border-transparent text-zinc-400 hover:text-rose-300 hover:bg-rose-500/10`}>
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
        {!youtubeConnected && item.can_upload && (
          <p className="text-[11px] text-zinc-500">YouTube is not connected yet, so uploading will ask you to connect first.</p>
        )}
      </div>
    </article>
  );
}

/* ------------------------------------------------------------------ dialog */
function Modal({ children, onClose, wide }: { children: React.ReactNode; onClose: () => void; wide?: boolean }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 backdrop-blur-md p-4 animate-in fade-in" onClick={onClose}>
      <div role="dialog" aria-modal="true" onClick={e => e.stopPropagation()}
        className={`w-full ${wide ? "max-w-4xl p-4" : "max-w-md p-6"} bg-[#0c1017] border border-white/15 rounded-2xl shadow-2xl`}>
        {children}
      </div>
    </div>
  );
}
