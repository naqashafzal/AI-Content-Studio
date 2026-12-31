"use client";

import { useState, useEffect, useRef, useCallback, type ReactNode } from "react";
import Link from "next/link";
import {
  Play, Pause, Square, CheckCircle2, Loader2, Film, Download, Sparkles, PenLine, Smartphone, Monitor,
  Upload, Trash2, Mic, Captions, ShoppingBag, Zap, Ghost, Podcast, BookOpen, Info, TriangleAlert,
  ChevronDown, Clapperboard, RotateCcw,
} from "lucide-react";
import { ToggleSwitch } from "@/components/ToggleSwitch";
import { useConfig } from "@/context/ConfigContext";
import type { StudioConfig } from "@/lib/config";
import { apiFetch, API_BASE_URL, WS_BASE_URL, getMediaUrl } from "@/lib/api";

const PIPELINE_STEPS = [
  "Deep Research", "Fact Check Research", "Revise Research", "Podcast Script", "Generate Thumbnail",
  "Analyze Tone", "Audio (TTS)", "Generate Timed Images", "Video Generation", "Add Background Music",
  "Create Final Video", "Generate SEO Metadata", "Generate Timestamps", "Generate Snippets",
];

const TEMPLATES = [
  { id: "Product Promo", icon: ShoppingBag, hint: "Sell a product or website",
    set: { contentStyle: "Product Ad", style: "TikTok Viral", aspect: "9:16", length: "Micro (< 1 minute)", voice: "Puck", music: "Upbeat" } },
  { id: "Explainer", icon: BookOpen, hint: "Teach or explain something",
    set: { contentStyle: "Documentary", style: "Cinematic Documentary", aspect: "16:9", length: "Short (~2 minutes)", voice: "Kore", music: "Calm" } },
  { id: "Viral Short", icon: Zap, hint: "Fast and punchy for Reels",
    set: { contentStyle: "Viral Video", style: "TikTok Viral", aspect: "9:16", length: "Micro (< 1 minute)", voice: "Fenrir", music: "Upbeat" } },
  { id: "Story", icon: Ghost, hint: "Tell a story",
    set: { contentStyle: "Story", style: "Cinematic Documentary", aspect: "9:16", length: "Short (~2 minutes)", voice: "Charon", music: "Calm" } },
  { id: "Podcast", icon: Podcast, hint: "Two hosts talking",
    set: { contentStyle: "Podcast", style: "Cinematic Documentary", aspect: "16:9", length: "Medium (~5 minutes)", voice: "Kore", music: "Calm" } },
] as const;

const CONTENT_STYLES = [
  { id: "Product Ad", label: "Promotional", hint: "Hook, problem, solution, call to action" },
  { id: "Viral Video", label: "Viral", hint: "Fast, punchy, made for Reels and Shorts" },
  { id: "Documentary", label: "Explainer", hint: "Calm, clear and informative" },
  { id: "Story", label: "Story", hint: "A narrative with a beginning and an end" },
  { id: "Podcast", label: "Podcast", hint: "Two voices: Alex and Maya" },
];

const LENGTHS = [
  { id: "Micro (< 1 minute)", label: "Under 1 min" },
  { id: "Short (~2 minutes)", label: "About 2 min" },
  { id: "Medium (~5 minutes)", label: "About 5 min" },
  { id: "Long (~10 minutes)", label: "About 10 min" },
];

const FORMATS = [
  { id: "9:16", label: "Vertical 9:16", hint: "Reels, Shorts, TikTok", icon: Smartphone },
  { id: "16:9", label: "Wide 16:9", hint: "YouTube, websites", icon: Monitor },
  { id: "1:1", label: "Square 1:1", hint: "Instagram, Facebook feed", icon: Square },
];

const VOICES = [
  { id: "Kore", label: "Kore", hint: "Woman, clear and friendly" },
  { id: "Aoede", label: "Aoede", hint: "Woman, warm" },
  { id: "Puck", label: "Puck", hint: "Man, energetic" },
  { id: "Charon", label: "Charon", hint: "Man, deep and calm" },
  { id: "Fenrir", label: "Fenrir", hint: "Man, strong" },
];

const MUSIC_VOLUMES = [
  { id: -24, label: "Soft" },
  { id: -18, label: "Medium" },
  { id: -12, label: "Strong" },
];

const DESCRIPTION_PLACEHOLDER = `What is it? Querynza.com is an AI chatbot for websites.
Who is it for? Online stores, clinics, publishers, SaaS teams.
Key benefits:
- Answers visitors 24/7 from your own pages, with sources
- Shows products, opens booking forms, captures leads
- Install with one script tag on any website
Offer: Start free.
Call to action: Create your assistant free at querynza.com`;

const SCRIPT_PLACEHOLDER = `Write exactly what the voice should say.

Your website visitors have questions. When they cannot find the answer, they leave.
Meet Querynza, the AI answer engine for your website...

For two voices, start each line with Alex: or Maya:`;

type MusicTrack = { name: string; path: string; size: number; builtin: boolean };
type MediaItem = { name: string; path: string; size: number; kind: "image" | "video" };

const VISUALS = [
  { id: "Simple Background (Free)", title: "Colour background", hint: "Moving gradient in your brand colours", badge: "free" },
  { id: "Website Recording", title: "Website recording", hint: "Your web pages scrolling on screen. Great for promos", badge: "free" },
  { id: "My Images & Clips", title: "My pictures & clips", hint: "Your own screenshots, photos and videos", badge: "free" },
  { id: "Free Photos (Openverse)", title: "Free stock photos", hint: "Professional photos matching each sentence", badge: "free" },
  { id: "Stock Video (Free)", title: "Stock video clips", hint: "Free footage, no key needed. Moving photos fill any gaps", badge: "free" },
  { id: "AI Illustrations (Free)", title: "AI illustrations", hint: "Animated explainer: checked pictures and real photos that follow the voice, with moving numbers and comparisons", badge: "free" },
  { id: "3D Cartoon (Free)", title: "3D cartoon animation", hint: "Characters that move and talk, drawn on this server. No AI picture limit", badge: "free" },
  { id: "2D Cartoon (Free)", title: "2D cartoon animation", hint: "The same moving, talking characters drawn flat with dark outlines, like a classic cartoon", badge: "free" },
  { id: "AI Pictures (Gemini)", title: "AI pictures", hint: "Drawn by Gemini. Needs Gemini billing, else free photos are used", badge: "paid" },
  { id: "AI Video", title: "AI video clips", hint: "Generated by WaveSpeed or Veo", badge: "paid" },
] as const;

