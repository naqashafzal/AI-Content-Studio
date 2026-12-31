"use client";

import { useState } from "react";
import { CalendarClock, Clapperboard, Film, LoaderCircle, Pause, Play, Tv, Upload } from "lucide-react";

export type DailyStatus = {
  plan: { videos: number; movies: number; use_all: boolean; max: number };
  active: boolean; videos_made: number; videos_done: number; movies_made: number; movies_done: number; extra: number;
  failed: number; left: number; uploaded_today: number; waiting_upload: number; regular_channels: number;
  movie_channels: number; note: string; manual?: number;
};
export type YoutubeStatus = {
  client_set: boolean; client_id_hint: string; redirect_uri: string; main_connected: boolean; main_title: string;
  needs_reconnect?: boolean; paused_until?: number; pause_reason?: string; uploads_today?: number; waiting?: number;
};

type Props = {
  daily?: DailyStatus;
  enabled: boolean;
  youtube?: YoutubeStatus;
  uploadModes: string[];            // the upload setting of every daily channel that is switched on
  tokens?: { used: number; budget: number };
  busy: string;
  save: (label: string, body: Record<string, unknown>) => void;
  addFilmChannel: () => void;
  reconnect: () => void;
};

const UPLOAD_TEXT: Record<string, string> = {
  off: "Do not upload (I check first)", private: "Private (only I can see them)",
  unlisted: "Unlisted (only people with the link)", public: "Public (everyone can see them)",
};

function Meter({ label, made, goal, icon: Icon }: { label: string; made: number; goal: number; icon: typeof Film }) {
  const pct = goal > 0 ? Math.min(100, Math.round((made / goal) * 100)) : 0;
  return (
    <div className="rounded-xl border border-white/10 bg-black/30 p-3">
      <div className="text-[11px] font-bold text-zinc-500 uppercase tracking-wider flex items-center gap-1.5"><Icon className="h-3.5 w-3.5 text-[#66fcf1]" /> {label}</div>
      <div className="text-xl font-black text-white mt-1">{made} <span className="text-sm text-zinc-500 font-bold">of {goal}</span></div>
      <div className="h-1.5 rounded-full bg-white/5 mt-2 overflow-hidden"><div className="h-full bg-gradient-to-r from-[#66fcf1] to-sky-400" style={{ width: `${pct}%` }} /></div>
    </div>
  );
}

