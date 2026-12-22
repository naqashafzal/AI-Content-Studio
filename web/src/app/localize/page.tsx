"use client";

import React, { useState, useEffect } from "react";
import { apiFetch, API_BASE_URL, getMediaUrl } from "@/lib/api";
import { consumeStudioHandoff } from "@/lib/handoff";
import {
  Globe,
  Volume2,
  Copy,
  Check,
  Loader2,
  Sparkles,
  Download,
} from "lucide-react";

interface LocalizedVariant {
  lang_code: string;
  language_name: string;
  direction: "ltr" | "rtl" | "auto";
  localized_title: string;
  thumbnail_overlay_text: string;
  localized_script: string;
  audio_path?: string | null;
  hashtags: string[];
}

const LANGUAGES = [
  { code: "ur", label: "Urdu (اردو)", voice: "ur-PK-AsadNeural" },
  { code: "hi", label: "Hindi (हिन्दी)", voice: "hi-IN-MadhurNeural" },
  { code: "ar", label: "Arabic (العربية)", voice: "ar-SA-HamedNeural" },
  { code: "es", label: "Spanish (Español)", voice: "es-ES-AlvaroNeural" },
  { code: "pt", label: "Portuguese (BR)", voice: "pt-BR-AntonioNeural" },
  { code: "fr", label: "French (Français)", voice: "fr-FR-HenriNeural" },
  { code: "de", label: "German (Deutsch)", voice: "de-DE-ConradNeural" },
  { code: "en", label: "English (US)", voice: "en-US-AndrewMultilingualNeural" },
];

