"use client";

import { apiFetch } from "@/lib/api";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import { Play, Square, CheckCircle2, Loader2, Settings, Zap, Ghost, Rocket, Landmark, ShoppingBag, Sparkles, AlertTriangle } from "lucide-react";
import { TabSelect } from "@/components/TabSelect";
import { ToggleSwitch } from "@/components/ToggleSwitch";
import { useConfig } from "@/context/ConfigContext";
import type { StudioConfig } from "@/lib/config";
import { API_BASE_URL, WS_BASE_URL, getMediaUrl } from "@/lib/api";
import { Download } from "lucide-react";

const PIPELINE_STEPS = [
  "Deep Research",
  "Fact Check Research",
  "Revise Research",
  "Podcast Script",
  "Generate Thumbnail",
  "Analyze Tone",
  "Audio (TTS)",
  "Generate Timed Images",
  "Video Generation",
  "Add Background Music",
  "Create Final Video",
  "Generate SEO Metadata",
  "Generate Timestamps",
  "Generate Snippets"
];

export default function CreatorStudio() {
  const { config, status } = useConfig();
  if (status === "loading") {
    return <div role="status" className="p-8 text-zinc-400">Loading saved Studio settings…</div>;
  }
  return <CreatorStudioForm initialConfig={config} />;
}

function normalizeAspectRatio(raw?: string | null): string {
  if (!raw) return "16:9";
  if (raw.startsWith("9:16")) return "9:16";
  if (raw.startsWith("1:1")) return "1:1";
  return "16:9";
}

