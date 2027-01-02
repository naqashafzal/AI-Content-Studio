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
  Wand2,
  Music,
  Layers,
  Trash2,
  RefreshCw,
  Upload,
  Palette,
  Type,
  Clapperboard,
  X,
  Mic,
  Scissors,
  CheckCircle2,
  Captions,
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";

interface VideoFXClip {
  id: string;
  video_path: string;
  thumbnail_path?: string | null;
  prompt: string;
  style: string;
  aspect_ratio: string;
  engine: string;
  camera_motion?: string;
  color_grade?: string;
  duration?: number;
  shot_count?: number;
  has_voiceover?: boolean;
  mode_tag?: string;
  created_at: number;
}

const ENGINE_OPTIONS = [
  { id: "local_gpu", label: "Local GPU Cinema ($0)" },
  { id: "google_videofx", label: "Google Flow / VideoFX" },
  { id: "wavespeed", label: "WaveSpeed AI (Cloud)" },
];

const CAMERA_MOTIONS = [
  { id: "push_in", label: "Slow Push-In" },
  { id: "pull_out", label: "Dramatic Pull-Out" },
  { id: "pan_left", label: "Cinematic Pan Left" },
  { id: "pan_right", label: "Cinematic Pan Right" },
];

const COLOR_GRADES = [
  { id: "natural", label: "Natural Cinema" },
  { id: "teal_orange", label: "Teal & Orange" },
  { id: "noir", label: "Noir Monochrome" },
  { id: "golden_hour", label: "Golden Hour" },
  { id: "cyberpunk", label: "Cyberpunk Neon" },
];

const TRANSITIONS = [
  { id: "fade", label: "Smooth Dissolve" },
  { id: "wipeleft", label: "Whip Left" },
  { id: "smoothup", label: "Vertical Glide" },
  { id: "circleopen", label: "Radial Iris" },
  { id: "fadewhite", label: "Flash Cut" },
];

const VOICE_OPTIONS = [
  { id: "andrew", label: "Andrew — Warm Creator" },
  { id: "brian", label: "Brian — Deep Cinematic" },
  { id: "ava", label: "Ava — Expressive Female" },
  { id: "emma", label: "Emma — Storytelling" },
  { id: "ryan", label: "Ryan — British Doc" },
];

const VOICE_STYLES = ["Cinematic", "Scary Story", "Motivation / Hustle", "Tech News Short", "Product Promo"];

const STARTER_PRESETS = [
  { label: "Neon Tokyo Rain", prompt: "Drone push-in over neon Tokyo rain street, wet asphalt reflections, 35mm anamorphic" },
  { label: "Espresso Macro", prompt: "Macro slow-motion espresso pour into glass cup, warm golden studio rim light" },
  { label: "Mars Canyon", prompt: "Lone astronaut walking across misty red Mars canyon at sunrise, epic wide shot" },
];

const AI_EDIT_CHIPS = [
  "Slow motion 0.8x, Teal & Orange grade, 2.39:1 bars",
  "Noir Monochrome, 35mm grain, trim to first 6 seconds",
  "Fast 1.25x energy cut, Cyberpunk Neon grade",
];