export default function GlobalLocalizePage() {
  const [topic, setTopic] = useState("");
  const [scriptText, setScriptText] = useState("");

  useEffect(() => {
    // Read and consume the browser-only handoff after mounting.
    const timer = window.setTimeout(() => {
      const incoming = consumeStudioHandoff();
      if (incoming?.topic) setTopic(incoming.topic);
      if (incoming?.script) setScriptText(incoming.script);
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);
  const [selectedLangs, setSelectedLangs] = useState<string[]>(["ur", "es", "ar"]);
  const [generateAudio, setGenerateAudio] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [variants, setVariants] = useState<LocalizedVariant[]>([]);
  const [copied, setCopied] = useState("");

  const toggleLang = (code: string) => {
    setSelectedLangs((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev.slice(0, 5), code]
    );
  };

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scriptText.trim() || selectedLangs.length === 0) return;
    setLoading(true);
    setError("");
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/localize/pack`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          script_text: scriptText,
          target_languages: selectedLangs,
          generate_audio: generateAudio,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Localization failed");
      setVariants(data.variants || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Localization failed");
    } finally {
      setLoading(false);
    }
  };

  const copyVal = (k: string, v: string) => {
    navigator.clipboard.writeText(v);
    setCopied(k);
    setTimeout(() => setCopied(""), 1500);
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-16 animate-in fade-in duration-500">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-white/[0.07]">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold uppercase tracking-widest mb-2">
            <Globe className="h-3 w-3" /> 10× Global Audience Multiplier
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Global Dubbing &amp; Localization Studio
          </h1>
          <p className="text-zinc-400 text-sm mt-1">
            Culturally adapt any script into multiple languages with native idioms, localized thumbnail hooks, and $0 neural dubbing via Edge-TTS.
          </p>
        </div>
        <div className="font-mono text-[11px] px-3 py-1.5 rounded-lg bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/25">
          {selectedLangs.length} Target Languages
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs">{error}</div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <form onSubmit={handleRun} className="xl:col-span-5 glass-card p-5 sm:p-6 space-y-5">
          <div>
            <label className="block text-[10.5px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Video Topic</label>
            <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="e.g. Why AI Chips Changed Computing" className="modern-input" required />
          </div>

          <div>
            <label className="block text-[10.5px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Master Script</label>
            <textarea
              value={scriptText}
              onChange={(e) => setScriptText(e.target.value)}
              rows={7}
              placeholder="Paste your English or Urdu master script here..."
              className="modern-textarea"
              required
            />
          </div>

          <div className="space-y-2">
            <label className="block text-[10.5px] font-bold text-zinc-400 uppercase tracking-wider">
              Target Languages (Select up to 6)
            </label>
            <div className="grid grid-cols-2 gap-2">
              {LANGUAGES.map((l) => {
                const active = selectedLangs.includes(l.code);
                return (
                  <button
                    key={l.code}
                    type="button"
                    onClick={() => toggleLang(l.code)}
                    className={`px-3 py-2 rounded-xl text-xs font-bold border text-left transition-all ${
                      active
                        ? "bg-[#66fcf1]/15 border-[#66fcf1]/50 text-[#66fcf1]"
                        : "bg-black/40 border-white/[0.08] text-zinc-400 hover:text-white"
                    }`}
                  >
                    {l.label}
                  </button>
                );
              })}
            </div>
          </div>

          <label className="flex items-center gap-2.5 text-xs text-zinc-300 cursor-pointer select-none pt-1">
            <input
              type="checkbox"
              checked={generateAudio}
              onChange={(e) => setGenerateAudio(e.target.checked)}
              className="accent-[#66fcf1] h-4 w-4 rounded"
            />
            <span>Synthesize free neural WAV voiceovers via Edge-TTS ($0)</span>
          </label>

          <button type="submit" disabled={loading || !scriptText.trim() || selectedLangs.length === 0} className="btn-primary disabled:opacity-50">
            {loading ? <><Loader2 className="h-4 w-4 animate-spin" /> Localizing &amp; Dubbing...</> : <><Sparkles className="h-4 w-4" /> Generate Global Pack</>}
          </button>
        </form>

        <div className="xl:col-span-7 space-y-4">
          {variants.length === 0 ? (
            <div className="glass-card p-5 min-h-[460px] flex flex-col">
              <div className="flex items-center justify-between pb-3 mb-3 border-b border-white/[0.06] text-[11px]">
                <span className="font-bold text-zinc-300 uppercase tracking-wider">Multilingual Output Deck</span>
                <span className="font-mono text-[10px] text-[#66fcf1]">Edge-TTS $0 Neural</span>
              </div>
              <div className="flex-1 rounded-xl bg-[#05070b] border border-white/[0.06] flex items-center justify-center relative min-h-[380px]">
                <div className="pointer-events-none absolute top-4 left-4 w-5 h-5 border-t-2 border-l-2 border-white/15" />
                <div className="pointer-events-none absolute top-4 right-4 w-5 h-5 border-t-2 border-r-2 border-white/15" />
                <div className="pointer-events-none absolute bottom-4 left-4 w-5 h-5 border-b-2 border-l-2 border-white/15" />
                <div className="pointer-events-none absolute bottom-4 right-4 w-5 h-5 border-b-2 border-r-2 border-white/15" />
                <div className="text-center max-w-sm px-6 space-y-3">
                  <Globe className="h-8 w-8 text-[#66fcf1]/70 mx-auto" />
                  <p className="text-sm font-bold text-white">Ready to Go Global</p>
                  <p className="text-xs text-zinc-500">Select target languages and generate culturally native scripts, thumbnail text, SEO tags, and playable neural dubs.</p>
                </div>
              </div>
            </div>
          ) : (
            variants.map((v) => (
              <div key={v.lang_code} className="glass-card p-5 space-y-3.5">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-white/[0.06]">
                  <div>
                    <span className="text-[10px] font-mono uppercase tracking-widest text-[#66fcf1] font-bold">{v.language_name}</span>
                    <h3 className="text-base font-bold text-white mt-0.5" dir={v.direction}>{v.localized_title}</h3>
                  </div>
                  <span className="px-2.5 py-1 rounded-lg bg-amber-500/15 border border-amber-500/30 text-amber-300 text-xs font-black">
                    Thumb: &ldquo;{v.thumbnail_overlay_text}&rdquo;
                  </span>
                </div>

                <p className="text-xs text-zinc-200 leading-relaxed whitespace-pre-line bg-[#05070b] p-3.5 rounded-xl border border-white/[0.06]" dir={v.direction}>
                  {v.localized_script}
                </p>

                {v.audio_path && (
                  <div className="flex flex-wrap items-center gap-3 p-3 rounded-xl bg-black/40 border border-white/[0.07]">
                    <Volume2 className="h-4 w-4 text-[#66fcf1] shrink-0" />
                    <audio controls src={getMediaUrl(v.audio_path)} className="flex-1 h-8 min-w-[200px]" />
                    <a href={getMediaUrl(v.audio_path)} download className="btn-secondary !w-auto px-3 py-1.5 text-[11px]">
                      <Download className="h-3.5 w-3.5" /> WAV
                    </a>
                  </div>
                )}

                <div className="flex items-center justify-between gap-2 pt-1">
                  <div className="flex flex-wrap gap-1.5">
                    {(v.hashtags || []).map((tag: string, i: number) => (
                      <span key={i} className="text-[10px] px-2 py-0.5 rounded bg-white/[0.05] text-zinc-400 font-mono">{tag}</span>
                    ))}
                  </div>
                  <button onClick={() => copyVal(v.lang_code, v.localized_script)} className="text-xs text-zinc-400 hover:text-white flex items-center gap-1 shrink-0">
                    {copied === v.lang_code ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                    {copied === v.lang_code ? "Copied" : "Copy"}
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