function findDomains(...texts: string[]): string[] {
  const found: string[] = [];
  const re = /(https?:\/\/[^\s,)]+|\b(?:[a-z0-9-]+\.)+(?:com|net|org|io|ai|co|app|dev|in|uk|de|pk|me|xyz|tech|store|shop)\b(?:\/[^\s,)]*)?)/gi;
  for (const text of texts) {
    for (const m of text.matchAll(re)) {
      const url = m[1].replace(/\.$/, "").toLowerCase();
      if (!found.includes(url)) found.push(url);
    }
  }
  return found.slice(0, 4);
}
type DraftState = { title: string; description: string; script: string; scriptMode: "ai" | "own" };
const DRAFT_KEY = "studio-draft-v1";

function loadDraft(): DraftState | null {
  try {
    const raw = window.localStorage.getItem(DRAFT_KEY);
    return raw ? (JSON.parse(raw) as DraftState) : null;
  } catch {
    return null;
  }
}

function saveDraft(draft: DraftState) {
  try {
    window.localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
  } catch {
    // Private mode or blocked storage: the draft just is not remembered.
  }
}

export default function CreatorStudio() {
  const { config, status } = useConfig();
  if (status === "loading") {
    return <div role="status" className="p-8 text-zinc-400">Loading saved Studio settings…</div>;
  }
  return <CreatorStudioForm initialConfig={config} />;
}

