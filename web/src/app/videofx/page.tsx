"use client";

import { apiFetch, API_BASE_URL, WS_BASE_URL, getMediaUrl } from "@/lib/api";
import { useState, useEffect, useRef, useCallback } from "react";
import {
  Play,
  Loader2,
  StopCircle,
  LogIn,
  Maximize,
  AlertCircle,
  SlidersHorizontal,
  Download,
  Sparkles,
  Terminal,
  Film,
  Cpu,
  Clock,
} from "lucide-react";
import Image from "next/image";

interface VideoFXClip {
  id: string;
  video_path: string;
  prompt: string;
  style: string;
  aspect_ratio: string;
  engine: string;
  camera_motion?: string;
  duration?: number;
  created_at: number;
}

const ENGINE_OPTIONS = [
  { id: "local_gpu", label: "Local GPU Cinema ($0)" },
  { id: "google_videofx", label: "Google VideoFX (Browser)" },
  { id: "wavespeed", label: "WaveSpeed AI (Cloud)" },
];

const CAMERA_MOTIONS = [
  { id: "push_in", label: "Slow Push-In" },
  { id: "pull_out", label: "Dramatic Pull-Out" },
  { id: "pan_left", label: "Cinematic Pan Left" },
  { id: "pan_right", label: "Cinematic Pan Right" },
];