export default function DailyPlan({ daily, enabled, youtube, uploadModes, tokens, busy, save, addFilmChannel, reconnect }: Props) {
  const [videos, setVideos] = useState("");
  const [movies, setMovies] = useState("");
  if (!daily) return null;
  const plan = daily.plan;
  const sameUpload = uploadModes.length > 0 && uploadModes.every(u => u === uploadModes[0]) ? uploadModes[0] : "";
  const uploading = uploadModes.some(u => u !== "off");
  const numberOr = (text: string, fallback: number) => (text.trim() === "" || Number.isNaN(parseInt(text, 10)) ? fallback : parseInt(text, 10));
  const pausedUntil = youtube?.paused_until ? new Date(youtube.paused_until * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";

  return (
    <div className="glass-card p-6 space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-sm font-bold text-white uppercase tracking-widest flex items-center gap-2"><CalendarClock className="h-4 w-4 text-[#66fcf1]" /> Daily plan</h2>
          <p className="text-sm text-zinc-400 mt-1 max-w-3xl">
            Every day the studio makes the videos and the short film below by itself, as real animation, and puts them in the
            upload queue. Channels that are switched on share the videos between them.
          </p>
        </div>
        <button onClick={() => save("toggle", { autopilot_enabled: !enabled })}
          className={`px-4 py-2 rounded-xl font-bold border flex items-center gap-2 ${enabled ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-300" : "bg-zinc-800 border-white/10 text-zinc-300"}`}>
          {busy === "toggle" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : enabled ? <Play className="h-4 w-4" /> : <Pause className="h-4 w-4" />}
          {enabled ? "Running every day" : "Paused: press to start"}
        </button>
      </div>

      {youtube?.needs_reconnect && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-100 space-y-2">
          <p><b>YouTube sign-in has expired.</b> Google ended it, so nothing can be uploaded right now. Finished videos wait in the queue and are uploaded by themselves after you sign in again.</p>
          <button onClick={reconnect} className="px-3 py-2 rounded-lg bg-white text-black text-xs font-bold flex items-center gap-1.5"><Tv className="h-3.5 w-3.5" /> Reconnect YouTube</button>
          <p className="text-xs text-rose-200/80">
            To stop this from happening every 7 days: open Google Cloud → Google Auth Platform → <b>Audience</b> and press <b>Publish app</b>
            {" "}(status &quot;In production&quot;). While the app is in &quot;Testing&quot;, Google ends every sign-in after 7 days.
          </p>
        </div>
      )}
      {!youtube?.needs_reconnect && uploading && youtube && !youtube.main_connected && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-100">
          YouTube is not connected yet, so videos are made but cannot be uploaded. Use the box &quot;YouTube upload&quot; below.
        </div>
      )}
      {pausedUntil && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-100">
          {youtube?.pause_reason} Next try at about {pausedUntil}.
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        <Meter label="Videos today" made={Math.min(daily.videos_made, plan.videos)} goal={plan.videos} icon={Film} />
        <Meter label="Short film today" made={daily.movies_made} goal={plan.movies} icon={Clapperboard} />
        <div className="rounded-xl border border-white/10 bg-black/30 p-3">
          <div className="text-[11px] font-bold text-zinc-500 uppercase tracking-wider">Extra videos</div>
          <div className="text-xl font-black text-white mt-1">{daily.extra}</div>
          <div className="text-[11px] text-zinc-500 mt-1">{plan.use_all ? `made with the tokens that are left (up to ${plan.max} a day in all)` : "switched off"}</div>
        </div>
        <div className="rounded-xl border border-white/10 bg-black/30 p-3">
          <div className="text-[11px] font-bold text-zinc-500 uppercase tracking-wider flex items-center gap-1.5"><Upload className="h-3.5 w-3.5 text-[#66fcf1]" /> On YouTube today</div>
          <div className="text-xl font-black text-white mt-1">{daily.uploaded_today}</div>
          <div className={`text-[11px] mt-1 ${daily.waiting_upload ? "text-amber-300" : "text-zinc-500"}`}>{daily.waiting_upload ? `${daily.waiting_upload} waiting in the upload queue` : "nothing is waiting"}</div>
        </div>
        <div className="rounded-xl border border-white/10 bg-black/30 p-3">
          <div className="text-[11px] font-bold text-zinc-500 uppercase tracking-wider">Free tokens today</div>
          <div className="text-xl font-black text-white mt-1">{tokens ? `${Math.round((tokens.used / Math.max(1, tokens.budget)) * 100)}%` : "…"}</div>
          <div className="text-[11px] text-zinc-500 mt-1">{tokens ? `${tokens.used.toLocaleString()} of ${tokens.budget.toLocaleString()} used` : ""}</div>
        </div>
      </div>

      {daily.note && <p className="text-sm text-sky-200">{enabled ? daily.note : "Paused. Press the button above to start the daily plan."}</p>}
      {(daily.manual || 0) > 0 && <p className="text-xs text-zinc-400">You also started {daily.manual} video(s) yourself today. They come on top of the plan.</p>}
      {daily.failed > 0 && <p className="text-xs text-amber-300">{daily.failed} video(s) did not work today. The daily plan makes a new one in place of each of its own.</p>}
      {plan.videos > 0 && daily.regular_channels === 0 && <p className="text-sm text-amber-300">No channel is switched on. Press &quot;Start daily&quot; on at least one channel below.</p>}
      {plan.movies > 0 && daily.movie_channels === 0 && (
        <div className="flex flex-wrap items-center gap-3 text-sm text-amber-300">
          There is no short film channel yet.
          <button onClick={addFilmChannel} className="px-3 py-1.5 rounded-lg bg-[#66fcf1]/15 border border-[#66fcf1]/40 text-[#66fcf1] text-xs font-bold flex items-center gap-1.5">
            {busy === "film" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Clapperboard className="h-3.5 w-3.5" />} Add the daily short film channel
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 border-t border-white/10 pt-4">
        <label className="text-xs text-zinc-500">Videos and Shorts every day
          <input className="modern-input mt-1" type="number" min="0" max="40" placeholder={String(plan.videos)} value={videos}
            onChange={e => setVideos(e.target.value)}
            onBlur={() => { if (videos.trim() !== "" && numberOr(videos, plan.videos) !== plan.videos) save("plan", { daily_videos: numberOr(videos, plan.videos) }); setVideos(""); }} />
        </label>
        <label className="text-xs text-zinc-500">Short films every day (about 5 minutes each)
          <input className="modern-input mt-1" type="number" min="0" max="3" placeholder={String(plan.movies)} value={movies}
            onChange={e => setMovies(e.target.value)}
            onBlur={() => { if (movies.trim() !== "" && numberOr(movies, plan.movies) !== plan.movies) save("plan", { daily_movies: numberOr(movies, plan.movies) }); setMovies(""); }} />
        </label>
        <label className="text-xs text-zinc-500">Upload every daily video as
          <select className="modern-select mt-1" value={sameUpload} onChange={e => { if (e.target.value) save("plan", { upload_all: e.target.value }); }}>
            {!sameUpload && <option className="bg-black" value="">Different per channel</option>}
            {["off", "private", "unlisted", "public"].map(u => <option key={u} className="bg-black" value={u}>{UPLOAD_TEXT[u]}</option>)}
          </select>
        </label>
        <label className="text-xs text-zinc-500">When today&apos;s plan is done
          <select className="modern-select mt-1" value={plan.use_all ? "yes" : "no"} onChange={e => save("plan", { use_all_tokens: e.target.value === "yes" })}>
            <option className="bg-black" value="yes">Make extra videos (use the free tokens)</option>
            <option className="bg-black" value="no">Stop until tomorrow</option>
          </select>
        </label>
      </div>
      <p className="text-[11px] text-zinc-500">
        YouTube itself limits how many videos a channel may upload in 24 hours (for a new channel this is often around 10 to 15).
        When YouTube says no, the video stays in the queue and is uploaded later, without you doing anything. Extra videos are only
        made while the queue is short.
      </p>
    </div>
  );
}