function CreatorStudioForm({ initialConfig }: { initialConfig: StudioConfig }) {
  const [topic, setTopic] = useState("");
  const [startStep, setStartStep] = useState(PIPELINE_STEPS[0]);
  const [quickPreset, setQuickPreset] = useState("Custom");
  
  const [contentStyle, setContentStyle] = useState(initialConfig.CONTENT_STYLE ?? "Documentary");
  const [style, setStyle] = useState("Cinematic Documentary");
  const [audioEngine, setAudioEngine] = useState(
    initialConfig.AUDIO_ENGINE === "Gemini API" || initialConfig.AUDIO_ENGINE === "WaveSpeed AI"
      ? initialConfig.AUDIO_ENGINE
      : "Studio Neural HD (Human $0)"
  );
  const [videoEngine, setVideoEngine] = useState(initialConfig.VIDEO_ENGINE ?? "WaveSpeed AI");
  const [imageEngine, setImageEngine] = useState(
    initialConfig.IMAGE_ENGINE && ["Local GPU (DreamShaper $0)", "Gemini Image", "fal.ai (FLUX Schnell)", "WaveSpeed AI"].includes(initialConfig.IMAGE_ENGINE)
      ? initialConfig.IMAGE_ENGINE
      : "Local GPU (DreamShaper $0)"
  );
  const [voice, setVoice] = useState("andrew");
  const [elevenVoice, setElevenVoice] = useState("Brian");
  const [aspectRatio, setAspectRatio] = useState(normalizeAspectRatio(initialConfig.VIDEO_ASPECT_RATIO));
  const [bgMode, setBgMode] = useState(
    initialConfig.BG_MODE === "AI Video"
      ? "AI Video"
      : initialConfig.BG_MODE === "Stock Media (Videos + Photos)"
        ? "Stock Media (Videos + Photos)"
        : "AI Images (Cinematic Storyboard)"
  );
  const [scriptLength, setScriptLength] = useState(initialConfig.SCRIPT_LENGTH ?? "Micro (< 1 minute)");
  const [language, setLanguage] = useState("English");
  const [cutPace, setCutPace] = useState("Fast Viral (5s)");
  const [captionAccent, setCaptionAccent] = useState("Cyan");
  const [engineAlertModal, setEngineAlertModal] = useState<{ title: string; detail: string } | null>(null);
  
  const [imageCount] = useState(initialConfig.IMAGE_COUNT ?? 8);
  const [videoCount] = useState(initialConfig.VIDEO_CLIP_COUNT ?? 1);
  
  const [omnichannel, setOmnichannel] = useState(false);
  const [bgMusic, setBgMusic] = useState(initialConfig.ADD_MUSIC ?? true);
  const [autoCaptions, setAutoCaptions] = useState(initialConfig.CAPTION_ENABLED ?? true);
  const [factCheck] = useState(initialConfig.FACT_CHECK ?? false);
  const [genThumbnail] = useState(initialConfig.GENERATE_THUMBNAIL ?? false);
  const [genSeo, setGenSeo] = useState(initialConfig.GENERATE_METADATA ?? false);
  const [genTimestamps] = useState(initialConfig.GENERATE_TIMESTAMPS ?? false);
  const [genSnippets] = useState(initialConfig.GENERATE_SNIPPETS ?? false);

  const [status, setStatus] = useState("idle");
  const [jobId, setJobId] = useState("");
  const [progress, setProgress] = useState(0);
  const [currentStep, setCurrentStep] = useState("Waiting to start...");
  const [logs, setLogs] = useState<string[]>([]);
  const [finalVideo, setFinalVideo] = useState("");
  const logsEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [logs]);

  const handlePreset = (preset: string) => {
    setQuickPreset(preset);
    
    // Reset to defaults first for consistent behavior
    setContentStyle("Podcast");
    setStyle("Cinematic Documentary");
    setVoice("Kore");
    setAspectRatio("16:9");
    setOmnichannel(false);
    setBgMusic(true);
    setAutoCaptions(true);
    setGenSeo(false);

    if (preset === "Tech News Short") {
      setContentStyle("Tech News Short");
      setStyle("Cinematic Documentary");
      setAudioEngine("Studio Neural HD (Human $0)");
      setVoice("andrew");
      setAspectRatio("9:16");
      setBgMode("AI Images (Cinematic Storyboard)");
      setImageEngine("Local GPU (DreamShaper $0)");
      setScriptLength("Micro (< 1 minute)");
      setOmnichannel(true);
      setGenSeo(true);
    } else if (preset === "Scary Story") {
      setContentStyle("Scary Story");
      setStyle("Dark Thriller / Noir");
      setAudioEngine("Studio Neural HD (Human $0)");
      setVoice("brian");
      setAspectRatio("9:16");
      setBgMode("AI Images (Cinematic Storyboard)");
      setImageEngine("Local GPU (DreamShaper $0)");
      setScriptLength("Micro (< 1 minute)");
      setCaptionAccent("White");
      setBgMusic(true);
    } else if (preset === "Motivation / Hustle") {
      setContentStyle("Motivation / Hustle");
      setStyle("Cinematic Documentary");
      setAudioEngine("Studio Neural HD (Human $0)");
      setVoice("brian");
      setAspectRatio("9:16");
      setBgMode("AI Images (Cinematic Storyboard)");
      setImageEngine("Local GPU (DreamShaper $0)");
      setScriptLength("Micro (< 1 minute)");
      setCaptionAccent("Gold");
      setBgMusic(true);
      setAutoCaptions(true);
      setOmnichannel(true);
    } else if (preset === "Historical Deep Dive") {
      setContentStyle("Historical Deep Dive");
      setStyle("Cinematic Documentary");
      setAudioEngine("Studio Neural HD (Human $0)");
      setVoice("ryan");
      setAspectRatio("16:9");
      setBgMode("AI Images (Cinematic Storyboard)");
      setImageEngine("Local GPU (DreamShaper $0)");
      setScriptLength("Short (~2 minutes)");
      setGenSeo(true);
    } else if (preset === "Product Promo") {
      setContentStyle("Product Promo");
      setStyle("Apple Keynote Minimal");
      setAudioEngine("Studio Neural HD (Human $0)");
      setVoice("ava");
      setAspectRatio("9:16");
      setBgMode("AI Images (Cinematic Storyboard)");
      setImageEngine("Local GPU (DreamShaper $0)");
      setScriptLength("Micro (< 1 minute)");
      setCaptionAccent("Cyan");
      setOmnichannel(true);
    }
  };

  const hasAiVideoConfigured = Boolean(
    (videoEngine === "WaveSpeed AI" && (initialConfig.WAVESPEED_API_KEY || initialConfig.WAVESPEED_AI_KEY || initialConfig.FAL_API_KEY)) ||
    (videoEngine === "Vertex AI (Veo)" && initialConfig.GEMINI_API_KEY)
  );
  const hasAiImageConfigured = Boolean(
    imageEngine === "Local GPU (DreamShaper $0)" ||
    (imageEngine === "Gemini Image" && initialConfig.GEMINI_API_KEY) ||
    (imageEngine === "WaveSpeed AI" && (initialConfig.WAVESPEED_API_KEY || initialConfig.WAVESPEED_AI_KEY)) ||
    (imageEngine === "fal.ai (FLUX Schnell)" && initialConfig.FAL_API_KEY)
  );

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (bgMode === "AI Video" && !hasAiVideoConfigured) {
      setEngineAlertModal({
        title: "No AI Video Engine Configured",
        detail: `You selected AI Video (${videoEngine}), but no AI video API key is configured yet. Add a key in Settings or switch to Stock Media (Videos + Photos).`,
      });
      return;
    }
    if (bgMode === "AI Images (Cinematic Storyboard)" && !hasAiImageConfigured) {
      setEngineAlertModal({
        title: "No AI Image Engine Configured",
        detail: `You selected AI Images (${imageEngine}), but that image provider key is not configured yet. Add a key in Settings or switch to Stock Media (Videos + Photos).`,
      });
      return;
    }
    setStatus("starting");
    setLogs(["Initializing Next-Gen Pipeline..."]);
    
    try {
      const payload = {
        topic, start_point: startStep, content_style: contentStyle, quick_preset: quickPreset,
        style, voice: audioEngine !== "WaveSpeed AI" ? voice : elevenVoice, 
        audio_engine: audioEngine, video_engine: videoEngine, image_engine: imageEngine,
        aspect_ratio: aspectRatio, bg_mode: bgMode,
        image_count: imageCount, video_count: videoCount,
        omnichannel, bg_music: bgMusic, auto_captions: autoCaptions,
        fact_check: factCheck, generate_thumbnail: genThumbnail,
        generate_seo: genSeo, generate_timestamps: genTimestamps,
        generate_snippets: genSnippets, script_length: scriptLength,
        language, cut_pace: cutPace, caption_accent: captionAccent
      };

      const res = await apiFetch(`${API_BASE_URL}/api/generate/quick`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      setJobId(data.job_id);
      setStatus("running");
    } catch {
      setStatus("error");
      setLogs(prev => [...prev, "Failed to connect to API."]);
    }
  };

  const handleCancel = async () => {
    if (jobId) {
      await apiFetch(`${API_BASE_URL}/api/generate/cancel/${jobId}`, { method: "POST" });
    }
    setStatus("idle");
    setLogs(prev => [...prev, "Job cancelled by user."]);
  };

  useEffect(() => {
    let ws: WebSocket;
    
    if (status === "running" && jobId) {
      ws = new WebSocket(`${WS_BASE_URL}/api/generate/ws/${jobId}`);
      
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          
          if (msg.type === "full_state") {
            const data = msg.data;
            if (typeof data.progress === "number") setProgress(data.progress <= 1.0 ? data.progress * 100 : data.progress);
            if (data.step) setCurrentStep(data.step);
            if (data.logs) setLogs(data.logs);
          } else if (msg.type === "update") {
            const data = msg.data;
            if (data.status === "completed") {
              setStatus("completed");
              setFinalVideo(data.result || "");
              ws.close();
            } else if (data.status === "failed") {
              setStatus("error");
              ws.close();
            }
            if (typeof data.progress === "number") setProgress(data.progress <= 1.0 ? data.progress * 100 : data.progress);
            if (data.step) setCurrentStep(data.step);
          } else if (msg.type === "log") {
            setLogs(prev => [...prev, msg.data]);
          }
        } catch (e) {
          console.error("Failed to parse websocket message", e);
        }
      };

      ws.onerror = (error) => {
        console.error("WebSocket error", error);
      };
    }
    
    return () => {
      if (ws) ws.close();
    };
  }, [status, jobId]);

  return (
    <div className="max-w-7xl mx-auto space-y-6 animate-in fade-in duration-500">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-white/[0.07]">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold uppercase tracking-widest mb-2">
            <Sparkles className="h-3 w-3" /> Autonomous Pipeline
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">Quick Creator</h1>
          <p className="text-zinc-400 text-sm mt-1">Configure and launch high-retention video generation.</p>
        </div>
        <div className="flex items-center gap-2 font-mono text-[11px] text-zinc-400">
          <span className="px-2.5 py-1 rounded-lg bg-white/[0.04] border border-white/[0.08]">{contentStyle}</span>
          <span className="px-2.5 py-1 rounded-lg bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/25">{aspectRatio}</span>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <div className="xl:col-span-6 space-y-5">
          <form onSubmit={handleGenerate} className="space-y-6">
            
            <div className="glass-card p-6 space-y-6">
              <h3 className="text-xs font-bold text-white tracking-widest uppercase border-b border-white/10 pb-3 mb-4">Core Setup</h3>
              
              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Quick Presets</label>
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
                    {[
                      { id: "Custom", icon: Settings },
                      { id: "Tech News Short", icon: Zap },
                      { id: "Scary Story", icon: Ghost },
                      { id: "Motivation / Hustle", icon: Rocket },
                      { id: "Historical Deep Dive", icon: Landmark },
                      { id: "Product Promo", icon: ShoppingBag },
                    ].map(preset => (
                      <button
                        key={preset.id}
                        type="button"
                        onClick={() => handlePreset(preset.id)}
                        className={`flex flex-col items-center justify-center gap-2 px-3 py-3.5 rounded-xl border transition-all ${
                          quickPreset === preset.id 
                            ? "bg-[#66fcf1]/10 border-[#66fcf1] text-[#66fcf1]" 
                            : "bg-black/50 border-white/5 text-zinc-400 hover:bg-white/5 hover:text-white"
                        }`}
                      >
                        <preset.icon className="h-5 w-5 shrink-0" />
                        <span className="text-[10px] font-bold uppercase tracking-wider text-center leading-tight">{preset.id}</span>
                      </button>
                    ))}
                  </div>
                </div>
                <div>
                  <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Start From Step</label>
                  <div className="relative">
                    <select value={startStep} onChange={e => setStartStep(e.target.value)} className="modern-select">
                      {PIPELINE_STEPS.map(step => <option key={step} value={step} className="bg-black">{step}</option>)}
                    </select>
                  </div>
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Video Topic</label>
                <input type="text" placeholder="e.g. History of Rome" value={topic} onChange={(e) => setTopic(e.target.value)} required disabled={status === "running"} className="modern-input" />
              </div>
            </div>

            <div className="glass-card p-6 space-y-5">
              <h3 className="text-xs font-bold text-white tracking-widest uppercase border-b border-white/10 pb-3 mb-2">Style & Persona</h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">Content Style</label>
                  <select value={contentStyle} onChange={e => setContentStyle(e.target.value)} className="modern-select">
                    {[
                      "Tech News Short",
                      "Scary Story",
                      "Motivation / Hustle",
                      "Historical Deep Dive",
                      "Product Promo",
                      "Podcast",
                      "Documentary",
                      "Story",
                      "Viral Video",
                      "Explainer",
                      "Product Ad",
                    ].map(s => <option key={s} value={s} className="bg-black">{s}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">Visual Style</label>
                  <select value={style} onChange={e => setStyle(e.target.value)} className="modern-select">
                    {["Cinematic Documentary", "Apple Keynote Minimal", "TikTok Viral", "Sci-Fi / Futuristic", "Cyberpunk / Neon", "Dark Thriller / Noir"].map(s => <option key={s} value={s} className="bg-black">{s}</option>)}
                  </select>
                </div>
              </div>

              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">Audio Engine</label>
                  <TabSelect
                    options={["Studio Neural HD (Human $0)", "Gemini API", "WaveSpeed AI"]}
                    value={audioEngine}
                    onChange={(eng) => {
                      setAudioEngine(eng);
                      if (eng === "Studio Neural HD (Human $0)") setVoice("andrew");
                      else if (eng === "Gemini API") setVoice("Charon");
                    }}
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">
                      {audioEngine === "Studio Neural HD (Human $0)" ? "Human Voice (Neural HD)" : "Voice Persona"}
                    </label>
                    {audioEngine === "Studio Neural HD (Human $0)" ? (
                      <select value={voice} onChange={e => setVoice(e.target.value)} className="modern-select">
                        <option value="andrew" className="bg-black">Andrew — Warm Creator Male</option>
                        <option value="brian" className="bg-black">Brian — Deep Cinematic Male</option>
                        <option value="ava" className="bg-black">Ava — Expressive Female</option>
                        <option value="emma" className="bg-black">Emma — Storytelling Female</option>
                        <option value="ryan" className="bg-black">Ryan — British Documentary</option>
                      </select>
                    ) : audioEngine === "Gemini API" ? (
                      <TabSelect options={["Charon", "Kore", "Fenrir", "Aoede", "Puck"]} value={voice} onChange={setVoice} />
                    ) : (
                      <input type="text" value={elevenVoice} onChange={e => setElevenVoice(e.target.value)} placeholder="e.g. Brian, Bella, or ID" className="modern-input" />
                    )}
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">Narration Language</label>
                    <select value={language} onChange={e => setLanguage(e.target.value)} className="modern-select">
                      {["English", "Urdu", "Arabic", "Spanish", "Hindi", "French", "German"].map(l => <option key={l} value={l} className="bg-black">{l}</option>)}
                    </select>
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">B-Roll Cut Pacing</label>
                  <select value={cutPace} onChange={e => setCutPace(e.target.value)} className="modern-select">
                    {["Fast Viral (5s)", "Balanced (9s)", "Cinematic Slow (15s)"].map(p => <option key={p} value={p} className="bg-black">{p}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">Caption Highlight</label>
                  <TabSelect options={["Cyan", "Gold", "Emerald", "White"]} value={captionAccent} onChange={setCaptionAccent} />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">Aspect Ratio</label>
                  <TabSelect options={["16:9", "9:16", "1:1"]} value={aspectRatio} onChange={setAspectRatio} />
                </div>
                {bgMode === "AI Video" && (
                  <div>
                    <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">AI Video Engine</label>
                    <select value={videoEngine} onChange={e => setVideoEngine(e.target.value)} className="modern-select">
                      {["WaveSpeed AI", "Vertex AI (Veo)"].map(s => <option key={s} value={s} className="bg-black">{s}</option>)}
                    </select>
                  </div>
                )}
                {bgMode === "AI Images (Cinematic Storyboard)" && (
                  <div>
                    <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">AI Image Engine</label>
                    <select value={imageEngine} onChange={e => setImageEngine(e.target.value)} className="modern-select">
                      {["Local GPU (DreamShaper $0)", "Gemini Image", "fal.ai (FLUX Schnell)", "WaveSpeed AI"].map(s => <option key={s} value={s} className="bg-black">{s}</option>)}
                    </select>
                  </div>
                )}
              </div>

              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">Visual Generation Mode</label>
                  <TabSelect options={["AI Images (Cinematic Storyboard)", "Stock Media (Videos + Photos)", "AI Video"]} value={bgMode} onChange={setBgMode} />
                </div>
                <div>
                  <label className="block text-xs font-bold text-zinc-400 mb-2 uppercase tracking-wider">Video Length</label>
                  <select value={scriptLength} onChange={e => setScriptLength(e.target.value)} className="modern-select">
                    {["Micro (< 1 minute)", "Short (~2 minutes)", "Medium (~5 minutes)", "Long (~10 minutes)"].map(s => <option key={s} value={s} className="bg-black">{s}</option>)}
                  </select>
                </div>
              </div>
            </div>

            <div className="glass-card p-6">
              <h3 className="text-xs font-bold text-white tracking-widest uppercase border-b border-white/10 pb-3 mb-6">Advanced Options</h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-y-5 gap-x-4">
                <ToggleSwitch checked={omnichannel} onChange={setOmnichannel} label="Omnichannel" />
                <ToggleSwitch checked={bgMusic} onChange={setBgMusic} label="Background Music" />
                <ToggleSwitch checked={autoCaptions} onChange={setAutoCaptions} label="Auto Captions" />
                <ToggleSwitch checked={genSeo} onChange={setGenSeo} label="SEO Metadata" />
              </div>
            </div>

            <div className="pt-2">
              {status === "running" || status === "starting" ? (
                <button type="button" onClick={handleCancel} className="w-full py-3.5 bg-rose-500/10 border border-rose-500/30 text-rose-400 font-bold rounded-xl hover:bg-rose-500/20 transition-all flex items-center justify-center gap-2">
                  <Square className="h-4 w-4 fill-current" /> Abort Generation
                </button>
              ) : (
                <button type="submit" className="btn-primary">
                  <Play className="h-4 w-4 fill-current" /> Generate Video
                </button>
              )}
            </div>
          </form>
        </div>

        <div className="xl:col-span-6 space-y-6">
          <div className="glass-card p-5 min-h-[520px] flex flex-col justify-between">
            <div className="flex items-center justify-between pb-3 mb-3 border-b border-white/[0.06] text-[11px]">
              <div className="flex items-center gap-2">
                <span className={`h-2 w-2 rounded-full ${status === "running" ? "bg-[#66fcf1] animate-pulse" : status === "completed" ? "bg-emerald-400" : "bg-zinc-600"}`} />
                <span className="font-bold text-zinc-300 uppercase tracking-wider">Studio Monitor</span>
              </div>
              <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] text-zinc-400">
                <span className="px-2 py-0.5 rounded bg-white/[0.05] border border-white/[0.07]">
                  {bgMode === "AI Video" ? `AI Video • ${videoEngine}` : bgMode === "AI Images (Cinematic Storyboard)" ? `AI Images • ${imageEngine}` : "Stock Media • Pixabay HD"}
                </span>
                <span className="px-2 py-0.5 rounded bg-white/[0.05] border border-white/[0.07]">{audioEngine}</span>
                <span className="px-2 py-0.5 rounded bg-white/[0.05] border border-white/[0.07]">
                  Job: {jobId ? `${jobId.slice(0, 8)}` : "Idle"}
                </span>
              </div>
            </div>

            {status === "idle" && (
              <div className="flex-1 rounded-xl bg-[#05070b] border border-white/[0.06] flex items-center justify-center relative overflow-hidden min-h-[420px]">
                <div className="pointer-events-none absolute top-4 left-4 w-5 h-5 border-t-2 border-l-2 border-white/15 rounded-tl-sm" />
                <div className="pointer-events-none absolute top-4 right-4 w-5 h-5 border-t-2 border-r-2 border-white/15 rounded-tr-sm" />
                <div className="pointer-events-none absolute bottom-4 left-4 w-5 h-5 border-b-2 border-l-2 border-white/15 rounded-bl-sm" />
                <div className="pointer-events-none absolute bottom-4 right-4 w-5 h-5 border-b-2 border-r-2 border-white/15 rounded-br-sm" />
                <div className="text-center space-y-3 px-6 max-w-sm">
                  <div className="mx-auto h-12 w-12 rounded-2xl bg-white/[0.04] border border-white/[0.08] flex items-center justify-center text-[#66fcf1]/75">
                    <Play className="h-5 w-5" />
                  </div>
                  <p className="text-sm font-bold text-zinc-200 tracking-wide">Pipeline Ready</p>
                  <p className="text-xs text-zinc-500 leading-relaxed">
                    Choose a preset, enter your topic, and launch. Live stage telemetry and the final master MP4 will appear right here.
                  </p>
                </div>
              </div>
            )}

            {(status === "starting" || status === "running") && (
              <div className="my-auto space-y-6 py-8">
                <div className="flex items-center gap-4">
                  <Loader2 className="h-7 w-7 text-white animate-spin" />
                  <div>
                    <h3 className="text-white font-bold text-base">{currentStep}</h3>
                    <p className="text-xs text-zinc-400 font-medium">Processing background task...</p>
                  </div>
                </div>

                <div className="space-y-2">
                  <div className="flex justify-between text-xs font-bold tracking-wider uppercase">
                    <span className="text-zinc-500">Progress</span>
                    <span className="text-white">{Math.round(progress)}%</span>
                  </div>
                  <div className="h-2 w-full bg-black rounded-full overflow-hidden border border-white/10">
                    <div className="h-full bg-white transition-all duration-300" style={{ width: `${progress}%` }} />
                  </div>
                </div>

                <div className="mt-4 bg-black border border-white/10 rounded-xl p-4 h-48 overflow-y-auto font-mono text-xs text-zinc-400 space-y-1.5 shadow-inner">
                  {logs.length === 0 ? <div className="text-zinc-600 italic">Waiting for logs...</div> : logs.map((log, idx) => <div key={idx} className="break-words leading-relaxed">{log}</div>)}
                  <div ref={logsEndRef} />
                </div>
              </div>
            )}

            {status === "error" && (
              <div className="my-auto space-y-4 py-8 text-center">
                <p className="text-sm font-bold text-rose-400">Pipeline Stopped With Error</p>
                <div className="bg-black border border-rose-500/20 rounded-xl p-4 max-h-52 overflow-y-auto font-mono text-xs text-rose-300 text-left space-y-1">
                  {logs.slice(-8).map((log, idx) => <div key={idx} className="break-words">{log}</div>)}
                </div>
              </div>
            )}

            {status === "completed" && (
              <div className="my-auto space-y-4 py-4 text-center">
                <CheckCircle2 className="h-10 w-10 text-emerald-400 mx-auto" />
                <h3 className="text-xl font-bold text-white">Video Generated Successfully!</h3>
                {finalVideo && (
                  <div className="space-y-4 max-w-xl mx-auto">
                    <div className="aspect-video bg-black rounded-xl overflow-hidden border border-white/15">
                      <video src={getMediaUrl(finalVideo)} controls autoPlay className="w-full h-full object-contain" />
                    </div>
                    <a
                      href={getMediaUrl(finalVideo)}
                      download
                      className="inline-flex items-center gap-2 px-6 py-3 bg-emerald-500 hover:bg-emerald-400 text-black font-bold rounded-xl text-xs transition-all"
                    >
                      <Download className="h-4 w-4" /> Download Master Video
                    </a>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Strict AI Visual Engine Configuration Alert Modal */}
      {engineAlertModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4 animate-in fade-in"
          onClick={() => setEngineAlertModal(null)}
        >
          <div
            className="max-w-md w-full bg-[#111113] border border-amber-500/30 rounded-2xl p-6 space-y-4 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start gap-3">
              <div className="p-2.5 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-400 shrink-0">
                <AlertTriangle className="h-5 w-5" />
              </div>
              <div className="space-y-1">
                <h3 className="text-base font-bold text-white">{engineAlertModal.title}</h3>
                <p className="text-xs text-zinc-400 leading-relaxed">{engineAlertModal.detail}</p>
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setEngineAlertModal(null)}
                className="px-3.5 py-2 rounded-lg text-xs font-semibold text-zinc-400 hover:text-white bg-white/5 hover:bg-white/10 transition-colors"
              >
                Cancel
              </button>
              <Link
                href="/settings"
                className="px-3.5 py-2 rounded-lg text-xs font-semibold text-zinc-200 hover:text-white bg-white/10 hover:bg-white/15 border border-white/10 transition-colors"
              >
                Open Settings
              </Link>
              <button
                type="button"
                onClick={() => {
                  setBgMode("Stock Media (Videos + Photos)");
                  setEngineAlertModal(null);
                }}
                className="px-4 py-2 rounded-lg text-xs font-bold bg-[#66fcf1] hover:bg-[#45f3e5] text-black transition-colors"
              >
                Use Stock Media
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}