function StepCard({ n, title, hint, children }: { n: number; title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="glass-card p-5 md:p-6 space-y-5">
      <div className="flex items-start gap-3">
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#66fcf1]/15 text-[#66fcf1] text-sm font-extrabold border border-[#66fcf1]/30">{n}</span>
        <div>
          <h2 className="text-base font-bold text-white leading-7">{title}</h2>
          {hint && <p className="text-xs text-zinc-400 mt-0.5">{hint}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

function Badge({ kind }: { kind: "free" | "paid" | "limit" }) {
  const styles = {
    free: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    paid: "bg-amber-500/15 text-amber-300 border-amber-500/30",
    limit: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  }[kind];
  const text = { free: "Free", paid: "Paid", limit: "Free tier" }[kind];
  return <span className={`ml-auto shrink-0 rounded-md border px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider ${styles}`}>{text}</span>;
}

function ChoiceCard({ selected, onClick, title, hint, badge, icon, disabled }: {
  selected: boolean; onClick: () => void; title: string; hint?: string; badge?: ReactNode; icon?: ReactNode; disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={selected}
      className={`w-full text-left rounded-xl border p-3 transition-all disabled:opacity-50 ${
        selected ? "border-[#66fcf1] bg-[#66fcf1]/10 shadow-[0_0_0_1px_#66fcf1]" : "border-white/10 bg-black/40 hover:border-white/25 hover:bg-white/5"
      }`}
    >
      <div className="flex items-center gap-2">
        {icon}
        <span className={`text-sm font-bold ${selected ? "text-white" : "text-zinc-200"}`}>{title}</span>
        {badge}
      </div>
      {hint && <p className="mt-1 text-xs text-zinc-400 leading-snug">{hint}</p>}
    </button>
  );
}

function Field({ label, hint, htmlFor, children }: { label: string; hint?: ReactNode; htmlFor?: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-xs font-bold text-zinc-300 uppercase tracking-wider">{label}</label>
      {children}
      {hint && <div className="text-xs text-zinc-500 leading-snug">{hint}</div>}
    </div>
  );
}

function CreatorStudioForm({ initialConfig }: { initialConfig: StudioConfig }) {
  // The form only mounts in the browser (after settings load), so the saved draft can be read directly.
  const [draft] = useState<DraftState | null>(loadDraft);
  // 1. Idea
  const [template, setTemplate] = useState("");
  const [title, setTitle] = useState(draft?.title ?? "");
  const [description, setDescription] = useState(draft?.description ?? "");
  // 2. Script
  const [scriptMode, setScriptMode] = useState<"ai" | "own">(draft?.scriptMode === "own" ? "own" : "ai");
  const [customScript, setCustomScript] = useState(draft?.script ?? "");
  const [contentStyle, setContentStyle] = useState(initialConfig.CONTENT_STYLE && initialConfig.CONTENT_STYLE !== "Podcast" ? initialConfig.CONTENT_STYLE : "Product Ad");
  const [scriptLength, setScriptLength] = useState("Micro (< 1 minute)");
  const [twoVoices, setTwoVoices] = useState(false);
  // 3. Look
  const [aspectRatio, setAspectRatio] = useState("9:16");
  const [bgMode, setBgMode] = useState(
    initialConfig.BG_MODE === "AI Video" ? "Simple Background (Free)"
      : initialConfig.BG_MODE === "Stock Video (Pixabay)" ? "Stock Video (Free)"
      : (initialConfig.BG_MODE ?? "Simple Background (Free)"));
  const [videoEngine, setVideoEngine] = useState(initialConfig.VIDEO_ENGINE ?? "WaveSpeed AI");
  const [autoCaptions, setAutoCaptions] = useState(true);
  const [websiteUrls, setWebsiteUrls] = useState("");
  const [mediaItems, setMediaItems] = useState<MediaItem[]>([]);
  const [selectedMedia, setSelectedMedia] = useState<string[]>([]);
  const [mediaUploading, setMediaUploading] = useState(false);
  const [mediaError, setMediaError] = useState("");
  const mediaFileRef = useRef<HTMLInputElement | null>(null);
  const [stockClips, setStockClips] = useState<MediaItem[]>([]);
  const [stockUploading, setStockUploading] = useState(false);
  const [stockError, setStockError] = useState("");
  const stockFileRef = useRef<HTMLInputElement | null>(null);
  const [style, setStyle] = useState("TikTok Viral");
  // 4. Voice
  const [audioEngine, setAudioEngine] = useState(initialConfig.AUDIO_ENGINE ?? "Edge TTS (Free)");
  const [voice, setVoice] = useState(initialConfig.VOICE_NAME ?? "Kore");
  const [elevenVoice, setElevenVoice] = useState("Brian");
  const [previewState, setPreviewState] = useState<"idle" | "loading" | "playing" | "error">("idle");
  // 5. Music
  const [musicOn, setMusicOn] = useState(true);
  const [tracks, setTracks] = useState<MusicTrack[]>([]);
  const [musicTrack, setMusicTrack] = useState("");
  const [musicVolume, setMusicVolume] = useState(-18);
  const [playingTrack, setPlayingTrack] = useState("");
  const [uploading, setUploading] = useState(false);
  const [musicError, setMusicError] = useState("");
  // Advanced
  const [startStep, setStartStep] = useState(PIPELINE_STEPS[0]);
  const [genSeo, setGenSeo] = useState(false);
  const [omnichannel, setOmnichannel] = useState(false);
  // Job
  const [status, setStatus] = useState("idle");
  const [jobId, setJobId] = useState("");
  const [progress, setProgress] = useState(0);
  const [currentStep, setCurrentStep] = useState("Waiting to start...");
  const [logs, setLogs] = useState<string[]>([]);
  const [finalVideo, setFinalVideo] = useState("");
  const [errorText, setErrorText] = useState("");

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const hasPixabay = Boolean(initialConfig.PIXABAY_API_KEY);
  const running = status === "running" || status === "starting";
  const scriptWords = customScript.trim() ? customScript.trim().split(/\s+/).length : 0;
  const scriptMinutes = scriptWords / 150;

  // Remember the unsent draft (title, description, script) across refreshes.
  useEffect(() => {
    saveDraft({ title, description, script: customScript, scriptMode });
  }, [title, description, customScript, scriptMode]);

  const fetchTracks = async (): Promise<MusicTrack[]> => {
    const res = await apiFetch(`${API_BASE_URL}/api/generate/music`);
    const data = await res.json();
    return data.tracks || [];
  };

  const applyTracks = useCallback((list: MusicTrack[], selectName?: string) => {
    setTracks(list);
    setMusicTrack(prev => selectName || (list.some(t => t.name === prev) ? prev : (list[0]?.name ?? "")));
  }, []);

  const refreshTracks = async (selectName?: string) => {
    try {
      applyTracks(await fetchTracks(), selectName);
    } catch {
      setMusicError("Could not load the music library.");
    }
  };

  useEffect(() => {
    let alive = true;
    fetchTracks()
      .then(list => { if (alive) applyTracks(list); })
      .catch(() => { if (alive) setMusicError("Could not load the music library."); });
    return () => { alive = false; };
  }, [applyTracks]);

  const pickMusicByMood = (mood: string) => {
    const match = tracks.find(t => t.name.toLowerCase().includes(mood.toLowerCase()));
    if (match) setMusicTrack(match.name);
  };

  const applyTemplate = (id: string) => {
    const t = TEMPLATES.find(x => x.id === id);
    if (!t) return;
    setTemplate(id);
    setContentStyle(t.set.contentStyle);
    setStyle(t.set.style);
    setAspectRatio(t.set.aspect);
    setScriptLength(t.set.length);
    setVoice(t.set.voice);
    setTwoVoices(t.set.contentStyle === "Podcast");
    setMusicOn(true);
    pickMusicByMood(t.set.music);
  };

  const stopAudio = () => {
    audioRef.current?.pause();
    setPlayingTrack("");
    if (previewState === "playing") setPreviewState("idle");
  };

  const playUrl = (url: string, onEnd: () => void) => {
    if (!audioRef.current) audioRef.current = new Audio();
    const audio = audioRef.current;
    audio.pause();
    audio.src = url;
    audio.onended = onEnd;
    audio.play().catch(onEnd);
  };

  const toggleTrack = (track: MusicTrack) => {
    if (playingTrack === track.name) {
      stopAudio();
      return;
    }
    setPreviewState("idle");
    setPlayingTrack(track.name);
    playUrl(getMediaUrl(track.path), () => setPlayingTrack(""));
  };

  const previewVoice = async () => {
    setPlayingTrack("");
    setPreviewState("loading");
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/tools/tts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: "Hi! This is how I will sound in your video.",
          voice: audioEngine === "WaveSpeed AI" ? elevenVoice : voice,
          engine: audioEngine,
        }),
      });
      const data = await res.json();
      setPreviewState("playing");
      playUrl(getMediaUrl(data.path), () => setPreviewState("idle"));
    } catch {
      setPreviewState("error");
    }
  };

  const uploadMusic = async (file: File) => {
    setUploading(true);
    setMusicError("");
    try {
      const form = new FormData();
      form.append("file", file);
      const res = await apiFetch(`${API_BASE_URL}/api/generate/music/upload`, { method: "POST", body: form });
      const data = await res.json();
      await refreshTracks(data.name);
      setMusicOn(true);
    } catch (e) {
      setMusicError(e instanceof Error ? e.message.replace(/^API error \d+ \([^)]*\): /, "") : "Upload failed.");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const deleteTrack = async (track: MusicTrack) => {
    if (!window.confirm(`Delete "${track.name}" from the music library?`)) return;
    try {
      await apiFetch(`${API_BASE_URL}/api/generate/music/${encodeURIComponent(track.name)}`, { method: "DELETE" });
      if (playingTrack === track.name) stopAudio();
      await refreshTracks();
    } catch {
      setMusicError("Could not delete that track.");
    }
  };

  const loadMedia = useCallback(async (): Promise<MediaItem[]> => {
    const res = await apiFetch(`${API_BASE_URL}/api/generate/media-library`);
    const data = await res.json();
    return data.items || [];
  }, []);

  useEffect(() => {
    let alive = true;
    loadMedia()
      .then(items => { if (alive) setMediaItems(items); })
      .catch(() => { if (alive) setMediaError("Could not load your media library."); });
    return () => { alive = false; };
  }, [loadMedia]);

  const uploadMedia = async (files: FileList) => {
    setMediaUploading(true);
    setMediaError("");
    const added: string[] = [];
    try {
      for (const file of Array.from(files)) {
        const form = new FormData();
        form.append("file", file);
        const res = await apiFetch(`${API_BASE_URL}/api/generate/media-library/upload`, { method: "POST", body: form });
        const data = await res.json();
        added.push(data.name);
      }
    } catch (e) {
      setMediaError(e instanceof Error ? e.message.replace(/^API error \d+ \([^)]*\): /, "") : "Upload failed.");
    } finally {
      try { setMediaItems(await loadMedia()); } catch { /* keep the old list */ }
      setSelectedMedia(prev => [...prev, ...added.filter(n => !prev.includes(n))]);
      setMediaUploading(false);
      if (mediaFileRef.current) mediaFileRef.current.value = "";
    }
  };

  // Stock clip library (assets/stock_clips): clips the Stock Video mode picks from by file name.
  const loadStockClips = useCallback(async (): Promise<MediaItem[]> => {
    const res = await apiFetch(`${API_BASE_URL}/api/generate/media-library?library=stock`);
    const data = await res.json();
    return data.items || [];
  }, []);

  useEffect(() => {
    let alive = true;
    loadStockClips()
      .then(items => { if (alive) setStockClips(items); })
      .catch(() => { if (alive) setStockError("Could not load your clip library."); });
    return () => { alive = false; };
  }, [loadStockClips]);

  const uploadStockClips = async (files: FileList) => {
    setStockUploading(true);
    setStockError("");
    try {
      for (const file of Array.from(files)) {
        const form = new FormData();
        form.append("file", file);
        await apiFetch(`${API_BASE_URL}/api/generate/media-library/upload?library=stock`, { method: "POST", body: form });
      }
    } catch (e) {
      setStockError(e instanceof Error ? e.message.replace(/^API error \d+ \([^)]*\): /, "") : "Upload failed.");
    } finally {
      try { setStockClips(await loadStockClips()); } catch { /* keep the old list */ }
      setStockUploading(false);
      if (stockFileRef.current) stockFileRef.current.value = "";
    }
  };

  const deleteStockClip = async (item: MediaItem) => {
    if (!window.confirm(`Delete "${item.name}" from your clip library?`)) return;
    try {
      await apiFetch(`${API_BASE_URL}/api/generate/media-library/${encodeURIComponent(item.name)}?library=stock`, { method: "DELETE" });
      setStockClips(await loadStockClips());
    } catch {
      setStockError("Could not delete that clip.");
    }
  };

  const toggleMedia = (name: string) => {
    setSelectedMedia(prev => prev.includes(name) ? prev.filter(n => n !== name) : [...prev, name]);
  };

  const deleteMedia = async (item: MediaItem) => {
    if (!window.confirm(`Delete "${item.name}" from your media library?`)) return;
    try {
      await apiFetch(`${API_BASE_URL}/api/generate/media-library/${encodeURIComponent(item.name)}`, { method: "DELETE" });
      setSelectedMedia(prev => prev.filter(n => n !== item.name));
      setMediaItems(await loadMedia());
    } catch {
      setMediaError("Could not delete that file.");
    }
  };

  const suggestedUrls = findDomains(title, description);
  const urlList = websiteUrls.split(/[\s,]+/).filter(Boolean);
  const effectiveUrls = urlList.length ? urlList : suggestedUrls;

  const paidParts = [
    bgMode === "AI Video" ? "AI video clips" : "",
    bgMode === "AI Pictures (Gemini)" ? "AI pictures (if Gemini billing is on)" : "",
    audioEngine === "WaveSpeed AI" ? "ElevenLabs voice" : "",
  ].filter(Boolean);

  const problems = [
    !title.trim() ? "Add a video title or idea (step 1)." : "",
    scriptMode === "own" && !customScript.trim() ? "Paste your script, or switch to 'AI writes it' (step 2)." : "",
    bgMode === "Website Recording" && effectiveUrls.length === 0 ? "Add at least one web address to record (step 3)." : "",
    bgMode === "My Images & Clips" && selectedMedia.length === 0 ? "Upload or select at least one picture or clip (step 3)." : "",
  ].filter(Boolean);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (problems.length) return;
    stopAudio();
    setStatus("starting");
    setErrorText("");
    setFinalVideo("");
    setProgress(0);
    setLogs(["Starting your video..."]);
    const effectiveStyle = scriptMode === "own" ? (twoVoices ? "Podcast" : contentStyle === "Podcast" ? "Product Ad" : contentStyle) : contentStyle;
    try {
      const payload = {
        topic: title.trim(),
        description: description.trim(),
        custom_script: scriptMode === "own" ? customScript.trim() : "",
        start_point: startStep,
        content_style: effectiveStyle,
        style,
        voice: audioEngine === "WaveSpeed AI" ? elevenVoice : voice,
        audio_engine: audioEngine,
        video_engine: videoEngine,
        aspect_ratio: aspectRatio,
        bg_mode: bgMode,
        image_count: initialConfig.IMAGE_COUNT ?? 8,
        video_count: initialConfig.VIDEO_CLIP_COUNT ?? 1,
        omnichannel,
        bg_music: musicOn && Boolean(musicTrack),
        music_track: musicOn ? musicTrack : "",
        music_volume: musicVolume,
        auto_captions: autoCaptions,
        website_urls: bgMode === "Website Recording" ? effectiveUrls.join("\n") : "",
        media_files: bgMode === "My Images & Clips" ? selectedMedia : [],
        fact_check: false,
        generate_thumbnail: false,
        generate_seo: genSeo,
        generate_timestamps: false,
        generate_snippets: false,
        script_length: scriptLength,
      };
      const res = await apiFetch(`${API_BASE_URL}/api/generate/quick`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      setJobId(data.job_id);
      setStatus("running");
    } catch {
      setStatus("error");
      setErrorText("Could not start the video. Check that you are still signed in and try again.");
    }
  };

  const handleCancel = async () => {
    if (jobId) {
      await apiFetch(`${API_BASE_URL}/api/generate/cancel/${jobId}`, { method: "POST" }).catch(() => undefined);
    }
    setStatus("idle");
    setLogs(prev => [...prev, "Cancelled."]);
  };

  useEffect(() => {
    let ws: WebSocket | undefined;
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
            if (data.status === "completed") { setStatus("completed"); setFinalVideo(data.result || ""); }
            if (data.status === "failed") { setStatus("error"); setErrorText(data.error || "The video could not be made."); }
          } else if (msg.type === "update") {
            const data = msg.data;
            if (data.status === "completed") {
              setStatus("completed");
              setFinalVideo(data.result || "");
              ws?.close();
            } else if (data.status === "failed") {
              setStatus("error");
              setErrorText(data.error || "The video could not be made.");
              ws?.close();
            }
            if (typeof data.progress === "number") setProgress(data.progress <= 1.0 ? data.progress * 100 : data.progress);
            if (data.step) setCurrentStep(data.step);
          } else if (msg.type === "log") {
            setLogs(prev => [...prev, msg.data]);
          }
        } catch (err) {
          console.error("Failed to parse websocket message", err);
        }
      };
      ws.onerror = (err) => console.error("WebSocket error", err);
    }
    return () => { ws?.close(); };
  }, [status, jobId]);

  useEffect(() => () => { audioRef.current?.pause(); }, []);

  const resetForm = () => {
    setStatus("idle");
    setJobId("");
    setProgress(0);
    setLogs([]);
    setFinalVideo("");
    setErrorText("");
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6 animate-in fade-in duration-500">
      <div>
        <h1 className="text-3xl font-bold text-white tracking-tight">Create a Video</h1>
        <p className="text-zinc-400 mt-1">Describe your video, choose how it looks, sounds and which music plays. Options marked <span className="text-emerald-300 font-semibold">Free</span> cost nothing.</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8">
        <form onSubmit={handleGenerate} className="lg:col-span-7 space-y-5">
          {/* 1. Idea */}
          <StepCard n={1} title="What is your video about?" hint="Pick a starting template, then describe your video in your own words.">
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
              {TEMPLATES.map(t => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => applyTemplate(t.id)}
                  aria-pressed={template === t.id}
                  className={`flex flex-col items-center gap-1.5 rounded-xl border p-3 text-center transition-all ${
                    template === t.id ? "border-[#66fcf1] bg-[#66fcf1]/10 text-[#66fcf1]" : "border-white/10 bg-black/40 text-zinc-300 hover:bg-white/5"
                  }`}
                >
                  <t.icon className="h-5 w-5" />
                  <span className="text-xs font-bold">{t.id}</span>
                  <span className="text-[10px] text-zinc-500 leading-tight">{t.hint}</span>
                </button>
              ))}
            </div>

            <Field label="Video title or main idea" htmlFor="title" hint="Short and clear. Example: Querynza.com, the AI chatbot for your website">
              <input id="title" type="text" value={title} onChange={e => setTitle(e.target.value)} maxLength={140}
                placeholder="e.g. Querynza.com – AI chatbot that answers your website visitors" disabled={running} className="modern-input" />
            </Field>

            <Field
              label="Description and key facts"
              htmlFor="description"
              hint={<>The AI treats this as the truth: what it is, who it is for, 3–5 benefits, any offer, and your call to action (website or link). <span className="text-zinc-400">It will not invent prices or features beyond this.</span> {description.length > 0 && <span className="text-zinc-600">({description.length} characters)</span>}</>}
            >
              <textarea id="description" rows={7} value={description} onChange={e => setDescription(e.target.value)} maxLength={8000}
                placeholder={DESCRIPTION_PLACEHOLDER} disabled={running} className="modern-textarea w-full" />
            </Field>
          </StepCard>

          {/* 2. Script */}
          <StepCard n={2} title="Script" hint="Let the AI write it from your description, or paste your own words.">
            <div className="grid grid-cols-2 gap-3">
              <ChoiceCard selected={scriptMode === "ai"} onClick={() => setScriptMode("ai")} disabled={running}
                icon={<Sparkles className="h-4 w-4 text-[#66fcf1]" />} title="AI writes it" hint="Uses your title and description" badge={<Badge kind="free" />} />
              <ChoiceCard selected={scriptMode === "own"} onClick={() => setScriptMode("own")} disabled={running}
                icon={<PenLine className="h-4 w-4 text-[#66fcf1]" />} title="Use my own script" hint="The voice reads exactly your words" />
            </div>

            {scriptMode === "ai" ? (
              <>
                <Field label="Tone of the video">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {CONTENT_STYLES.map(c => (
                      <ChoiceCard key={c.id} selected={contentStyle === c.id} onClick={() => setContentStyle(c.id)} disabled={running} title={c.label} hint={c.hint} />
                    ))}
                  </div>
                </Field>
                <Field label="Video length">
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                    {LENGTHS.map(l => (
                      <ChoiceCard key={l.id} selected={scriptLength === l.id} onClick={() => setScriptLength(l.id)} disabled={running} title={l.label} />
                    ))}
                  </div>
                </Field>
              </>
            ) : (
              <>
                <Field
                  label="Your script"
                  htmlFor="script"
                  hint={scriptWords > 0
                    ? <>{scriptWords} words · about {scriptMinutes < 1 ? `${Math.max(5, Math.round(scriptMinutes * 60))} seconds` : `${scriptMinutes.toFixed(1)} minutes`} of voice</>
                    : "Only the words to be spoken. No scene notes are needed."}
                >
                  <textarea id="script" rows={10} value={customScript} onChange={e => setCustomScript(e.target.value)} maxLength={60000}
                    placeholder={SCRIPT_PLACEHOLDER} disabled={running} className="modern-textarea w-full" />
                </Field>
                <ToggleSwitch checked={twoVoices} onChange={setTwoVoices}
                  label={<span className="text-sm text-zinc-300">Two voices <span className="text-zinc-500">(lines start with &quot;Alex:&quot; and &quot;Maya:&quot;)</span></span>} />
              </>
            )}
          </StepCard>

          {/* 3. Look */}
          <StepCard n={3} title="How it looks" hint="Choose the screen shape and what is shown behind the voice.">
            <Field label="Screen shape">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                {FORMATS.map(f => (
                  <ChoiceCard key={f.id} selected={aspectRatio === f.id} onClick={() => setAspectRatio(f.id)} disabled={running}
                    icon={<f.icon className="h-4 w-4 text-zinc-400" />} title={f.label} hint={f.hint} />
                ))}
              </div>
            </Field>

            <Field label="Visuals">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {VISUALS.map(v => (
                  <ChoiceCard key={v.id} selected={bgMode === v.id} onClick={() => setBgMode(v.id)} disabled={running}
                    title={v.title} hint={v.hint} badge={<Badge kind={v.badge} />} />
                ))}
              </div>
            </Field>

            {bgMode === "Website Recording" && (
              <Field label="Web pages to show" htmlFor="urls"
                hint={urlList.length === 0 && suggestedUrls.length > 0
                  ? <>Leave empty to use <span className="text-zinc-300">{suggestedUrls.join(", ")}</span> (found in your title or description).</>
                  : "One address per line, up to 6. Each page gets an equal share of the video and scrolls from top to bottom."}>
                <textarea id="urls" rows={3} value={websiteUrls} onChange={e => setWebsiteUrls(e.target.value)} disabled={running}
                  placeholder={suggestedUrls.length ? suggestedUrls.join("\n") : "querynza.com\nquerynza.com/pricing"} className="modern-textarea w-full" />
                {suggestedUrls.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {suggestedUrls.filter(u => !urlList.includes(u)).map(u => (
                      <button key={u} type="button" onClick={() => setWebsiteUrls(prev => (prev.trim() ? `${prev.trim()}\n${u}` : u))}
                        className="rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 text-xs text-zinc-200 hover:bg-white/10">+ {u}</button>
                    ))}
                  </div>
                )}
              </Field>
            )}

            {bgMode === "My Images & Clips" && (
              <Field label="Your pictures and clips"
                hint="Tap to select. They play in the order you select them (numbers show the order) and repeat if the video is longer.">
                <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                  {mediaItems.map(item => {
                    const order = selectedMedia.indexOf(item.name);
                    return (
                      <div key={item.name} className={`group relative aspect-square overflow-hidden rounded-xl border bg-black ${order >= 0 ? "border-[#66fcf1] shadow-[0_0_0_1px_#66fcf1]" : "border-white/10"}`}>
                        <button type="button" onClick={() => toggleMedia(item.name)} className="absolute inset-0" aria-pressed={order >= 0} aria-label={`Select ${item.name}`}>
                          {item.kind === "image"
                            // eslint-disable-next-line @next/next/no-img-element
                            ? <img src={getMediaUrl(item.path)} alt={item.name} loading="lazy" className="h-full w-full object-cover" />
                            : <video src={getMediaUrl(item.path)} preload="metadata" muted className="h-full w-full object-cover" />}
                        </button>
                        {order >= 0 && <span className="pointer-events-none absolute left-1.5 top-1.5 flex h-6 w-6 items-center justify-center rounded-full bg-[#66fcf1] text-xs font-extrabold text-black">{order + 1}</span>}
                        {item.kind === "video" && <span className="pointer-events-none absolute bottom-1.5 left-1.5 rounded bg-black/70 px-1.5 py-0.5 text-[10px] font-bold text-white">VIDEO</span>}
                        <button type="button" onClick={() => deleteMedia(item)} aria-label={`Delete ${item.name}`}
                          className="absolute right-1.5 top-1.5 rounded-md bg-black/70 p-1 text-zinc-300 opacity-0 transition-opacity hover:text-rose-300 group-hover:opacity-100 focus:opacity-100">
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    );
                  })}
                  <button type="button" onClick={() => mediaFileRef.current?.click()} disabled={mediaUploading}
                    className="flex aspect-square flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/20 bg-black/40 text-xs text-zinc-300 hover:bg-white/5 disabled:opacity-60">
                    {mediaUploading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Upload className="h-5 w-5" />}
                    {mediaUploading ? "Uploading..." : "Add files"}
                  </button>
                </div>
                <input ref={mediaFileRef} type="file" multiple accept=".png,.jpg,.jpeg,.webp,.mp4,.mov,.webm,.m4v,image/*,video/*" className="hidden"
                  onChange={e => { if (e.target.files?.length) uploadMedia(e.target.files); }} />
                {mediaError && <p className="text-xs text-rose-300">{mediaError}</p>}
              </Field>
            )}

            {bgMode === "Free Photos (Openverse)" && (
              <p className="flex items-start gap-2 rounded-lg border border-white/10 bg-white/5 p-2.5 text-xs text-zinc-300">
                <Info className="h-4 w-4 shrink-0 text-[#66fcf1]" />
                <span>A new photo every ~5 seconds, chosen by AI to match what is said. Most photos need no credit; when one does, the credit is saved next to the video (photo_credits.txt).</span>
              </p>
            )}

            {bgMode === "Stock Video (Free)" && (
              <p className="flex items-start gap-2 rounded-lg border border-white/10 bg-white/5 p-2.5 text-xs text-zinc-300">
                <Info className="h-4 w-4 shrink-0 text-[#66fcf1]" />
                <span>No key needed. A new clip every ~6 seconds, matched to what is said. Clips come from <b>your clip library below</b> first, then free online libraries (Wikimedia Commons{hasPixabay ? ", Pixabay" : ""}). If nothing is found, a free photo with slow motion is used. Credits are saved next to the video (video_credits.txt).</span>
              </p>
            )}
            {bgMode === "Stock Video (Free)" && (
              <Field label={`Your clip library (${stockClips.length})`}
                hint="Upload once, reused in every video. Name each file by what it shows, e.g. typing-laptop.mp4 or city-traffic-night.mp4. Free clip sites such as mixkit.co work well (check each site’s licence).">
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {stockClips.map(item => (
                    <div key={item.name} className="group relative overflow-hidden rounded-xl border border-white/10 bg-black">
                      <video src={getMediaUrl(item.path)} preload="metadata" muted className="aspect-video w-full object-cover" />
                      <p className="truncate px-2 py-1 text-[11px] text-zinc-300" title={item.name}>{item.name}</p>
                      <button type="button" onClick={() => deleteStockClip(item)} aria-label={`Delete ${item.name}`}
                        className="absolute right-1.5 top-1.5 rounded-md bg-black/70 p-1 text-zinc-300 opacity-0 transition-opacity hover:text-rose-300 group-hover:opacity-100 focus:opacity-100">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                  <button type="button" onClick={() => stockFileRef.current?.click()} disabled={stockUploading}
                    className="flex aspect-video flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/20 bg-black/40 text-xs text-zinc-300 hover:bg-white/5 disabled:opacity-60">
                    {stockUploading ? <Loader2 className="h-5 w-5 animate-spin" /> : <Upload className="h-5 w-5" />}
                    {stockUploading ? "Uploading..." : "Add clips"}
                  </button>
                </div>
                <input ref={stockFileRef} type="file" multiple accept=".mp4,.mov,.webm,.m4v,video/*" className="hidden"
                  onChange={e => { if (e.target.files?.length) uploadStockClips(e.target.files); }} />
                {stockError && <p className="text-xs text-rose-300">{stockError}</p>}
              </Field>
            )}
            {bgMode === "AI Pictures (Gemini)" && (
              <p className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs text-amber-200">
                <TriangleAlert className="h-4 w-4 shrink-0" />
                <span>Google only allows AI pictures when billing is turned on for your Gemini key (about one picture every 8 seconds of video). Without billing, free stock photos are used instead.</span>
              </p>
            )}
            {bgMode === "AI Video" && (
              <select value={videoEngine} onChange={e => setVideoEngine(e.target.value)} className="modern-select" aria-label="AI video engine">
                {["WaveSpeed AI", "Vertex AI (Veo)"].map(s => <option key={s} value={s} className="bg-black">{s}</option>)}
              </select>
            )}

            <ToggleSwitch checked={autoCaptions} onChange={setAutoCaptions}
              label={<span className="flex items-center gap-2 text-sm text-zinc-300"><Captions className="h-4 w-4" /> Show captions on screen <span className="text-zinc-500">(recommended)</span></span>} />
          </StepCard>

          {/* 4. Voice */}
          <StepCard n={4} title="Voice" hint="Who reads your script. Press Preview to hear it.">
            <Field label="Voice service">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <ChoiceCard selected={audioEngine === "Edge TTS (Free)"} onClick={() => setAudioEngine("Edge TTS (Free)")} disabled={running}
                  title="Standard voices" hint="Natural Microsoft voices" badge={<Badge kind="free" />} />
                <ChoiceCard selected={audioEngine === "Gemini API"} onClick={() => setAudioEngine("Gemini API")} disabled={running}
                  title="Gemini voices" hint="Very natural, small daily limit" badge={<Badge kind="limit" />} />
                <ChoiceCard selected={audioEngine === "WaveSpeed AI"} onClick={() => setAudioEngine("WaveSpeed AI")} disabled={running}
                  title="ElevenLabs" hint="Through WaveSpeed" badge={<Badge kind="paid" />} />
              </div>
            </Field>

            {audioEngine === "WaveSpeed AI" ? (
              <Field label="ElevenLabs voice name or ID" htmlFor="eleven">
                <input id="eleven" type="text" value={elevenVoice} onChange={e => setElevenVoice(e.target.value)} placeholder="e.g. Brian, Rachel" className="modern-input" />
              </Field>
            ) : (
              <Field label={scriptMode === "own" && twoVoices ? "Main voice (Alex)" : "Narrator"}>
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                  {VOICES.map(v => (
                    <ChoiceCard key={v.id} selected={voice === v.id} onClick={() => setVoice(v.id)} disabled={running} title={v.label} hint={v.hint} />
                  ))}
                </div>
              </Field>
            )}

            <div className="flex items-center gap-3">
              <button type="button" onClick={previewState === "playing" ? stopAudio : previewVoice} disabled={previewState === "loading"}
                className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-4 py-2 text-sm font-semibold text-white hover:bg-white/10 disabled:opacity-60">
                {previewState === "loading" ? <Loader2 className="h-4 w-4 animate-spin" /> : previewState === "playing" ? <Pause className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                {previewState === "playing" ? "Stop preview" : "Preview voice"}
              </button>
              {previewState === "error" && <span className="text-xs text-rose-300">Preview failed. Check the voice service key in Settings.</span>}
            </div>
          </StepCard>

          {/* 5. Music */}
          <StepCard n={5} title="Background music" hint="Plays quietly under the voice and repeats to fit the video.">
            <ToggleSwitch checked={musicOn} onChange={setMusicOn} label={<span className="text-sm text-zinc-300">Add background music</span>} />

            {musicOn && (
              <>
                <ul className="space-y-2" aria-label="Music library">
                  {tracks.length === 0 && <li className="text-xs text-zinc-500">No music yet. Upload an MP3 below.</li>}
                  {tracks.map(track => {
                    const selected = musicTrack === track.name;
                    return (
                      <li key={track.name}
                        className={`flex items-center gap-3 rounded-xl border p-2.5 transition-all ${selected ? "border-[#66fcf1] bg-[#66fcf1]/10" : "border-white/10 bg-black/40"}`}>
                        <button type="button" onClick={() => toggleTrack(track)} aria-label={playingTrack === track.name ? `Pause ${track.name}` : `Play ${track.name}`}
                          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-white/10 text-white hover:bg-white/20">
                          {playingTrack === track.name ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 translate-x-px" />}
                        </button>
                        <button type="button" onClick={() => setMusicTrack(track.name)} className="flex-1 min-w-0 text-left" aria-pressed={selected}>
                          <span className="block truncate text-sm font-semibold text-white">{track.name.replace(/\.[^.]+$/, "")}</span>
                          <span className="text-[11px] text-zinc-500">{track.builtin ? "Built-in, free to use" : `Uploaded · ${(track.size / 1024 / 1024).toFixed(1)} MB`}</span>
                        </button>
                        {selected && <CheckCircle2 className="h-4 w-4 shrink-0 text-[#66fcf1]" />}
                        {!track.builtin && (
                          <button type="button" onClick={() => deleteTrack(track)} aria-label={`Delete ${track.name}`} className="p-1.5 text-zinc-500 hover:text-rose-300">
                            <Trash2 className="h-4 w-4" />
                          </button>
                        )}
                      </li>
                    );
                  })}
                </ul>

                <div className="flex flex-wrap items-center gap-3">
                  <input ref={fileRef} type="file" accept=".mp3,.wav,.m4a,.aac,.ogg,audio/*" className="hidden"
                    onChange={e => { const f = e.target.files?.[0]; if (f) uploadMusic(f); }} />
                  <button type="button" onClick={() => fileRef.current?.click()} disabled={uploading}
                    className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-4 py-2 text-sm font-semibold text-white hover:bg-white/10 disabled:opacity-60">
                    {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />} Upload my music
                  </button>
                  <span className="text-xs text-zinc-500">MP3, WAV, M4A or OGG. Use only music you have the rights to.</span>
                </div>
                {musicError && <p className="text-xs text-rose-300">{musicError}</p>}

                <Field label="Music volume">
                  <div className="grid grid-cols-3 gap-2">
                    {MUSIC_VOLUMES.map(v => (
                      <ChoiceCard key={v.id} selected={musicVolume === v.id} onClick={() => setMusicVolume(v.id)} title={v.label} />
                    ))}
                  </div>
                </Field>
              </>
            )}
          </StepCard>

          {/* Advanced */}
          <details className="glass-card p-5 group">
            <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-bold text-zinc-300">
              More options
              <ChevronDown className="h-4 w-4 transition-transform group-open:rotate-180" />
            </summary>
            <div className="mt-5 space-y-5">
              <Field label="Visual style (used by AI video clips)">
                <select value={style} onChange={e => setStyle(e.target.value)} className="modern-select">
                  {["Cinematic Documentary", "TikTok Viral", "Sci-Fi / Futuristic", "Cyberpunk / Neon"].map(s => <option key={s} value={s} className="bg-black">{s}</option>)}
                </select>
              </Field>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <ToggleSwitch checked={genSeo} onChange={setGenSeo} label={<span className="text-sm text-zinc-300">Write YouTube title, description and tags</span>} />
                <ToggleSwitch checked={omnichannel} onChange={setOmnichannel} label={<span className="text-sm text-zinc-300">Omnichannel export</span>} />
              </div>
              <Field label="Start from step (experts)" hint="Only to continue an earlier video with the same title. Leave on Deep Research for a new video.">
                <select value={startStep} onChange={e => setStartStep(e.target.value)} className="modern-select">
                  {PIPELINE_STEPS.map(step => <option key={step} value={step} className="bg-black">{step}</option>)}
                </select>
              </Field>
            </div>
          </details>

          {/* Generate */}
          <div className="glass-card p-5 space-y-4 lg:sticky lg:bottom-4 z-10">
            {problems.length > 0 && !running && (
              <ul className="space-y-1 text-xs text-amber-200">
                {problems.map(p => <li key={p} className="flex gap-2"><Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />{p}</li>)}
              </ul>
            )}
            <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
              <span className="text-zinc-400">
                {FORMATS.find(f => f.id === aspectRatio)?.label} · {scriptMode === "own" ? "your script" : LENGTHS.find(l => l.id === scriptLength)?.label} · {musicOn && musicTrack ? "with music" : "no music"}
              </span>
              {paidParts.length === 0
                ? <span className="font-bold text-emerald-300">Cost: free</span>
                : <span className="font-bold text-amber-300">Costs money: {paidParts.join(", ")}</span>}
            </div>
            {running ? (
              <button type="button" onClick={handleCancel} className="w-full py-3.5 bg-rose-500/10 border border-rose-500/30 text-rose-400 font-bold rounded-xl hover:bg-rose-500/20 transition-all flex items-center justify-center gap-2">
                <Square className="h-4 w-4 fill-current" /> Stop
              </button>
            ) : (
              <button type="submit" className="btn-primary disabled:opacity-50 disabled:cursor-not-allowed" disabled={problems.length > 0}>
                <Clapperboard className="h-4 w-4" /> Create video
              </button>
            )}
          </div>
        </form>

        {/* Live monitor */}
        <aside className="lg:col-span-5">
          <div className="glass-card p-6 min-h-[420px] flex flex-col lg:sticky lg:top-6">
            <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 flex items-center justify-between">
              Your video
              <span className="text-zinc-500 normal-case tracking-normal font-medium">{jobId ? `Job ${jobId.slice(0, 8)}` : ""}</span>
            </h2>

            {status === "idle" && (
              <div className="my-auto text-center space-y-4 py-10">
                <div className="mx-auto flex aspect-video w-full max-w-sm items-center justify-center rounded-xl border border-white/10 bg-black">
                  <Film className="h-10 w-10 text-zinc-600" />
                </div>
                <ol className="mx-auto max-w-xs space-y-1.5 text-left text-sm text-zinc-400">
                  <li>1. Describe your video</li>
                  <li>2. Choose AI script or your own</li>
                  <li>3. Pick the look, voice and music</li>
                  <li>4. Press <span className="font-bold text-white">Create video</span></li>
                </ol>
                <p className="text-xs text-zinc-500">A 1-minute video usually takes 2–4 minutes. Finished videos are also saved in <Link href="/videos" className="underline">All Videos</Link>.</p>
              </div>
            )}

            {running && (
              <div className="my-auto space-y-6 py-8">
                <div className="flex items-center gap-4">
                  <Loader2 className="h-7 w-7 text-white animate-spin" />
                  <div>
                    <h3 className="text-white font-bold text-base">{currentStep}</h3>
                    <p className="text-xs text-zinc-400">Working on it. You can leave this page; the video will appear in All Videos.</p>
                  </div>
                </div>
                <div className="space-y-2">
                  <div className="flex justify-between text-xs font-bold tracking-wider uppercase">
                    <span className="text-zinc-500">Progress</span>
                    <span className="text-white">{Math.round(progress)}%</span>
                  </div>
                  <div className="h-2 w-full bg-black rounded-full overflow-hidden border border-white/10">
                    <div className="h-full bg-[#66fcf1] transition-all duration-300" style={{ width: `${progress}%` }} />
                  </div>
                </div>
                <div className="bg-black border border-white/10 rounded-xl p-4 h-48 overflow-y-auto font-mono text-xs text-zinc-400 space-y-1.5">
                  {logs.length === 0 ? <div className="text-zinc-600 italic">Waiting for updates...</div> : logs.map((log, idx) => <div key={idx} className="break-words leading-relaxed">{log}</div>)}
                </div>
              </div>
            )}

            {status === "completed" && (
              <div className="my-auto space-y-4 py-4 text-center">
                <CheckCircle2 className="h-10 w-10 text-emerald-400 mx-auto" />
                <h3 className="text-xl font-bold text-white">Your video is ready</h3>
                {finalVideo && (
                  <div className="space-y-4">
                    <div className={`${aspectRatio === "9:16" ? "aspect-[9/16] max-h-[520px] mx-auto" : aspectRatio === "1:1" ? "aspect-square" : "aspect-video"} bg-black rounded-xl overflow-hidden border border-white/15`}>
                      <video src={getMediaUrl(finalVideo)} controls autoPlay className="w-full h-full object-contain" />
                    </div>
                    <a href={getMediaUrl(finalVideo)} download
                      className="inline-flex items-center gap-2 px-6 py-3 bg-emerald-500 hover:bg-emerald-400 text-black font-bold rounded-xl text-sm transition-all">
                      <Download className="h-4 w-4" /> Download video
                    </a>
                  </div>
                )}
                <button type="button" onClick={resetForm} className="inline-flex items-center gap-2 text-xs text-zinc-400 hover:text-white">
                  <RotateCcw className="h-3.5 w-3.5" /> Make another video
                </button>
              </div>
            )}

            {status === "error" && (
              <div className="my-auto space-y-4 py-8 text-center">
                <TriangleAlert className="h-10 w-10 text-rose-400 mx-auto" />
                <h3 className="text-lg font-bold text-white">The video could not be made</h3>
                <p className="mx-auto max-w-sm text-sm text-rose-200 break-words">{errorText || "Something went wrong."}</p>
                <button type="button" onClick={resetForm} className="inline-flex items-center gap-2 text-xs text-zinc-400 hover:text-white">
                  <RotateCcw className="h-3.5 w-3.5" /> Back
                </button>
              </div>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
