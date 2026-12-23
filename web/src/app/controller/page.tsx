"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { MessageSquare, Send, LoaderCircle, Trash2, Play, ExternalLink, Bot } from "lucide-react";
import { apiFetch, API_BASE_URL, getMediaUrl } from "@/lib/api";

type Action = { tool: string; args: Record<string, unknown>; ok: boolean; summary: string };
type Msg = { id: string; role: "user" | "assistant"; content: string; t: number; actions?: Action[] };
type Episode = { id: string; status: string; stage: string; title: string; topic: string; video_path: string; youtube_url: string; last_log: string; error: string };

const SUGGESTIONS = [
  "How many free tokens are left today?",
  "Make a 1 minute kids learning video about the colours of the rainbow",
  "Create a daily infographic channel about space and science, upload as private",
  "Show my last videos and their status",
  "Make a Short from my last finished video",
  "Pause all my channels",
];

export default function ControllerPage() {
  const [messages, setMessages] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const bottom = useRef<HTMLDivElement>(null);

  const loadEpisodes = useCallback(async () => {
    try {
      const r = await apiFetch(`${API_BASE_URL}/api/autopilot/overview`);
      setEpisodes(((await r.json()).episodes || []).slice(0, 6));
    } catch { /* the page still works without the side list */ }
  }, []);

  useEffect(() => {
    let alive = true;
    apiFetch(`${API_BASE_URL}/api/autopilot/chat`).then(r => r.json()).then(d => { if (alive) setMessages(d.messages || []); }).catch(() => {});
    const tick = () => { if (alive) void loadEpisodes(); };
    tick();
    const t = setInterval(tick, 10000);
    return () => { alive = false; clearInterval(t); };
  }, [loadEpisodes]);

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [messages, sending]);

  const send = async (message: string) => {
    const m = message.trim();
    if (!m || sending) return;
    setText("");
    setSending(true);
    const shown = m.length > 700 ? m.slice(0, 600).trimEnd() + "\n…" : m;
    setMessages(prev => [...prev, { id: "pending", role: "user", content: shown, t: Date.now() / 1000 }]);
    try {
      const r = await apiFetch(`${API_BASE_URL}/api/autopilot/chat`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message: m }),
      });
      const d = await r.json();
      setMessages(prev => [...prev.filter(x => x.id !== "pending"), ...(d.messages || [])]);
      void loadEpisodes();
    } catch (e) {
      setMessages(prev => [...prev.filter(x => x.id !== "pending"),
        { id: "u" + Date.now(), role: "user", content: shown, t: Date.now() / 1000 },
        { id: "e" + Date.now(), role: "assistant", content: `Sorry, something went wrong: ${e instanceof Error ? e.message : e}`, t: Date.now() / 1000 }]);
    } finally {
      setSending(false);
    }
  };

  const clear = async () => {
    if (!confirm("Clear the whole conversation?")) return;
    await apiFetch(`${API_BASE_URL}/api/autopilot/chat`, { method: "DELETE" });
    setMessages([]);
  };

  return (
    <div className="max-w-[1400px] mx-auto animate-in fade-in duration-500">
      <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="text-3xl font-bold text-white tracking-tight flex items-center gap-3">
            <MessageSquare className="h-8 w-8 text-[#66fcf1]" /> AI Controller
          </h1>
          <p className="text-zinc-400 mt-1">Tell the studio what you want in normal words. The AI creates channels, makes videos, checks progress and changes settings for you.</p>
          <p className="text-zinc-500 text-sm mt-1">You can also paste a full script (only the spoken lines are read aloud) or the link of a blog post.</p>
        </div>
        <button onClick={clear} className="px-3 py-2 rounded-xl bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5"><Trash2 className="h-3.5 w-3.5" /> Clear chat</button>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
        <div className="xl:col-span-8 glass-card p-0 flex flex-col h-[72vh]">
          <div className="flex-1 overflow-y-auto p-6 space-y-4">
            {!messages.length && (
              <div className="text-center text-zinc-500 py-10">
                <Bot className="h-10 w-10 mx-auto mb-3 opacity-60" />
                <p>Ask anything, for example:</p>
              </div>
            )}
            {messages.map(m => (
              <div key={m.id + m.t} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                <div className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap ${m.role === "user" ? "bg-[#66fcf1]/15 border border-[#66fcf1]/30 text-white" : "bg-white/5 border border-white/10 text-zinc-200"}`}>
                  {m.content}
                  {!!m.actions?.length && (
                    <div className="mt-2 space-y-1">
                      {m.actions.map((a, i) => (
                        <div key={i} className={`text-xs rounded-lg px-2 py-1 ${a.ok ? "bg-emerald-500/10 text-emerald-300" : "bg-rose-500/10 text-rose-300"}`}>{a.summary}</div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {sending && (
              <div className="flex justify-start"><div className="rounded-2xl px-4 py-3 bg-white/5 border border-white/10 text-zinc-400 text-sm flex items-center gap-2"><LoaderCircle className="h-4 w-4 animate-spin" /> Thinking and working… (free AI can take up to a minute)</div></div>
            )}
            <div ref={bottom} />
          </div>
          <div className="border-t border-white/10 p-4 space-y-3">
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.map(s => (
                <button key={s} disabled={sending} onClick={() => send(s)} className="px-3 py-1.5 rounded-full bg-white/5 border border-white/10 text-xs text-zinc-300 hover:bg-white/10">{s}</button>
              ))}
            </div>
            <form onSubmit={e => { e.preventDefault(); void send(text); }} className="flex gap-3">
              <textarea className="modern-input flex-1 resize-none" rows={Math.min(8, Math.max(1, text.split("\n").length))} value={text}
                onChange={e => setText(e.target.value)}
                onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); void send(text); } }}
                placeholder="Type a message, paste a script, or paste a blog link… (Enter sends, Shift+Enter makes a new line)" disabled={sending} />
              <button type="submit" disabled={sending || !text.trim()} className="px-5 self-end min-h-[46px] rounded-xl bg-white text-black font-bold flex items-center gap-2 disabled:opacity-40">
                {sending ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />} Send
              </button>
            </form>
          </div>
        </div>

        <div className="xl:col-span-4 glass-card p-6">
          <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 mb-4">Latest videos</h2>
          {!episodes.length && <p className="text-sm text-zinc-500">No videos yet.</p>}
          <div className="space-y-3">
            {episodes.map(e => (
              <div key={e.id} className="rounded-xl border border-white/10 bg-black/20 p-3">
                <div className="text-sm text-white font-semibold">{e.title || e.topic || "Choosing a topic…"}</div>
                <div className={`text-xs mt-1 ${e.status === "failed" ? "text-rose-300" : e.status === "done" ? "text-emerald-300" : "text-sky-300"}`}>
                  {e.status === "failed" ? `Failed: ${e.error}` : e.status === "done" ? "Finished" : e.stage}
                </div>
                {e.status === "running" && e.last_log && <div className="text-[11px] text-zinc-500 mt-1">{e.last_log}</div>}
                <div className="flex gap-2 mt-2">
                  {e.video_path && <a href={getMediaUrl(e.video_path)} target="_blank" rel="noreferrer" className="px-2.5 py-1 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1"><Play className="h-3 w-3" /> Watch</a>}
                  {e.youtube_url && <a href={e.youtube_url} target="_blank" rel="noreferrer" className="px-2.5 py-1 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-200 text-xs font-bold flex items-center gap-1"><ExternalLink className="h-3 w-3" /> YouTube</a>}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