export default function VideoFXPage() {
  const [prompt, setPrompt] = useState("");
  const [status, setStatus] = useState("idle"); // idle, running, completed, error
  const [jobId, setJobId] = useState<string | null>(null);
  const [logs, setLogs] = useState<string[]>([]);
  const [browserFrame, setBrowserFrame] = useState<string | null>(null);
  const [videoResult, setVideoResult] = useState<string | null>(null);
  const [style, setStyle] = useState("Cinematic");
  const [aspectRatio, setAspectRatio] = useState("16:9");
  const [engine, setEngine] = useState("local_gpu");
  const [cameraMotion, setCameraMotion] = useState("push_in");
  const [duration, setDuration] = useState(5);
  const [recentClips, setRecentClips] = useState<VideoFXClip[]>([]);
  const logsEndRef = useRef<HTMLDivElement>(null);

  const fetchClips = useCallback(async () => {
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/clips`);
      if (res.ok) {
        const data = await res.json();
        setRecentClips(data.clips || []);
      }
    } catch {
      // ignore initial fetch error
    }
  }, []);

  useEffect(() => {
    fetchClips();
  }, [fetchClips]);

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [logs]);

  useEffect(() => {
    if (!jobId || status !== "running") return;

    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(`${WS_BASE_URL}/api/videofx/ws/${jobId}`);
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === "status" || msg.type === "update" || msg.type === "full_state") {
            const data = msg.data || msg;
            if (data.status === "completed") {
              setStatus("completed");
              if (data.result) setVideoResult(data.result);
              fetchClips();
              ws?.close();
            } else if (data.status === "failed") {
              setStatus("error");
              setLogs((prev) => [...prev, `Error: ${data.error}`]);
              ws?.close();
            }
          } else if (msg.type === "log") {
            const line = msg.data || msg.message;
            if (line) setLogs((prev) => (prev[prev.length - 1] === line ? prev : [...prev, line]));
          } else if (msg.type === "browser_frame") {
            setBrowserFrame(msg.data);
          }
        } catch (e) {
          console.error("WebSocket message parse error:", e);
        }
      };
    } catch {
      // fallback polling handles updates
    }

    // Reliable HTTP polling fallback in case a fast GPU job finishes before WS connects
    const poll = setInterval(async () => {
      try {
        const res = await apiFetch(`${API_BASE_URL}/api/videofx/status/${jobId}`);
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === "completed") {
          setStatus("completed");
          if (data.result) setVideoResult(data.result);
          fetchClips();
          clearInterval(poll);
        } else if (data.status === "failed") {
          setStatus("error");
          if (data.error) setLogs((prev) => [...prev, `Error: ${data.error}`]);
          clearInterval(poll);
        }
      } catch {
        // retry next tick
      }
    }, 2500);

    return () => {
      clearInterval(poll);
      if (ws) ws.close();
    };
  }, [jobId, status, fetchClips]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) return;

    setStatus("running");
    setLogs([`Submitting job (${ENGINE_OPTIONS.find((x) => x.id === engine)?.label || engine})...`]);
    setBrowserFrame(null);
    setVideoResult(null);

    try {
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt,
          style,
          aspect_ratio: aspectRatio,
          engine,
          camera_motion: cameraMotion,
          duration,
        }),
      });
      const data = await res.json();
      if (res.ok) {
        setJobId(data.job_id);
      } else {
        setStatus("error");
        setLogs((prev) => [...prev, `Error: ${data.detail || "Failed to start job"}`]);
      }
    } catch (e) {
      setStatus("error");
      setLogs((prev) => [...prev, `Request failed: ${e instanceof Error ? e.message : "Unknown error"}`]);
    }
  };

  const handleStop = async () => {
    if (!jobId) return;
    try {
      await apiFetch(`${API_BASE_URL}/api/videofx/job/${jobId}`, { method: "DELETE" });
      setStatus("error");
      setLogs((prev) => [...prev, "Generation cancelled by user."]);
    } catch (e) {
      console.error(e);
    }
  };

  const handleLogin = async () => {
    try {
      await apiFetch(`${API_BASE_URL}/api/videofx/login`, { method: "POST" });
      alert("A browser window will open shortly on your computer. Please log in to your Google Account there. Your session will be saved forever.");
    } catch (e) {
      console.error(e);
    }
  };

  const activeEngineLabel = ENGINE_OPTIONS.find((x) => x.id === engine)?.label || engine;

  return (
    <div className="max-w-6xl mx-auto space-y-6 animate-in fade-in duration-500 pb-16">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-white/[0.07]">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold uppercase tracking-widest mb-2">
            <Film className="h-3 w-3" /> Cinema Flow Engine
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">VideoFX Flow</h1>
          <p className="text-zinc-400 text-sm mt-1">Generate cinema-grade AI video clips locally on GPU ($0) or via cloud engines.</p>
        </div>
        {engine === "google_videofx" && (
          <button onClick={handleLogin} className="btn-secondary !w-auto text-xs px-4 py-2.5">
            <LogIn className="h-4 w-4 text-[#66fcf1]" /> Connect Google Account
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-5 space-y-5">
          <form onSubmit={handleGenerate} className="glass-card p-5 sm:p-6 space-y-5">
            {/* Engine Selector */}
            <div className="space-y-2">
              <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-1.5">
                <Cpu className="h-3.5 w-3.5 text-[#66fcf1]" /> Video Engine
              </label>
              <select
                value={engine}
                onChange={(e) => setEngine(e.target.value)}
                disabled={status === "running"}
                className="modern-select"
              >
                {ENGINE_OPTIONS.map((opt) => (
                  <option key={opt.id} value={opt.id} className="bg-[#0b0f17] text-white">
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Video Prompt</label>
                <span className="text-[10px] font-mono text-zinc-500">{prompt.length} chars</span>
              </div>
              <textarea
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Describe camera movement, lighting, subject, and mood in detail..."
                className="modern-textarea h-32"
                required
                disabled={status === "running"}
              />
              <div className="flex flex-wrap gap-1.5 pt-0.5">
                {[
                  "Drone push-in over neon Tokyo rain, 35mm anamorphic",
                  "Macro slow-motion espresso pour, warm studio rim light",
                  "Astronaut walking across misty Mars canyon at sunrise",
                ].map((sample, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setPrompt(sample)}
                    className="text-[10.5px] px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] border border-white/[0.07] text-zinc-400 hover:text-zinc-100 transition-colors flex items-center gap-1"
                  >
                    <Sparkles className="h-2.5 w-2.5 text-[#66fcf1]" />
                    <span className="truncate max-w-[210px]">{sample}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-3.5 pt-4 border-t border-white/[0.07]">
              <div className="flex items-center gap-2">
                <SlidersHorizontal className="h-3.5 w-3.5 text-[#66fcf1]" />
                <span className="text-[11px] font-bold uppercase tracking-widest text-zinc-300">Camera &amp; Framing</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-[10px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Visual Style</label>
                  <select value={style} onChange={(e) => setStyle(e.target.value)} disabled={status === "running"} className="modern-select">
                    {["Cinematic", "Cyberpunk", "3D Render", "Anime", "Photorealistic", "Watercolor", "Claymation"].map((s) => (
                      <option key={s} value={s} className="bg-[#0b0f17] text-white">
                        {s}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Aspect Ratio</label>
                  <select value={aspectRatio} onChange={(e) => setAspectRatio(e.target.value)} disabled={status === "running"} className="modern-select">
                    <option value="16:9" className="bg-[#0b0f17] text-white">16:9 Landscape</option>
                    <option value="9:16" className="bg-[#0b0f17] text-white">9:16 Vertical</option>
                    <option value="1:1" className="bg-[#0b0f17] text-white">1:1 Square</option>
                  </select>
                </div>
              </div>

              {engine === "local_gpu" && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  <div>
                    <label className="block text-[10px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Camera Motion</label>
                    <select value={cameraMotion} onChange={(e) => setCameraMotion(e.target.value)} disabled={status === "running"} className="modern-select">
                      {CAMERA_MOTIONS.map((m) => (
                        <option key={m.id} value={m.id} className="bg-[#0b0f17] text-white">
                          {m.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Clip Duration</label>
                    <select value={duration} onChange={(e) => setDuration(Number(e.target.value))} disabled={status === "running"} className="modern-select">
                      {[4, 5, 8].map((d) => (
                        <option key={d} value={d} className="bg-[#0b0f17] text-white">
                          {d} Seconds
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>

            <div className="flex gap-3">
              <button type="submit" disabled={status === "running"} className="btn-primary flex-1 !w-auto">
                {status === "running" ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin text-black" /> GENERATING...
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4 fill-black stroke-black" /> GENERATE VIDEO
                  </>
                )}
              </button>

              {status === "running" && (
                <button
                  type="button"
                  onClick={handleStop}
                  className="px-4 py-2 bg-rose-500/20 border border-rose-500/40 text-rose-400 hover:bg-rose-500/30 rounded-xl transition-all"
                  title="Stop Generation"
                >
                  <StopCircle className="h-5 w-5" />
                </button>
              )}
            </div>

            {status === "error" && (
              <div className="p-4 bg-rose-500/10 border border-rose-500/20 rounded-xl flex gap-3 text-rose-300 text-sm">
                <AlertCircle className="h-5 w-5 shrink-0 text-rose-400" />
                <p>Generation failed. Check the automation logs below for details.</p>
              </div>
            )}
          </form>

          {/* Compact Telemetry Logs */}
          <div className="glass-card p-4 space-y-2.5">
            <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
              <h3 className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-1.5">
                <Terminal className="h-3.5 w-3.5 text-[#66fcf1]" /> Automation Logs
              </h3>
              <span className="text-[10px] font-mono text-zinc-500 uppercase">{status}</span>
            </div>
            <div className="bg-[#06080d] border border-white/[0.06] rounded-xl p-3 font-mono text-[11px] text-zinc-400 h-36 overflow-y-auto space-y-1">
              {logs.length === 0 && <div className="text-zinc-600">Ready — enter a prompt and click Generate Video.</div>}
              {logs.map((log, i) => (
                <div key={i} className="border-b border-white/5 pb-1 mb-1 last:border-0 last:pb-0 last:mb-0">
                  <span className="text-[#66fcf1] opacity-75 mr-2">{">"}</span>
                  {log}
                </div>
              ))}
              <div ref={logsEndRef} />
            </div>
          </div>
        </div>

        <div className="xl:col-span-7 space-y-5">
          <div className="glass-card p-4 sm:p-5 min-h-[460px] lg:min-h-[540px] flex flex-col justify-between relative overflow-hidden">
            {/* Monitor Top Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 mb-3 border-b border-white/[0.06] text-[11px]">
              <div className="flex items-center gap-2">
                <span
                  className={`h-2 w-2 rounded-full ${
                    status === "running" ? "bg-[#66fcf1] animate-pulse" : status === "completed" ? "bg-emerald-400" : "bg-zinc-600"
                  }`}
                />
                <span className="font-bold text-zinc-300 uppercase tracking-wider">Cinema Viewport</span>
              </div>
              <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] text-zinc-400">
                <span className="px-2 py-0.5 rounded bg-white/[0.05] border border-white/[0.07]">{activeEngineLabel}</span>
                <span className="px-2 py-0.5 rounded bg-white/[0.05] border border-white/[0.07]">{style}</span>
                <span className="px-2 py-0.5 rounded bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/25">{aspectRatio}</span>
              </div>
            </div>

            <div className="flex-1 rounded-xl bg-[#05070b] border border-white/[0.06] flex items-center justify-center relative overflow-hidden min-h-[380px]">
              {/* Subtle Cinema Viewfinder Corners */}
              <div className="pointer-events-none absolute top-4 left-4 w-5 h-5 border-t-2 border-l-2 border-white/15 rounded-tl-sm" />
              <div className="pointer-events-none absolute top-4 right-4 w-5 h-5 border-t-2 border-r-2 border-white/15 rounded-tr-sm" />
              <div className="pointer-events-none absolute bottom-4 left-4 w-5 h-5 border-b-2 border-l-2 border-white/15 rounded-bl-sm" />
              <div className="pointer-events-none absolute bottom-4 right-4 w-5 h-5 border-b-2 border-r-2 border-white/15 rounded-br-sm" />

              {status === "idle" && !videoResult && (
                <div className="text-center px-6 py-10 space-y-3 max-w-sm">
                  <div className="mx-auto h-12 w-12 rounded-2xl bg-white/[0.04] border border-white/[0.08] flex items-center justify-center text-[#66fcf1]/70">
                    <Maximize className="h-5 w-5" />
                  </div>
                  <p className="text-sm font-bold text-zinc-200 tracking-wide">Ready for Cinema Generation</p>
                  <p className="text-xs text-zinc-500 leading-relaxed">
                    Write a scene prompt or pick a starter preset on the left. Live frames and final rendered MP4 will stream directly into this viewport.
                  </p>
                </div>
              )}

              {status === "running" && !browserFrame && (
                <div className="text-[#66fcf1] flex flex-col items-center gap-4">
                  <Loader2 className="h-8 w-8 animate-spin opacity-75" />
                  <p className="text-xs font-bold tracking-widest uppercase animate-pulse">
                    {engine === "local_gpu" ? "Synthesizing Keyframe on Local GPU..." : "Launching Automation Engine..."}
                  </p>
                </div>
              )}

              {status === "running" && browserFrame && (
                <div className="w-full h-full relative flex items-center justify-center bg-black rounded-xl overflow-hidden">
                  <div className="absolute top-4 left-4 z-10 flex items-center gap-2 bg-black/80 backdrop-blur-md px-3 py-1.5 rounded-full border border-[#66fcf1]/30">
                    <div className="h-2 w-2 rounded-full bg-[#66fcf1] animate-pulse" />
                    <span className="text-[10px] font-bold text-[#66fcf1] tracking-widest">
                      {engine === "local_gpu" ? "ANIMATING CINEMA MOTION" : "LIVE AUTOMATION"}
                    </span>
                  </div>
                  <Image
                    unoptimized
                    width={1280}
                    height={720}
                    src={`data:image/jpeg;base64,${browserFrame}`}
                    alt="Live Preview Frame"
                    className="w-full max-h-[440px] object-contain opacity-95 transition-opacity duration-300"
                  />
                </div>
              )}

              {status === "completed" && videoResult && (
                <div className="w-full h-full relative flex flex-col items-center justify-center bg-black rounded-xl overflow-hidden p-4 gap-4">
                  <video src={getMediaUrl(videoResult)} controls className="w-full max-h-[440px] object-contain rounded-lg" autoPlay loop />
                  <a href={getMediaUrl(videoResult)} download className="btn-primary !w-auto text-xs px-5 py-2.5 flex items-center gap-2">
                    <Download className="h-4 w-4" /> Download VideoFX Clip
                  </a>
                </div>
              )}
            </div>
          </div>

          {/* Recent VideoFX Clips Gallery */}
          {recentClips.length > 0 && (
            <div className="glass-card p-4 space-y-3">
              <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
                <h3 className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5 text-[#66fcf1]" /> Recent VideoFX Clips ({recentClips.length})
                </h3>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {recentClips.slice(0, 4).map((clip) => (
                  <button
                    key={clip.id}
                    type="button"
                    onClick={() => {
                      setVideoResult(clip.video_path);
                      setStatus("completed");
                    }}
                    className="text-left p-3 rounded-xl bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] transition-colors space-y-1.5"
                  >
                    <p className="text-xs font-semibold text-zinc-200 line-clamp-1">{clip.prompt}</p>
                    <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono text-zinc-400">
                      <span className="px-1.5 py-0.5 rounded bg-white/[0.05]">{clip.style}</span>
                      <span className="px-1.5 py-0.5 rounded bg-[#66fcf1]/10 text-[#66fcf1]">{clip.aspect_ratio}</span>
                      {clip.duration && <span>{clip.duration}s</span>}
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
