"use client";

import { useState } from "react";
import { Save, Key, Cpu, Sparkles, Loader2, CheckCircle, ShieldCheck, Coffee, Heart, Gauge, Activity, CheckCircle2, Circle, ExternalLink, Captions } from "lucide-react";
import { TabSelect } from "@/components/TabSelect";
import { ToggleSwitch } from "@/components/ToggleSwitch";
import { useConfig } from "@/context/ConfigContext";
import { apiFetch, API_BASE_URL } from "@/lib/api";

interface EngineHealthCheck {
  id: string;
  name: string;
  ready: boolean;
  detail: string;
}
interface EngineHealth {
  ready_count: number;
  total_count: number;
  checks: EngineHealthCheck[];
}

export default function SettingsPage() {
  const { config, updateConfig, saveConfig, status: contextStatus } = useConfig();
  const [healthData, setHealthData] = useState<EngineHealth | null>(null);
  const [testingHealth, setTestingHealth] = useState(false);
  const openAIBaseUrl = config.OPENAI_BASE_URL ?? "https://api.openai.com/v1";
  const openAIDefaultModel = typeof openAIBaseUrl === "string" && openAIBaseUrl.replace(/\/+$/, "") === "https://api.openai.com/v1"
    ? "gpt-6-luna" : "gpt-5-mini";

  const runHealthCheck = async () => {
    setTestingHealth(true);
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/intelligence/health-check`);
      if (res.ok) setHealthData(await res.json());
    } finally {
      setTestingHealth(false);
    }
  };
  
  if (contextStatus === "loading") {
    return (
      <div className="flex h-[50vh] items-center justify-center">
        <Loader2 className="h-8 w-8 animate-spin text-[#66fcf1]" />
      </div>
    );
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    await saveConfig();
  };

  return (
    <div className="max-w-4xl mx-auto space-y-8 animate-in fade-in duration-500 pb-20">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-white/5 pb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/20 text-[10px] font-black uppercase tracking-wider mb-2">
            <ShieldCheck className="h-3 w-3" /> System Configuration
          </div>
          <h1 className="text-3xl font-black text-white tracking-tight">Platform Settings & APIs</h1>
          <p className="text-zinc-400 text-sm mt-1">Configure your generation providers, API credentials, and default engines.</p>
        </div>

        <div>
          <button 
            onClick={handleSave} 
            disabled={contextStatus === "saving"}
            className="btn-primary !w-auto px-6 py-3 text-xs font-black shadow-[0_0_20px_rgba(102,252,241,0.3)] disabled:opacity-50"
          >
            {contextStatus === "saving" ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin text-black" /> Saving...
              </>
            ) : contextStatus === "saved" ? (
              <>
                <CheckCircle className="h-4 w-4 text-black" /> Saved Changes
              </>
            ) : (
              <>
                <Save className="h-4 w-4 text-black stroke-[2.5]" /> Save Configuration
              </>
            )}
          </button>
        </div>
      </div>

      <form onSubmit={handleSave} className="space-y-6">
        {/* Live Engine Diagnostics Card */}
        <div className="glass-card p-6 md:p-7 space-y-5 border-[#66fcf1]/20">
          <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-white/10">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-xl bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/20">
                <Activity className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-sm font-extrabold text-white tracking-wider uppercase">Engine Health Diagnostics</h2>
                <p className="text-xs text-zinc-400">Verify local $0 engines (Ollama, Edge-TTS, Whisper, GPU FFmpeg) and connected APIs in 1 click.</p>
              </div>
            </div>
            <button
              type="button"
              onClick={runHealthCheck}
              disabled={testingHealth}
              className="btn-secondary !w-auto px-4 py-2 text-xs font-bold whitespace-nowrap"
            >
              {testingHealth ? <Loader2 className="h-3.5 w-3.5 animate-spin text-[#66fcf1]" /> : <Activity className="h-3.5 w-3.5 text-[#66fcf1]" />}
              {testingHealth ? "Testing Engines..." : "Test All Connections"}
            </button>
          </div>

          {healthData && (
            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="text-zinc-400">Active Studio Engines</span>
                <span className="font-mono font-bold text-[#66fcf1]">{healthData.ready_count} / {healthData.total_count} Ready</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                {(healthData.checks || []).map((c) => (
                  <div key={c.id} className={`p-3 rounded-xl border text-xs flex items-start justify-between gap-2 ${c.ready ? "bg-emerald-500/[0.06] border-emerald-500/25" : "bg-black/35 border-white/[0.06]"}`}>
                    <div className="min-w-0">
                      <div className="font-bold text-white truncate">{c.name}</div>
                      <div className="text-[10.5px] text-zinc-400 font-mono truncate mt-0.5">{c.detail}</div>
                    </div>
                    {c.ready ? <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" /> : <Circle className="h-4 w-4 text-zinc-600 shrink-0 mt-0.5" />}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Free-Tier Essentials API Credentials Card */}
        <div className="glass-card p-6 md:p-8 space-y-6">
          <div className="flex items-center gap-3 pb-4 border-b border-white/10">
            <div className="p-2 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <Key className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-sm font-extrabold text-white tracking-wider uppercase">Free-Tier Essentials (No Credit Card Required)</h2>
              <p className="text-xs text-zinc-400">Stored locally and masked. Pair these free keys with Ollama &amp; Edge-TTS for $0/mo production.</p>
            </div>
          </div>
          
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Google Gemini API Key</label>
                <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer" className="text-[10px] text-[#66fcf1] hover:underline flex items-center gap-0.5">Get Free Key <ExternalLink className="h-2.5 w-2.5" /></a>
              </div>
              <input 
                type="password" 
                value={String(config.GEMINI_API_KEY || "")} 
                onChange={e => updateConfig("GEMINI_API_KEY", e.target.value)} 
                className="modern-input" 
                placeholder="AI Studio Key (AIzaSy...)" 
              />
              <span className="text-[10px] text-zinc-500">Free tier for Gemini Flash Latest, Vision, Search Grounding &amp; TTS.</span>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Groq API Key (300+ tok/s)</label>
                <a href="https://console.groq.com/keys" target="_blank" rel="noreferrer" className="text-[10px] text-[#66fcf1] hover:underline flex items-center gap-0.5">Get Free Key <ExternalLink className="h-2.5 w-2.5" /></a>
              </div>
              <input 
                type="password" 
                value={String(config.GROQ_API_KEY || "")} 
                onChange={e => updateConfig("GROQ_API_KEY", e.target.value)} 
                className="modern-input" 
                placeholder="Groq Free Key (gsk_...)" 
              />
              <span className="text-[10px] text-zinc-500">Ultra-fast free openai/gpt-oss-120b &amp; Qwen for scripts, clipping &amp; timeline edits.</span>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Pexels HD Stock Key</label>
                <a href="https://www.pexels.com/api/" target="_blank" rel="noreferrer" className="text-[10px] text-[#66fcf1] hover:underline flex items-center gap-0.5">Get Free Key <ExternalLink className="h-2.5 w-2.5" /></a>
              </div>
              <input 
                type="password" 
                value={String(config.PEXELS_API_KEY || "")} 
                onChange={e => updateConfig("PEXELS_API_KEY", e.target.value)} 
                className="modern-input" 
                placeholder="Pexels free API key..." 
              />
              <span className="text-[10px] text-zinc-500">Free forever 1080p horizontal &amp; 9:16 vertical cinematic B-roll.</span>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Pixabay Media API Key</label>
                <a href="https://pixabay.com/api/docs/" target="_blank" rel="noreferrer" className="text-[10px] text-[#66fcf1] hover:underline flex items-center gap-0.5">Get Free Key <ExternalLink className="h-2.5 w-2.5" /></a>
              </div>
              <input 
                type="password" 
                value={String(config.PIXABAY_API_KEY || "")} 
                onChange={e => updateConfig("PIXABAY_API_KEY", e.target.value)} 
                className="modern-input" 
                placeholder="Pixabay free stock key..." 
              />
              <span className="text-[10px] text-zinc-500">Automatic B-roll fallback library.</span>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Tavily AI Search Key</label>
                <a href="https://app.tavily.com/" target="_blank" rel="noreferrer" className="text-[10px] text-[#66fcf1] hover:underline flex items-center gap-0.5">1,000 Free/mo <ExternalLink className="h-2.5 w-2.5" /></a>
              </div>
              <input 
                type="password" 
                value={String(config.TAVILY_API_KEY || "")} 
                onChange={e => updateConfig("TAVILY_API_KEY", e.target.value)} 
                className="modern-input" 
                placeholder="Optional Tavily key (tvly-...)" 
              />
              <span className="text-[10px] text-zinc-500">Deep web extraction (free Google News/Wiki/HN works even without it).</span>
            </div>

            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Serper Search API Key</label>
              <input 
                type="password" 
                value={String(config.SERPER_API_KEY || "")} 
                onChange={e => updateConfig("SERPER_API_KEY", e.target.value)} 
                className="modern-input" 
                placeholder="Optional Google Search API token..." 
              />
              <span className="text-[10px] text-zinc-500">Optional secondary SERP engine for research agents.</span>
            </div>
          </div>

          {/* Pro Cinema & Frontier Keys Sub-section */}
          <div className="pt-5 border-t border-white/10 space-y-4">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#66fcf1]" />
              <h3 className="text-xs font-extrabold text-white tracking-widest uppercase">Optional Pro Cinema &amp; Frontier Providers</h3>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <div className="space-y-1.5">
                <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">fal.ai Cinema Key (All-in-One)</label>
                <input 
                  type="password" 
                  value={String(config.FAL_API_KEY || "")} 
                  onChange={e => updateConfig("FAL_API_KEY", e.target.value)} 
                  className="modern-input" 
                  placeholder="Optional fal.ai key..." 
                />
                <span className="text-[10px] text-zinc-500">1 key unlocks Wan 3.0, Seedance 2.5, Kling 3.0, Veo 3.1 &amp; Flux.</span>
              </div>

              <div className="space-y-1.5">
                <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">WaveSpeed AI Key</label>
                <input 
                  type="password" 
                  value={String(config.WAVESPEED_API_KEY || "")} 
                  onChange={e => updateConfig("WAVESPEED_API_KEY", e.target.value)} 
                  className="modern-input" 
                  placeholder="Optional WaveSpeed token (wsk_...)" 
                />
                <span className="text-[10px] text-zinc-500">Enables LTX-Video, Flux-1.1, and ElevenLabs audio models.</span>
              </div>

              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <label className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider">OpenAI API Key</label>
                  <a href="https://platform.openai.com/api-keys" target="_blank" rel="noreferrer" className="text-[10px] text-[#66fcf1] hover:underline flex items-center gap-0.5">Get Key <ExternalLink className="h-2.5 w-2.5" /></a>
                </div>
                <input 
                  type="password" 
                  value={String(config.OPENAI_API_KEY || "")} 
                  onChange={e => updateConfig("OPENAI_API_KEY", e.target.value)} 
                  className="modern-input" 
                  placeholder="Optional OpenAI key (sk-...)" 
                />
                <span className="text-[10px] text-zinc-500">Enables OpenAI GPT models across Quick Creator, Director &amp; Intelligence Hub.</span>
              </div>

              <div className="space-y-1.5">
                <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">OpenAI Model ID</label>
                <input 
                  type="text" 
                  value={String(config.OPENAI_MODEL || openAIDefaultModel)}
                  onChange={e => updateConfig("OPENAI_MODEL", e.target.value)} 
                  className="modern-input" 
                  placeholder={`e.g. ${openAIDefaultModel}`}
                />
                <span className="text-[10px] text-zinc-500">Any active OpenAI chat model ID (or OpenAI-compatible model). Update saved retired model IDs manually.</span>
              </div>

              <div className="space-y-1.5">
                <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Anthropic Claude API Key</label>
                <input 
                  type="password" 
                  value={String(config.ANTHROPIC_API_KEY || "")} 
                  onChange={e => updateConfig("ANTHROPIC_API_KEY", e.target.value)} 
                  className="modern-input" 
                  placeholder="Optional Claude key (sk-ant-...)" 
                />
                <span className="text-[10px] text-zinc-500">Optional frontier creative &amp; reasoning provider.</span>
              </div>

              <div className="space-y-1.5">
                <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">OpenRouter API Key</label>
                <input 
                  type="password" 
                  value={String(config.OPENROUTER_API_KEY || "")} 
                  onChange={e => updateConfig("OPENROUTER_API_KEY", e.target.value)} 
                  className="modern-input" 
                  placeholder="Optional OpenRouter key (sk-or-...)" 
                />
                <span className="text-[10px] text-zinc-500">Unified fallback router across 100+ free &amp; frontier models.</span>
              </div>
            </div>
          </div>
        </div>

        {/* FrugalGPT Local-First & Credit Guard */}
        <div className="glass-card p-6 md:p-8 space-y-6 border-[#66fcf1]/20">
          <div className="flex items-center gap-3 pb-4 border-b border-white/10">
            <div className="p-2 rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
              <Gauge className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-sm font-extrabold text-white tracking-wider uppercase">Local-First &amp; API Credit Guard (v3.0)</h2>
              <p className="text-xs text-zinc-400">Run virtually free using local Ollama models, SQLite prompt caching, and a hard cloud USD cap.</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="p-4 rounded-xl bg-black/40 border border-white/10">
              <ToggleSwitch
                checked={Boolean(config.LOCAL_FIRST_MODE)}
                onChange={(v) => updateConfig("LOCAL_FIRST_MODE", v)}
                label="Local-First Cascade (Ollama First)"
              />
              <p className="text-[11px] text-zinc-500 mt-2">Routes text &amp; agent tasks to free local Ollama first; escalates to cloud only on failure or vision.</p>
            </div>

            <div className="p-4 rounded-xl bg-black/40 border border-white/10">
              <ToggleSwitch
                checked={config.ENABLE_LLM_CACHE !== false}
                onChange={(v) => updateConfig("ENABLE_LLM_CACHE", v)}
                label="SQLite Response Cache ($0 Repeat Hits)"
              />
              <p className="text-[11px] text-zinc-500 mt-2">Caches identical prompts locally for 24h so retries and re-renders never spend extra credits.</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">API Budget Cap ($ USD)</label>
              <input
                type="number"
                step="0.05"
                min="0"
                value={typeof config.API_BUDGET_CAP_USD === "number" || typeof config.API_BUDGET_CAP_USD === "string" ? config.API_BUDGET_CAP_USD : ""}
                onChange={e => updateConfig("API_BUDGET_CAP_USD", e.target.value === "" ? "" : parseFloat(e.target.value))}
                className="modern-input"
                placeholder="e.g. 0.50 (blank = off)"
              />
              <span className="text-[10px] text-zinc-500">Auto-switches to local Ollama once reached.</span>
            </div>
            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Ollama Base URL</label>
              <input
                type="text"
                value={String(config.OLLAMA_BASE_URL || "http://localhost:11434")}
                onChange={e => updateConfig("OLLAMA_BASE_URL", e.target.value)}
                className="modern-input"
                placeholder="http://localhost:11434"
              />
            </div>
            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Ollama Local Model</label>
              <input
                type="text"
                value={String(config.OLLAMA_MODEL || "llama3")}
                onChange={e => updateConfig("OLLAMA_MODEL", e.target.value)}
                className="modern-input"
                placeholder="qwen2.5:7b or llama3"
              />
            </div>
          </div>
        </div>

        {/* Generation Engines Matrix */}
        <div className="glass-card p-6 md:p-8 space-y-6">
          <div className="flex items-center gap-3 pb-4 border-b border-white/10">
            <div className="p-2 rounded-xl bg-[#38bdf8]/10 text-[#38bdf8] border border-[#38bdf8]/20">
              <Cpu className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-sm font-extrabold text-white tracking-wider uppercase">Active Engine Selection</h2>
              <p className="text-xs text-zinc-400">Choose the default backend engine for each content generation stage.</p>
            </div>
          </div>
          
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-2">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">LLM Engine</label>
              <TabSelect options={["Gemini API", "Groq", "OpenAI", "Ollama", "WaveSpeed AI"]} value={String(config.TEXT_ENGINE || "Gemini API")} onChange={v => updateConfig("TEXT_ENGINE", v)} />
            </div>

            <div className="space-y-2">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Image Engine</label>
              <TabSelect options={["Local GPU (DreamShaper $0)", "Gemini API", "WaveSpeed AI"]} value={config.IMAGE_ENGINE || "Local GPU (DreamShaper $0)"} onChange={v => updateConfig("IMAGE_ENGINE", v)} />
            </div>

            <div className="space-y-2">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Audio TTS Engine</label>
              <TabSelect options={["Gemini API", "WaveSpeed AI"]} value={config.AUDIO_ENGINE || "Gemini API"} onChange={v => updateConfig("AUDIO_ENGINE", v)} />
            </div>

            <div className="space-y-2">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Video Engine</label>
              <TabSelect options={["WaveSpeed AI", "Vertex AI (Veo)"]} value={config.VIDEO_ENGINE || "WaveSpeed AI"} onChange={v => updateConfig("VIDEO_ENGINE", v)} />
            </div>
          </div>
          
          {/* Custom Models Sub-card */}
          <div className="mt-6 pt-6 border-t border-white/10 space-y-4">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#66fcf1]" />
              <h3 className="text-xs font-black text-white tracking-widest uppercase">WaveSpeed Model IDs</h3>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-1">
                <label className="block text-[11px] font-semibold text-zinc-400">Text Model (LLM)</label>
                <input type="text" value={config.WAVESPEED_TEXT_MODEL || ""} onChange={e => updateConfig("WAVESPEED_TEXT_MODEL", e.target.value)} className="modern-input" placeholder="meta-llama/llama-3.3-70b-instruct" />
              </div>
              <div className="space-y-1">
                <label className="block text-[11px] font-semibold text-zinc-400">Image Model</label>
                <input type="text" value={config.WAVESPEED_IMAGE_MODEL || ""} onChange={e => updateConfig("WAVESPEED_IMAGE_MODEL", e.target.value)} className="modern-input" placeholder="bytedance/seedream-v5.5" />
              </div>
              <div className="space-y-1">
                <label className="block text-[11px] font-semibold text-zinc-400">Video Model</label>
                <input type="text" value={config.WAVESPEED_VIDEO_MODEL || ""} onChange={e => updateConfig("WAVESPEED_VIDEO_MODEL", e.target.value)} className="modern-input" placeholder="alibaba/wan-3.0/text-to-video" />
              </div>
              <div className="space-y-1">
                <label className="block text-[11px] font-semibold text-zinc-400">Audio/Voice Model</label>
                <input type="text" value={config.WAVESPEED_AUDIO_MODEL || ""} onChange={e => updateConfig("WAVESPEED_AUDIO_MODEL", e.target.value)} className="modern-input" placeholder="elevenlabs/multilingual-v2" />
              </div>
            </div>
          </div>
        </div>

        {/* Global Subtitle & Caption Templates Card */}
        <div className="glass-card p-6 md:p-8 space-y-6 border-[#66fcf1]/20">
          <div className="flex items-center gap-3 pb-4 border-b border-white/10">
            <div className="p-2 rounded-xl bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/20">
              <Captions className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-sm font-extrabold text-white tracking-wider uppercase">Global Subtitle &amp; Caption Templates</h2>
              <p className="text-xs text-zinc-400">Single source of truth — automatically applied across Quick Creator, VideoFX Flow, Director &amp; all Studio exports.</p>
            </div>
          </div>

          <div className="space-y-2">
            <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Caption Template Preset</label>
            <TabSelect
              options={["Viral Pop", "Hormozi Gold", "Netflix Cinema", "Minimal Clean", "Neon Box"]}
              value={String(config.CAPTION_THEME || "Viral Pop")}
              onChange={(tpl) => {
                updateConfig("CAPTION_THEME", tpl);
                if (tpl === "Hormozi Gold") {
                  updateConfig("CAPTION_ACCENT", "Gold");
                  updateConfig("CAPTION_FONT_SIZE", 78);
                  updateConfig("CAPTION_UPPERCASE", true);
                } else if (tpl === "Netflix Cinema") {
                  updateConfig("CAPTION_ACCENT", "White");
                  updateConfig("CAPTION_FONT_SIZE", 56);
                  updateConfig("CAPTION_UPPERCASE", false);
                } else if (tpl === "Minimal Clean") {
                  updateConfig("CAPTION_ACCENT", "White");
                  updateConfig("CAPTION_FONT_SIZE", 54);
                  updateConfig("CAPTION_UPPERCASE", false);
                } else if (tpl === "Neon Box") {
                  updateConfig("CAPTION_ACCENT", "Cyan");
                  updateConfig("CAPTION_FONT_SIZE", 68);
                  updateConfig("CAPTION_UPPERCASE", true);
                } else {
                  updateConfig("CAPTION_ACCENT", "Cyan");
                  updateConfig("CAPTION_FONT_SIZE", 72);
                  updateConfig("CAPTION_UPPERCASE", true);
                }
              }}
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4">
            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Font Family</label>
              <select
                value={String(config.CAPTION_FONT || "Segoe UI Black")}
                onChange={(e) => updateConfig("CAPTION_FONT", e.target.value)}
                className="modern-select"
              >
                {["Segoe UI Black", "Arial Black", "Impact", "Montserrat", "Georgia", "Calibri", "Consolas"].map((f) => (
                  <option key={f} value={f} className="bg-[#0b0f17] text-white">{f}</option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Font Size ({String(config.CAPTION_FONT_SIZE || 72)}px)</label>
              <input
                type="number"
                min={32}
                max={120}
                value={Number(config.CAPTION_FONT_SIZE || 72)}
                onChange={(e) => updateConfig("CAPTION_FONT_SIZE", Number(e.target.value) || 72)}
                className="modern-input"
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Highlight Accent</label>
              <select
                value={String(config.CAPTION_ACCENT || "Cyan")}
                onChange={(e) => updateConfig("CAPTION_ACCENT", e.target.value)}
                className="modern-select"
              >
                {["Cyan", "Gold", "Emerald", "Rose", "White"].map((a) => (
                  <option key={a} value={a} className="bg-[#0b0f17] text-white">{a}</option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Position</label>
              <select
                value={String(config.CAPTION_POSITION || "Bottom")}
                onChange={(e) => updateConfig("CAPTION_POSITION", e.target.value)}
                className="modern-select"
              >
                {["Bottom", "Center", "Top"].map((p) => (
                  <option key={p} value={p} className="bg-[#0b0f17] text-white">{p}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-center">
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label className="block text-[11px] font-bold text-zinc-300 uppercase tracking-wider">Words Per Chunk</label>
                <select
                  value={Number(config.CAPTION_WORDS_PER_GROUP || 3)}
                  onChange={(e) => updateConfig("CAPTION_WORDS_PER_GROUP", Number(e.target.value))}
                  className="modern-select"
                >
                  {[2, 3, 4, 5].map((n) => (
                    <option key={n} value={n} className="bg-[#0b0f17] text-white">{n} Words</option>
                  ))}
                </select>
              </div>
              <div className="p-3 rounded-xl bg-black/40 border border-white/10 flex items-center">
                <ToggleSwitch
                  checked={config.CAPTION_UPPERCASE !== false}
                  onChange={(v) => updateConfig("CAPTION_UPPERCASE", v)}
                  label="ALL CAPS"
                />
              </div>
            </div>

            {/* Live Caption Template Preview */}
            <div className="rounded-xl bg-[#05070b] border border-white/10 p-4 flex flex-col items-center justify-center min-h-[82px]">
              <span className="text-[9px] font-mono uppercase tracking-widest text-zinc-500 mb-1.5">
                Live Template Preview · {String(config.CAPTION_THEME || "Viral Pop")}
              </span>
              <div
                style={{
                  fontFamily: String(config.CAPTION_FONT || "Segoe UI Black"),
                  fontSize: `${Math.max(16, Math.min(28, Math.round(Number(config.CAPTION_FONT_SIZE || 72) * 0.32)))}px`,
                }}
                className={`font-black tracking-wide text-center px-3 py-1 rounded ${
                  String(config.CAPTION_THEME) === "Neon Box" ? "bg-black/85 border border-white/15" : ""
                }`}
              >
                <span className="text-white">{config.CAPTION_UPPERCASE !== false ? "CINEMA " : "Cinema "}</span>
                <span
                  style={{
                    color:
                      config.CAPTION_ACCENT === "Gold"
                        ? "#fbbf24"
                        : config.CAPTION_ACCENT === "Emerald"
                          ? "#34d399"
                          : config.CAPTION_ACCENT === "Rose"
                            ? "#fb7185"
                            : config.CAPTION_ACCENT === "White"
                              ? "#ffffff"
                              : "#66fcf1",
                  }}
                >
                  {config.CAPTION_UPPERCASE !== false ? "CAPTIONS " : "Captions "}
                </span>
                <span className="text-white">{config.CAPTION_UPPERCASE !== false ? "LIVE" : "Live"}</span>
              </div>
            </div>
          </div>
        </div>

        {/* Support & Community Card (Cinema Obsidian Subtle) */}
        <div className="glass-card p-6 md:p-7 border-white/[0.09] flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="p-3 rounded-xl bg-amber-400/15 text-amber-300 border border-amber-400/25">
              <Coffee className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-sm font-bold text-white flex items-center gap-2">
                Support the Open-Source Studio
                <Heart className="h-3.5 w-3.5 text-amber-300 fill-amber-300/30" />
              </h3>
              <p className="text-xs text-zinc-400 mt-0.5">
                If AI Content Studio accelerates your workflow, consider supporting ongoing development.
              </p>
            </div>
          </div>

          <a 
            href="https://buymeacoffee.com/naqash" 
            target="_blank" 
            rel="noopener noreferrer"
            className="btn-secondary !w-auto px-4 py-2.5 text-xs font-bold hover:border-amber-400/40 hover:text-amber-300 shrink-0 whitespace-nowrap"
          >
            <Coffee className="h-4 w-4 text-amber-300" />
            buymeacoffee.com/naqash
          </a>
        </div>

        {/* Floating Bottom Bar */}
        <div className="flex justify-end pt-2">
          <button 
            type="submit" 
            disabled={contextStatus === "saving"}
            className="btn-primary !w-auto px-8 py-3.5 text-sm font-black shadow-[0_0_25px_rgba(102,252,241,0.35)]"
          >
            <Save className="h-4 w-4 stroke-[2.5]" /> Save Configuration
          </button>
        </div>
      </form>
    </div>
  );
}