export default function VideoFXPage() {
  const [inputMode, setInputMode] = useState<"text" | "image" | "video">("text");
  const [prompt, setPrompt] = useState("");
  const [referenceImage, setReferenceImage] = useState<string | null>(null);
  const [uploadingRef, setUploadingRef] = useState(false);

  const [referenceVideo, setReferenceVideo] = useState<string | null>(null);
  const [refVideoThumb, setRefVideoThumb] = useState<string | null>(null);
  const [refVideoDur, setRefVideoDur] = useState<number>(0);
  const [uploadingVideo, setUploadingVideo] = useState(false);
  const [editInstruction, setEditInstruction] = useState("");
  const [speed, setSpeed] = useState(1.0);
  const [muteOriginal, setMuteOriginal] = useState(false);

  // Voiceover state (works on Image, Text, and Video AI Edit!)
  const [voiceoverText, setVoiceoverText] = useState("");
  const [voice, setVoice] = useState("brian");
  const [voiceStyle, setVoiceStyle] = useState("Cinematic");
  const [writingVo, setWritingVo] = useState(false);
  const [autoCaptions, setAutoCaptions] = useState(true);

  const [status, setStatus] = useState("idle");
  const [jobId, setJobId] = useState<string | null>(null);
  const [logs, setLogs] = useState<string[]>([]);
  const [browserFrame, setBrowserFrame] = useState<string | null>(null);
  const [videoResult, setVideoResult] = useState<string | null>(null);

  const [style, setStyle] = useState("Cinematic");
  const [aspectRatio, setAspectRatio] = useState("16:9");
  const [engine, setEngine] = useState("local_gpu");
  const [googleConnected, setGoogleConnected] = useState(false);
  const [cameraMotion, setCameraMotion] = useState("push_in");
  const [colorGrade, setColorGrade] = useState("teal_orange");
  const [transition, setTransition] = useState("fade");
  const [filmGrain, setFilmGrain] = useState(false);
  const [letterbox, setLetterbox] = useState(false);
  const [titleOverlay, setTitleOverlay] = useState("");
  const [duration, setDuration] = useState(5);
  const [shotCount, setShotCount] = useState<1 | 3 | 6>(1);
  const [customShots, setCustomShots] = useState<string[]>([]);
  const [planningShots, setPlanningShots] = useState(false);
  const [addMusic, setAddMusic] = useState(true);
  const [enhancing, setEnhancing] = useState(false);
  const [recentClips, setRecentClips] = useState<VideoFXClip[]>([]);

  const logsEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const videoInputRef = useRef<HTMLInputElement>(null);

  const fetchClips = useCallback(async () => {
    try {
      const [clipsRes, gRes] = await Promise.all([
        apiFetch(`${API_BASE_URL}/api/videofx/clips`),
        apiFetch(`${API_BASE_URL}/api/videofx/google-status`),
      ]);
      if (clipsRes.ok) {
        const data = await clipsRes.json();
        setRecentClips(data.clips || []);
      }
      if (gRes.ok) {
        const gData = await gRes.json();
        setGoogleConnected(Boolean(gData.connected));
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
              setLogs((prev) =>
                prev[prev.length - 1]?.includes("Cinema clip ready")
                  ? prev
                  : [...prev, "✅ Cinema clip ready! Loaded into Cinema Viewport."]
              );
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

    const poll = setInterval(async () => {
      try {
        const res = await apiFetch(`${API_BASE_URL}/api/videofx/status/${jobId}`);
        if (!res.ok) return;
        const data = await res.json();
        if (data.status === "completed") {
          setStatus("completed");
          if (data.result) setVideoResult(data.result);
          setLogs((prev) =>
            prev[prev.length - 1]?.includes("Cinema clip ready")
              ? prev
              : [...prev, "✅ Cinema clip ready! Loaded into Cinema Viewport."]
          );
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

  const handleUploadFrame = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingRef(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/upload-frame`, { method: "POST", body: form });
      if (res.ok) {
        const data = await res.json();
        setReferenceImage(data.reference_image);
        if (!prompt.trim()) setPrompt(`Animated ${file.name.replace(/\.[^.]+$/, "")}`);
      }
    } finally {
      setUploadingRef(false);
    }
  };

  const handleUploadVideo = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingVideo(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/upload-video`, { method: "POST", body: form });
      if (res.ok) {
        const data = await res.json();
        setReferenceVideo(data.reference_video);
        setRefVideoThumb(data.thumbnail_path || null);
        setRefVideoDur(data.duration || 0);
      }
    } finally {
      setUploadingVideo(false);
    }
  };

  const handleEnhancePrompt = async () => {
    if (!prompt.trim() || enhancing || status === "running") return;
    setEnhancing(true);
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/enhance-prompt`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, style }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.enhanced_prompt) setPrompt(data.enhanced_prompt);
      }
    } finally {
      setEnhancing(false);
    }
  };

  const handleWriteVoiceover = async () => {
    const seed = prompt.trim() || editInstruction.trim() || "Epic cinematic reveal";
    if (writingVo || status === "running") return;
    setWritingVo(true);
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/write-voiceover`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: seed, style: voiceStyle, duration }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.voiceover_text) setVoiceoverText(data.voiceover_text);
      }
    } finally {
      setWritingVo(false);
    }
  };

  const handlePlanShots = async () => {
    if (!prompt.trim() || planningShots || status === "running") return;
    setPlanningShots(true);
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/plan-shots`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt, style, shot_count: shotCount >= 6 ? 6 : 3 }),
      });
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data.shots) && data.shots.length > 0) {
          setCustomShots(data.shots.slice(0, shotCount >= 6 ? 6 : 3));
        }
      }
    } finally {
      setPlanningShots(false);
    }
  };

  const triggerGeneration = async () => {
    if (inputMode === "text" && !prompt.trim()) return;
    if (inputMode === "image" && !referenceImage) return;
    if (inputMode === "video" && !referenceVideo) return;

    setJobId(null);
    setStatus("running");
    setLogs([
      inputMode === "video"
        ? "Submitting Video → AI Edit job..."
        : inputMode === "image"
          ? "Submitting Image → Cinema animation job..."
          : `Submitting job (${ENGINE_OPTIONS.find((x) => x.id === engine)?.label || engine})...`,
    ]);
    setBrowserFrame(null);
    setVideoResult(null);

    try {
      const effectivePrompt =
        inputMode === "video"
          ? editInstruction.trim() || "AI Edited Video"
          : prompt.trim() || "Cinema Flow Clip";
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/generate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: effectivePrompt,
          style,
          aspect_ratio: aspectRatio,
          engine: inputMode === "text" ? engine : "local_gpu",
          camera_motion: cameraMotion,
          color_grade: colorGrade,
          transition,
          film_grain: filmGrain,
          letterbox,
          title_overlay: titleOverlay.trim(),
          duration:
            inputMode === "text" && shotCount === 6
              ? Math.max(duration, 24)
              : inputMode === "text" && shotCount === 3
                ? Math.max(duration, 10)
                : duration,
          shot_count: inputMode === "text" && engine === "local_gpu" ? shotCount : 1,
          custom_shots: inputMode === "text" && shotCount > 1 && customShots.length === shotCount ? customShots : null,
          add_music: addMusic,
          voiceover_text: voiceoverText.trim(),
          voice,
          voice_style: voiceStyle,
          auto_captions: autoCaptions && (Boolean(voiceoverText.trim()) || inputMode === "video"),
          reference_image: inputMode === "image" ? referenceImage : null,
          reference_video: inputMode === "video" ? referenceVideo : null,
          edit_instruction: inputMode === "video" ? editInstruction.trim() : "",
          speed: inputMode === "video" ? speed : 1.0,
          mute_original: inputMode === "video" ? muteOriginal : false,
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

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    await triggerGeneration();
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

  const handleDeleteClip = async (clipId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/videofx/clips/${clipId}`, { method: "DELETE" });
      if (res.ok) setRecentClips((prev) => prev.filter((c) => c.id !== clipId));
    } catch {
      // ignore
    }
  };

  const handleLogin = async () => {
    try {
      await apiFetch(`${API_BASE_URL}/api/videofx/login`, { method: "POST" });
      alert("Google Flow (labs.google/fx/tools/flow) is opening in Chrome. Sign in once and your session will be saved permanently.");
    } catch (e) {
      console.error(e);
    }
  };

  const activeEngineLabel =
    inputMode === "video"
      ? "Video → AI Edit"
      : inputMode === "image"
        ? "Image → Cinema"
        : ENGINE_OPTIONS.find((x) => x.id === engine)?.label || engine;

  return (
    <div className="max-w-6xl mx-auto space-y-6 animate-in fade-in duration-500 pb-16">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-white/[0.07]">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold uppercase tracking-widest mb-2">
            <Film className="h-3 w-3" /> Real-Time Cinema Flow Studio
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">VideoFX Flow</h1>
          <p className="text-zinc-400 text-sm mt-1">
            Text-to-Cinema, Image-to-Cinema with Voiceover, AI Video Editor, and Google Flow automation in one studio.
          </p>
        </div>
        {inputMode === "text" && engine === "google_videofx" && (
          <div className="flex items-center gap-2.5">
            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[11px] font-bold border ${
                googleConnected
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : "bg-amber-500/10 border-amber-500/30 text-amber-300"
              }`}
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              {googleConnected ? "Google Flow Connected" : "Google Sign-In Needed"}
            </span>
            <button onClick={handleLogin} className="btn-secondary !w-auto text-xs px-4 py-2">
              <LogIn className="h-4 w-4 text-[#66fcf1]" /> {googleConnected ? "Reconnect Google" : "Connect Google Account"}
            </button>
          </div>
        )}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-5 space-y-5">
          <form onSubmit={handleGenerate} className="glass-card p-5 sm:p-6 space-y-5">
            {/* 3-Mode Cinema Workflow Switch */}
            <div className="grid grid-cols-3 gap-1 p-1 rounded-xl bg-[#07090e] border border-white/[0.08]">
              <button
                type="button"
                onClick={() => setInputMode("text")}
                disabled={status === "running"}
                className={`py-2 px-1.5 rounded-lg text-[11px] font-bold transition-all whitespace-nowrap ${
                  inputMode === "text" ? "bg-[#66fcf1]/15 text-[#66fcf1] border border-[#66fcf1]/30" : "text-zinc-400 hover:text-white"
                }`}
              >
                Text → Cinema
              </button>
              <button
                type="button"
                onClick={() => setInputMode("image")}
                disabled={status === "running"}
                className={`py-2 px-1.5 rounded-lg text-[11px] font-bold transition-all whitespace-nowrap ${
                  inputMode === "image" ? "bg-[#66fcf1]/15 text-[#66fcf1] border border-[#66fcf1]/30" : "text-zinc-400 hover:text-white"
                }`}
              >
                Image → Cinema
              </button>
              <button
                type="button"
                onClick={() => setInputMode("video")}
                disabled={status === "running"}
                className={`py-2 px-1.5 rounded-lg text-[11px] font-bold transition-all whitespace-nowrap ${
                  inputMode === "video" ? "bg-[#66fcf1]/15 text-[#66fcf1] border border-[#66fcf1]/30" : "text-zinc-400 hover:text-white"
                }`}
              >
                Video → AI Edit
              </button>
            </div>

            {/* MODE 1: TEXT -> CINEMA */}
            {inputMode === "text" && (
              <>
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
                  <div className="flex items-center justify-between gap-2">
                    <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Video Prompt</label>
                    <button
                      type="button"
                      onClick={handleEnhancePrompt}
                      disabled={!prompt.trim() || enhancing || status === "running"}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#66fcf1]/10 hover:bg-[#66fcf1]/20 border border-[#66fcf1]/25 text-[#66fcf1] text-[10.5px] font-bold transition-colors disabled:opacity-40 whitespace-nowrap"
                    >
                      {enhancing ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wand2 className="h-3 w-3" />}
                      {enhancing ? "Enhancing..." : "Enhance Prompt"}
                    </button>
                  </div>
                  <textarea
                    value={prompt}
                    onChange={(e) => setPrompt(e.target.value)}
                    placeholder="Describe camera movement, lighting, subject, and mood in detail..."
                    className="modern-textarea h-24"
                    required
                    disabled={status === "running"}
                  />
                  <div className="flex flex-wrap gap-1.5">
                    {STARTER_PRESETS.map((sample, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => {
                          setPrompt(sample.prompt);
                          setCustomShots([]);
                        }}
                        className="text-[10.5px] px-2.5 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] border border-white/[0.07] text-zinc-300 hover:text-white transition-colors flex items-center gap-1 whitespace-nowrap"
                      >
                        <Sparkles className="h-2.5 w-2.5 text-[#66fcf1]" />
                        <span>{sample.label}</span>
                      </button>
                    ))}
                  </div>
                </div>
              </>
            )}

            {/* MODE 2: IMAGE -> CINEMA */}
            {inputMode === "image" && (
              <div className="space-y-3">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-1.5">
                  <Upload className="h-3.5 w-3.5 text-[#66fcf1]" /> Upload Image (PNG / JPG / WEBP)
                </label>
                <input ref={fileInputRef} type="file" accept="image/png,image/jpeg,image/webp" onChange={handleUploadFrame} className="hidden" />
                {referenceImage ? (
                  <div className="relative rounded-xl overflow-hidden border border-white/15 bg-black">
                    <Image unoptimized width={640} height={360} src={getMediaUrl(referenceImage)} alt="Uploaded frame" className="w-full h-36 object-cover" />
                    <button
                      type="button"
                      onClick={() => setReferenceImage(null)}
                      className="absolute top-2 right-2 p-1.5 rounded-lg bg-black/75 text-zinc-300 hover:text-rose-400"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    disabled={uploadingRef}
                    className="w-full h-32 rounded-xl border border-dashed border-white/15 hover:border-[#66fcf1]/50 bg-black/40 flex flex-col items-center justify-center gap-1.5 text-zinc-400 hover:text-white transition-colors"
                  >
                    {uploadingRef ? <Loader2 className="h-5 w-5 animate-spin text-[#66fcf1]" /> : <Upload className="h-5 w-5 text-[#66fcf1]" />}
                    <span className="text-xs font-semibold">{uploadingRef ? "Uploading Image..." : "Click to Upload Image"}</span>
                    <span className="text-[10px] text-zinc-500">Animate with camera motion, LUTs, voiceover &amp; score</span>
                  </button>
                )}
              </div>
            )}

            {/* MODE 3: VIDEO -> AI EDIT */}
            {inputMode === "video" && (
              <div className="space-y-3.5">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-1.5">
                  <Scissors className="h-3.5 w-3.5 text-[#66fcf1]" /> Upload Video to Edit with AI (MP4 / MOV / WEBM)
                </label>
                <input ref={videoInputRef} type="file" accept="video/mp4,video/quicktime,video/webm,video/x-matroska" onChange={handleUploadVideo} className="hidden" />
                {referenceVideo ? (
                  <div className="relative rounded-xl overflow-hidden border border-white/15 bg-black p-2.5 flex items-center gap-3">
                    {refVideoThumb && (
                      <Image unoptimized width={120} height={68} src={getMediaUrl(refVideoThumb)} alt="Video thumbnail" className="w-24 h-14 rounded-lg object-cover shrink-0" />
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="text-xs font-bold text-white truncate">{referenceVideo.split("/").pop()}</p>
                      <p className="text-[10.5px] font-mono text-[#66fcf1]">{refVideoDur}s source clip loaded</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        setReferenceVideo(null);
                        setRefVideoThumb(null);
                      }}
                      className="p-1.5 rounded-lg bg-white/5 text-zinc-400 hover:text-rose-400"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => videoInputRef.current?.click()}
                    disabled={uploadingVideo}
                    className="w-full h-28 rounded-xl border border-dashed border-white/15 hover:border-[#66fcf1]/50 bg-black/40 flex flex-col items-center justify-center gap-1.5 text-zinc-400 hover:text-white transition-colors"
                  >
                    {uploadingVideo ? <Loader2 className="h-5 w-5 animate-spin text-[#66fcf1]" /> : <Upload className="h-5 w-5 text-[#66fcf1]" />}
                    <span className="text-xs font-semibold">{uploadingVideo ? "Uploading Video..." : "Click to Upload Video Clip"}</span>
                    <span className="text-[10px] text-zinc-500">AI trims, speeds, color-grades, adds titles &amp; voiceover</span>
                  </button>
                )}

                <div className="space-y-2">
                  <label className="text-[10.5px] font-bold text-zinc-300 uppercase tracking-wider">AI Edit Instruction</label>
                  <textarea
                    value={editInstruction}
                    onChange={(e) => setEditInstruction(e.target.value)}
                    placeholder="e.g. Trim to first 6 seconds, slow motion 0.8x, Teal & Orange grade, 2.39:1 bars, title 'THE BEGINNING'"
                    className="modern-textarea h-20"
                    disabled={status === "running"}
                  />
                  <div className="flex flex-wrap gap-1.5">
                    {AI_EDIT_CHIPS.map((chip, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => setEditInstruction(chip)}
                        className="text-[10px] px-2 py-1 rounded-lg bg-white/[0.04] hover:bg-white/[0.09] border border-white/[0.07] text-zinc-300 hover:text-white transition-colors"
                      >
                        {chip}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[10px] font-bold text-zinc-400 mb-1 uppercase tracking-wider">Playback Speed</label>
                    <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} disabled={status === "running"} className="modern-select !py-2">
                      {[
                        { v: 0.75, l: "0.75x Slow Motion" },
                        { v: 1.0, l: "1.0x Normal" },
                        { v: 1.25, l: "1.25x Energetic" },
                        { v: 1.5, l: "1.5x Fast Cut" },
                      ].map((s) => (
                        <option key={s.v} value={s.v} className="bg-[#0b0f17] text-white">
                          {s.l}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex flex-col justify-end">
                    <button
                      type="button"
                      onClick={() => setMuteOriginal((v) => !v)}
                      disabled={status === "running"}
                      className={`py-2 px-3 rounded-xl border text-[11px] font-bold transition-all ${
                        muteOriginal ? "bg-amber-500/15 border-amber-500/35 text-amber-300" : "bg-[#07090e] border-white/[0.08] text-zinc-400"
                      }`}
                    >
                      Mute Original: {muteOriginal ? "YES" : "NO"}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {/* VOICEOVER NARRATION (Available across ALL 3 modes!) */}
            <div className="space-y-3 pt-4 border-t border-white/[0.07]">
              <div className="flex items-center justify-between gap-2">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-1.5">
                  <Mic className="h-3.5 w-3.5 text-[#66fcf1]" /> Voiceover Narration (Optional · $0)
                </label>
                <button
                  type="button"
                  onClick={handleWriteVoiceover}
                  disabled={writingVo || status === "running"}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#66fcf1]/10 hover:bg-[#66fcf1]/20 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold transition-colors disabled:opacity-40 whitespace-nowrap"
                >
                  {writingVo ? <Loader2 className="h-3 w-3 animate-spin" /> : <Sparkles className="h-3 w-3" />}
                  {writingVo ? "Writing..." : "Auto-Write VO"}
                </button>
              </div>
              <textarea
                value={voiceoverText}
                onChange={(e) => setVoiceoverText(e.target.value)}
                placeholder="Type narration to speak over your image/video (leave blank for music-only)..."
                className="modern-textarea h-16 text-xs"
                disabled={status === "running"}
              />
              {voiceoverText.trim() && (
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-[9.5px] font-bold text-zinc-400 mb-1 uppercase tracking-wider">Human Voice</label>
                    <select value={voice} onChange={(e) => setVoice(e.target.value)} disabled={status === "running"} className="modern-select !py-2 text-xs">
                      {VOICE_OPTIONS.map((v) => (
                        <option key={v.id} value={v.id} className="bg-[#0b0f17] text-white">
                          {v.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[9.5px] font-bold text-zinc-400 mb-1 uppercase tracking-wider">Voice Acting</label>
                    <select value={voiceStyle} onChange={(e) => setVoiceStyle(e.target.value)} disabled={status === "running"} className="modern-select !py-2 text-xs">
                      {VOICE_STYLES.map((vs) => (
                        <option key={vs} value={vs} className="bg-[#0b0f17] text-white">
                          {vs}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>

            {/* Camera, LUT & Cinema Look */}
            <div className="space-y-3.5 pt-4 border-t border-white/[0.07]">
              <div className="flex items-center gap-2">
                <SlidersHorizontal className="h-3.5 w-3.5 text-[#66fcf1]" />
                <span className="text-[11px] font-bold uppercase tracking-widest text-zinc-300">Camera, Color &amp; Cinema Look</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {inputMode === "text" && (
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
                )}
                <div>
                  <label className="block text-[10px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Aspect Ratio</label>
                  <select value={aspectRatio} onChange={(e) => setAspectRatio(e.target.value)} disabled={status === "running"} className="modern-select">
                    <option value="16:9" className="bg-[#0b0f17] text-white">16:9 Landscape</option>
                    <option value="9:16" className="bg-[#0b0f17] text-white">9:16 Vertical</option>
                    <option value="1:1" className="bg-[#0b0f17] text-white">1:1 Square</option>
                  </select>
                </div>

                {inputMode !== "video" && (inputMode === "image" || engine === "local_gpu") && (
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
                )}

                <div>
                  <label className="text-[10px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider flex items-center gap-1">
                    <Palette className="h-3 w-3 text-[#66fcf1]" /> Color Grade LUT
                  </label>
                  <select value={colorGrade} onChange={(e) => setColorGrade(e.target.value)} disabled={status === "running"} className="modern-select">
                    {COLOR_GRADES.map((g) => (
                      <option key={g.id} value={g.id} className="bg-[#0b0f17] text-white">
                        {g.label}
                      </option>
                    ))}
                  </select>
                </div>

                {inputMode !== "video" && (inputMode === "image" || engine === "local_gpu") && (
                  <div>
                    <label className="block text-[10px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Clip Duration</label>
                    <select value={duration} onChange={(e) => setDuration(Number(e.target.value))} disabled={status === "running"} className="modern-select">
                      {[4, 5, 8, 10, 15, 24, 30].map((d) => (
                        <option key={d} value={d} className="bg-[#0b0f17] text-white">
                          {d} Seconds
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div>
                  <label className="text-[10px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider flex items-center gap-1">
                    <Type className="h-3 w-3 text-[#66fcf1]" /> Opening Title
                  </label>
                  <input
                    type="text"
                    value={titleOverlay}
                    onChange={(e) => setTitleOverlay(e.target.value)}
                    placeholder="e.g. NEO TOKYO 2089"
                    disabled={status === "running"}
                    className="modern-input !py-2 text-xs"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <button
                  type="button"
                  onClick={() => setAddMusic((v) => !v)}
                  disabled={status === "running"}
                  className={`py-2 px-2 rounded-xl border text-[10.5px] font-bold transition-all flex items-center justify-center gap-1 ${
                    addMusic ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300" : "bg-[#07090e] border-white/[0.08] text-zinc-400"
                  }`}
                >
                  <Music className="h-3 w-3" /> Score {addMusic ? "ON" : "OFF"}
                </button>
                <button
                  type="button"
                  onClick={() => setAutoCaptions((v) => !v)}
                  disabled={status === "running"}
                  className={`py-2 px-2 rounded-xl border text-[10.5px] font-bold transition-all flex items-center justify-center gap-1 ${
                    autoCaptions ? "bg-[#66fcf1]/15 border-[#66fcf1]/35 text-[#66fcf1]" : "bg-[#07090e] border-white/[0.08] text-zinc-400"
                  }`}
                >
                  <Captions className="h-3 w-3" /> Captions {autoCaptions ? "ON" : "OFF"}
                </button>
                <button
                  type="button"
                  onClick={() => setFilmGrain((v) => !v)}
                  disabled={status === "running"}
                  className={`py-2 px-2 rounded-xl border text-[10.5px] font-bold transition-all ${
                    filmGrain ? "bg-[#66fcf1]/15 border-[#66fcf1]/35 text-[#66fcf1]" : "bg-[#07090e] border-white/[0.08] text-zinc-400"
                  }`}
                >
                  35mm Grain {filmGrain ? "ON" : "OFF"}
                </button>
                <button
                  type="button"
                  onClick={() => setLetterbox((v) => !v)}
                  disabled={status === "running"}
                  className={`py-2 px-2 rounded-xl border text-[10.5px] font-bold transition-all ${
                    letterbox ? "bg-[#66fcf1]/15 border-[#66fcf1]/35 text-[#66fcf1]" : "bg-[#07090e] border-white/[0.08] text-zinc-400"
                  }`}
                >
                  2.39:1 Bars {letterbox ? "ON" : "OFF"}
                </button>
              </div>
              {autoCaptions && (
                <div className="flex items-center justify-between text-[10px] text-zinc-500 px-1">
                  <span>Subtitles burn automatically when Voiceover or Video speech is present.</span>
                  <Link href="/settings" className="text-[#66fcf1] hover:underline font-semibold whitespace-nowrap ml-2">
                    Edit Global Template →
                  </Link>
                </div>
              )}

              {/* Editable 3-Shot Storyboard (Text + Local GPU mode) */}
              {inputMode === "text" && engine === "local_gpu" && (
                <div className="space-y-3 pt-2 border-t border-white/[0.06]">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="space-y-1.5">
                      <label className="text-[10px] font-bold text-zinc-400 uppercase tracking-wider flex items-center gap-1">
                        <Layers className="h-3 w-3 text-[#66fcf1]" /> Shot Mode
                      </label>
                      <div className="grid grid-cols-3 gap-1 p-1 rounded-xl bg-[#07090e] border border-white/[0.08]">
                        <button
                          type="button"
                          onClick={() => {
                            setShotCount(1);
                            setCustomShots([]);
                          }}
                          disabled={status === "running"}
                          className={`py-1.5 rounded-lg text-[10.5px] font-bold transition-all ${
                            shotCount === 1 ? "bg-[#66fcf1]/15 text-[#66fcf1] border border-[#66fcf1]/30" : "text-zinc-400 hover:text-white"
                          }`}
                        >
                          1 Shot
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setShotCount(3);
                            setCustomShots([]);
                            if (duration < 10) setDuration(10);
                          }}
                          disabled={status === "running"}
                          className={`py-1.5 rounded-lg text-[10.5px] font-bold transition-all ${
                            shotCount === 3 ? "bg-[#66fcf1]/15 text-[#66fcf1] border border-[#66fcf1]/30" : "text-zinc-400 hover:text-white"
                          }`}
                        >
                          3-Shot
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setShotCount(6);
                            setCustomShots([]);
                            if (duration < 24) setDuration(24);
                          }}
                          disabled={status === "running"}
                          className={`py-1.5 rounded-lg text-[10.5px] font-bold transition-all ${
                            shotCount === 6 ? "bg-[#66fcf1]/15 text-[#66fcf1] border border-[#66fcf1]/30" : "text-zinc-400 hover:text-white"
                          }`}
                        >
                          6-Shot
                        </button>
                      </div>
                    </div>

                    {shotCount > 1 && (
                      <div className="space-y-1.5">
                        <label className="block text-[10px] font-bold text-zinc-400 uppercase tracking-wider">Shot Transition</label>
                        <select value={transition} onChange={(e) => setTransition(e.target.value)} disabled={status === "running"} className="modern-select !py-2">
                          {TRANSITIONS.map((t) => (
                            <option key={t.id} value={t.id} className="bg-[#0b0f17] text-white">
                              {t.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    )}
                  </div>

                  {shotCount > 1 && (
                    <div className="space-y-2.5 p-3 rounded-xl bg-black/40 border border-white/[0.07]">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-bold uppercase tracking-wider text-zinc-300 flex items-center gap-1.5">
                          <Clapperboard className="h-3.5 w-3.5 text-[#66fcf1]" /> {shotCount}-Shot Storyboard
                        </span>
                        <button
                          type="button"
                          onClick={handlePlanShots}
                          disabled={!prompt.trim() || planningShots || status === "running"}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#66fcf1]/10 hover:bg-[#66fcf1]/20 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold disabled:opacity-40 whitespace-nowrap"
                        >
                          {planningShots ? <Loader2 className="h-3 w-3 animate-spin" /> : <Sparkles className="h-3 w-3" />}
                          {planningShots ? "Planning..." : customShots.length ? "Re-Plan Shots" : `Plan ${shotCount} Shots`}
                        </button>
                      </div>
                      {customShots.length === shotCount ? (
                        <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                          {customShots.map((shot, idx) => (
                            <div key={idx} className="space-y-1">
                              <label className="text-[9.5px] font-mono uppercase text-zinc-500">
                                Shot {idx + 1} / {shotCount}
                              </label>
                              <textarea
                                rows={2}
                                value={shot}
                                onChange={(e) => {
                                  const next = [...customShots];
                                  next[idx] = e.target.value;
                                  setCustomShots(next);
                                }}
                                disabled={status === "running"}
                                className="modern-textarea !py-1.5 text-[11px] leading-snug"
                              />
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="text-[10.5px] text-zinc-500">
                          Click <strong>Plan {shotCount} Shots</strong> to preview &amp; edit each camera angle before rendering.
                        </p>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className="flex gap-3">
              <button
                type="submit"
                disabled={
                  status === "running" ||
                  (inputMode === "image" && !referenceImage) ||
                  (inputMode === "video" && !referenceVideo)
                }
                className="btn-primary flex-1 !w-auto disabled:opacity-40"
              >
                {status === "running" ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin text-black" /> PROCESSING...
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4 fill-black stroke-black" />{" "}
                    {inputMode === "video"
                      ? "APPLY AI VIDEO EDIT"
                      : inputMode === "image"
                        ? voiceoverText.trim()
                          ? "ANIMATE IMAGE + VOICEOVER"
                          : "ANIMATE IMAGE"
                        : shotCount > 1 && engine === "local_gpu"
                          ? `GENERATE ${shotCount}-SHOT ${shotCount >= 6 ? "TRAILER" : "REEL"}`
                          : "GENERATE VIDEO"}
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
              {logs.length === 0 && <div className="text-zinc-600">Ready — generate from text, animate an image with voiceover, or AI-edit any video.</div>}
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
                <span className="px-2 py-0.5 rounded bg-white/[0.05] border border-white/[0.07]">
                  {COLOR_GRADES.find((g) => g.id === colorGrade)?.label || colorGrade}
                </span>
                <span className="px-2 py-0.5 rounded bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/25">{aspectRatio}</span>
              </div>
            </div>

            <div className="flex-1 rounded-xl bg-[#05070b] border border-white/[0.06] flex items-center justify-center relative overflow-hidden min-h-[380px]">
              <div className="pointer-events-none absolute top-4 left-4 w-5 h-5 border-t-2 border-l-2 border-white/15 rounded-tl-sm" />
              <div className="pointer-events-none absolute top-4 right-4 w-5 h-5 border-t-2 border-r-2 border-white/15 rounded-tr-sm" />
              <div className="pointer-events-none absolute bottom-4 left-4 w-5 h-5 border-b-2 border-l-2 border-white/15 rounded-bl-sm" />
              <div className="pointer-events-none absolute bottom-4 right-4 w-5 h-5 border-b-2 border-r-2 border-white/15 rounded-br-sm" />

              {status === "idle" && !videoResult && (
                <div className="text-center px-6 py-10 space-y-3 max-w-sm">
                  <div className="mx-auto h-12 w-12 rounded-2xl bg-white/[0.04] border border-white/[0.08] flex items-center justify-center text-[#66fcf1]/70">
                    <Maximize className="h-5 w-5" />
                  </div>
                  <p className="text-sm font-bold text-zinc-200 tracking-wide">Real-Time Cinema Flow Ready</p>
                  <p className="text-xs text-zinc-500 leading-relaxed">
                    Create from text, animate images with style-acted voiceover, AI-edit uploaded videos, or drive Google Flow live in this viewport.
                  </p>
                </div>
              )}

              {status === "running" && !browserFrame && (
                <div className="text-[#66fcf1] flex flex-col items-center gap-4">
                  <Loader2 className="h-8 w-8 animate-spin opacity-75" />
                  <p className="text-xs font-bold tracking-widest uppercase animate-pulse">
                    {inputMode === "video"
                      ? "AI Director Editing Video..."
                      : inputMode === "image"
                        ? "Animating Image + Mastering Audio..."
                        : "Rendering Cinema Sequence..."}
                  </p>
                </div>
              )}

              {status === "running" && browserFrame && (
                <div className="w-full h-full relative flex items-center justify-center bg-black rounded-xl overflow-hidden">
                  <div className="absolute top-4 left-4 z-10 flex items-center gap-2 bg-black/80 backdrop-blur-md px-3 py-1.5 rounded-full border border-[#66fcf1]/30">
                    <div className="h-2 w-2 rounded-full bg-[#66fcf1] animate-pulse" />
                    <span className="text-[10px] font-bold text-[#66fcf1] tracking-widest">
                      {engine === "google_videofx" && inputMode === "text" ? "LIVE GOOGLE FLOW" : "RENDERING CINEMA GRADE"}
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
                  <div className="flex flex-wrap items-center justify-center gap-2.5">
                    <a href={getMediaUrl(videoResult)} download className="btn-primary !w-auto text-xs px-5 py-2.5 flex items-center gap-2">
                      <Download className="h-4 w-4" /> Download Clip
                    </a>
                    <button
                      type="button"
                      onClick={triggerGeneration}
                      className="btn-secondary !w-auto text-xs px-4 py-2.5 flex items-center gap-2"
                    >
                      <RefreshCw className="h-3.5 w-3.5 text-[#66fcf1]" /> Re-Render Variation
                    </button>
                  </div>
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
                {recentClips.slice(0, 6).map((clip) => (
                  <div
                    key={clip.id}
                    onClick={() => {
                      setVideoResult(clip.video_path);
                      setStatus("completed");
                    }}
                    className="group cursor-pointer rounded-xl bg-white/[0.03] hover:bg-white/[0.07] border border-white/[0.07] overflow-hidden transition-colors"
                  >
                    {clip.thumbnail_path && (
                      <div className="relative h-24 w-full bg-black overflow-hidden">
                        <Image
                          unoptimized
                          width={320}
                          height={180}
                          src={getMediaUrl(clip.thumbnail_path)}
                          alt={clip.prompt}
                          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                        />
                        <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-transparent to-transparent" />
                        <button
                          type="button"
                          onClick={(e) => handleDeleteClip(clip.id, e)}
                          title="Delete Clip"
                          className="absolute top-2 right-2 p-1.5 rounded-lg bg-black/70 text-zinc-400 hover:text-rose-400 opacity-0 group-hover:opacity-100 transition-opacity"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    )}
                    <div className="p-3 space-y-1.5">
                      <p className="text-xs font-semibold text-zinc-200 line-clamp-1">{clip.prompt}</p>
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono text-zinc-400">
                        <span className="px-1.5 py-0.5 rounded bg-white/[0.05]">{clip.mode_tag || clip.style}</span>
                        <span className="px-1.5 py-0.5 rounded bg-[#66fcf1]/10 text-[#66fcf1]">{clip.aspect_ratio}</span>
                        {clip.has_voiceover && (
                          <span className="px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300">VO</span>
                        )}
                        {clip.duration && <span>{clip.duration}s</span>}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
