"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, API_BASE_URL } from "@/lib/api";
import { saveStudioHandoff } from "@/lib/handoff";
import {
  type LucideIcon,
  Brain,
  TrendingUp,
  Search,
  Sparkles,
  Image as ImageIcon,
  Share2,
  Cpu,
  ExternalLink,
  CheckCircle2,
  Copy,
  RefreshCw,
  Wrench,
  BarChart3,
  Plus,
} from "lucide-react";

interface TrendOpportunity {
  title: string;
  opportunity_score: number;
  why_it_works: string;
  grounded: boolean;
  velocity_score: number;
  competition_estimate: string;
  source_url?: string | null;
}
interface ResearchLedger {
  summary: string;
  facts_ledger: { claim: string; source_reference: string; confidence: number; source_url?: string | null }[];
}
interface PackagingBundle {
  title_variants: { title: string; angle: string; predicted_ctr_score: number }[];
  youtube_description?: string;
  pinned_comment: string;
  thumbnail_concepts: { concept_name: string; overlay_text: string; predicted_ctr_score: number; visual_prompt: string; why_it_clicks: string }[];
}
interface OmnichannelPack {
  youtube_chapters?: string[];
  x_thread: string[];
  linkedin_post: string;
  short_hooks: string[];
  newsletter_summary: string;
  instagram_caption: string;
}
interface ChannelBrain {
  snapshots_analyzed: number;
  avg_ctr: number;
  avg_retention: number;
  winning_rules: string[];
}
interface ModelTelemetry {
  hardware_encoder: string;
  cache_hits: number;
  total_calls: number;
  total_estimated_cost_usd: number;
  providers: { key: string; name: string; model: string; multimodal: boolean; search_grounding: boolean; available: boolean }[];
}
interface MCPTool { name: string; category: string; description: string }
interface BotBridge {
  antigravity_mcp_json: unknown;
  openapi_schema_url: string;
  chatgpt_actions_instructions: string;
  grok_muse_webhook_curl: string;
}

type TabId = "trends" | "packaging" | "omnichannel" | "brain" | "telemetry";

export default function IntelligenceHubPage() {
  const router = useRouter();
  const [activeTab, setActiveTab] = useState<TabId>("trends");
  const [scanningTrends, setScanningTrends] = useState(false);
  const [researching, setResearching] = useState(false);
  const [loadingPackaging, setLoadingPackaging] = useState(false);
  const [loadingRepurpose, setLoadingRepurpose] = useState(false);
  const [savingSnapshot, setSavingSnapshot] = useState(false);
  const [error, setError] = useState("");
  const [copiedKey, setCopiedKey] = useState("");

  // Trends & Research
  const [niche, setNiche] = useState("AI & Technology");
  const [region, setRegion] = useState("Global");
  const [trends, setTrends] = useState<TrendOpportunity[]>([]);
  const [researchTopic, setResearchTopic] = useState("");
  const [researchLedger, setResearchLedger] = useState<ResearchLedger | null>(null);

  // Packaging & Thumbnail Lab
  const [pkgTopic, setPkgTopic] = useState("");
  const [pkgNiche, setPkgNiche] = useState("Tech & AI");
  const [pkgSummary, setPkgSummary] = useState("");
  const [packaging, setPackaging] = useState<PackagingBundle | null>(null);

  // Omnichannel 1-to-10 Factory
  const [omniTopic, setOmniTopic] = useState("");
  const [omniScript, setOmniScript] = useState("");
  const [omniPack, setOmniPack] = useState<OmnichannelPack | null>(null);

  // Channel Performance Brain
  const [brain, setBrain] = useState<ChannelBrain | null>(null);
  const [snapTitle, setSnapTitle] = useState("");
  const [snapViews, setSnapViews] = useState("15000");
  const [snapCtr, setSnapCtr] = useState("8.4");
  const [snapRet, setSnapRet] = useState("68");
  const [snapStyle, setSnapStyle] = useState("Cinematic Documentary");

  // Telemetry & MCP
  const [telemetry, setTelemetry] = useState<ModelTelemetry | null>(null);
  const [mcpTools, setMcpTools] = useState<MCPTool[]>([]);
  const [botBridge, setBotBridge] = useState<BotBridge | null>(null);

  const copyText = (key: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(""), 1600);
  };

  const loadTelemetryAndBrain = async () => {
    try {
      const [telRes, mcpRes, brainRes, bridgeRes] = await Promise.all([
        apiFetch(`${API_BASE_URL}/api/intelligence/telemetry`),
        apiFetch(`${API_BASE_URL}/api/intelligence/mcp/tools`),
        apiFetch(`${API_BASE_URL}/api/intelligence/brain`),
        apiFetch(`${API_BASE_URL}/api/intelligence/bot-bridge`),
      ]);
      if (telRes.ok) setTelemetry(await telRes.json());
      if (mcpRes.ok) {
        const d = await mcpRes.json();
        setMcpTools(d.tools || []);
      }
      if (brainRes.ok) setBrain(await brainRes.json());
      if (bridgeRes.ok) setBotBridge(await bridgeRes.json());
    } catch {
      // Non-blocking initial load
    }
  };

  useEffect(() => {
    const timer = window.setTimeout(loadTelemetryAndBrain, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const runTrends = async () => {
    setScanningTrends(true);
    setError("");
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/intelligence/trends`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ niche, region, count: 4, live_grounding: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to scan trends");
      const sorted = [...(data.opportunities || [])].sort(
        (a: TrendOpportunity, b: TrendOpportunity) => (b.opportunity_score || 0) - (a.opportunity_score || 0)
      );
      setTrends(sorted);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Trend discovery failed");
    } finally {
      setScanningTrends(false);
    }
  };

  const runResearch = async (topicOverride?: string) => {
    const target = (topicOverride ?? researchTopic).trim();
    if (!target) return;
    setResearchTopic(target);
    setResearching(true);
    setError("");
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/intelligence/research`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic: target, live_grounding: true }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Research failed");
      setResearchLedger(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Research failed");
    } finally {
      setResearching(false);
    }
  };

  const runPackaging = async () => {
    if (!pkgTopic.trim()) return;
    setLoadingPackaging(true);
    setError("");
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/intelligence/packaging`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic: pkgTopic,
          niche: pkgNiche,
          script_summary: pkgSummary,
          platform: "YouTube",
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Packaging failed");
      const sortedBundle: PackagingBundle = {
        ...data,
        title_variants: [...(data.title_variants || [])].sort(
          (a, b) => (b.predicted_ctr_score || 0) - (a.predicted_ctr_score || 0)
        ),
        thumbnail_concepts: [...(data.thumbnail_concepts || [])].sort(
          (a, b) => (b.predicted_ctr_score || 0) - (a.predicted_ctr_score || 0)
        ),
      };
      setPackaging(sortedBundle);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Packaging failed");
    } finally {
      setLoadingPackaging(false);
    }
  };

  const runRepurpose = async () => {
    if (!omniTopic.trim() || !omniScript.trim()) return;
    setLoadingRepurpose(true);
    setError("");
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/intelligence/repurpose`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic: omniTopic, script_text: omniScript }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Repurpose failed");
      setOmniPack(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Omnichannel repurposing failed");
    } finally {
      setLoadingRepurpose(false);
    }
  };

  const saveSnapshot = async () => {
    if (!snapTitle.trim()) return;
    setSavingSnapshot(true);
    setError("");
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/intelligence/brain/snapshot`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          platform: "youtube",
          video_id: `vid_${Date.now()}`,
          title: snapTitle,
          views: parseInt(snapViews || "0", 10),
          ctr: parseFloat(snapCtr || "0"),
          avg_retention: parseFloat(snapRet || "0"),
          style: snapStyle,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to record snapshot");
      setBrain(data.brain);
      setSnapTitle("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Snapshot save failed");
    } finally {
      setSavingSnapshot(false);
    }
  };

  const tabs: { id: TabId; label: string; icon: LucideIcon }[] = [
    { id: "trends", label: "Trends & Research", icon: TrendingUp },
    { id: "packaging", label: "Thumbnail Lab", icon: ImageIcon },
    { id: "omnichannel", label: "Omnichannel 1→10", icon: Share2 },
    { id: "brain", label: "Channel Brain", icon: Brain },
    { id: "telemetry", label: "Models & MCP", icon: Cpu },
  ];

  return (
    <div className="max-w-6xl mx-auto space-y-6 pb-12">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-white/[0.07]">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold uppercase tracking-widest mb-2">
            <Brain className="h-3 w-3" /> Autonomous Intelligence Engine
          </div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">AI Intelligence Hub</h1>
            <span className="px-2 py-0.5 rounded-md bg-[#66fcf1]/15 border border-[#66fcf1]/40 text-xs font-mono font-bold text-[#66fcf1]">
              v3.0
            </span>
          </div>
          <p className="text-zinc-400 mt-1 text-sm">
            Live web-grounded research, CTR thumbnail lab, 1-to-10 omnichannel factory, and closed-loop channel learning.
          </p>
        </div>

        {telemetry && (
          <div className="flex flex-wrap items-center gap-3 text-xs bg-zinc-900/80 border border-white/10 rounded-xl px-4 py-2.5">
            <span className="text-zinc-400">
              Encoder: <strong className="text-[#66fcf1] font-mono">{telemetry.hardware_encoder}</strong>
            </span>
            <span className="text-zinc-600">•</span>
            <span className="text-zinc-400">
              Cache Hits: <strong className="text-emerald-400">{telemetry.cache_hits ?? 0}</strong>
            </span>
            <span className="text-zinc-600">•</span>
            <span className="text-zinc-400">
              Calls: <strong className="text-white">{telemetry.total_calls}</strong>
            </span>
            <span className="text-zinc-600">•</span>
            <span className="text-zinc-400">
              Est. Cost: <strong className="text-emerald-400">${telemetry.total_estimated_cost_usd}</strong>
            </span>
          </div>
        )}
      </div>

      {/* Tab Bar */}
      <div className="flex flex-wrap lg:flex-nowrap gap-1.5 bg-[#0c0c0e] p-1.5 rounded-xl border border-white/[0.08]">
        {tabs.map((t) => {
          const Icon = t.icon;
          const active = activeTab === t.id;
          return (
            <button
              key={t.id}
              onClick={() => {
                setActiveTab(t.id);
                setError("");
                if (t.id === "telemetry" || t.id === "brain") loadTelemetryAndBrain();
              }}
              className={`flex-1 flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                active
                  ? "bg-zinc-100 text-zinc-950 font-semibold"
                  : "text-zinc-400 hover:text-white hover:bg-white/[0.05]"
              }`}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs font-medium">
          {error}
        </div>
      )}

      {/* TAB 1: GROUNDED TRENDS & RESEARCH */}
      {activeTab === "trends" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="glass-card p-6 space-y-4">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <TrendingUp className="h-5 w-5 text-[#66fcf1]" /> Live Grounded Trend Scanner
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input
                value={niche}
                onChange={(e) => setNiche(e.target.value)}
                placeholder="Niche (e.g. AI Agents, Finance)"
                className="bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
              />
              <input
                value={region}
                onChange={(e) => setRegion(e.target.value)}
                placeholder="Region (e.g. Global, US, Pakistan)"
                className="bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
              />
            </div>
            <button
              onClick={runTrends}
              disabled={scanningTrends}
              className="w-full py-2.5 rounded-xl bg-[#66fcf1] text-black font-bold text-sm hover:bg-[#45f3e5] transition-all flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {scanningTrends ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              Scan Live Breakout Opportunities
            </button>

            <div className="space-y-3 pt-2">
              {trends.map((item, idx) => (
                <div key={idx} className="p-4 rounded-xl bg-black/40 border border-white/10 space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-bold text-white">{item.title}</h3>
                    <span className="px-2 py-0.5 rounded-md bg-emerald-500/20 text-emerald-300 text-[11px] font-black shrink-0">
                      {item.opportunity_score}/100
                    </span>
                  </div>
                  <p className="text-xs text-zinc-400">{item.why_it_works}</p>
                  <div className="flex items-center justify-between pt-1">
                    <div className="flex flex-wrap items-center gap-2 text-[10px] text-zinc-500">
                      {item.grounded && (
                        <span className="px-1.5 py-0.5 rounded bg-[#66fcf1]/15 text-[#66fcf1] font-bold whitespace-nowrap shrink-0">
                          LIVE GROUNDED
                        </span>
                      )}
                      <span>Velocity: {item.velocity_score}</span>
                      <span>Comp: {item.competition_estimate}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      {item.source_url && (
                        <a
                          href={item.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-[11px] text-[#66fcf1] hover:underline flex items-center gap-1"
                        >
                          Source <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                      <button
                        onClick={() => runResearch(item.title)}
                        className="text-[11px] px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20 text-white font-medium whitespace-nowrap"
                      >
                        Research
                      </button>
                      <button
                        onClick={() => {
                          saveStudioHandoff({ topic: item.title, source: "intelligence_hub" });
                          router.push("/director");
                        }}
                        className="text-[11px] px-2.5 py-1 rounded-lg bg-zinc-100 hover:bg-zinc-200 text-zinc-950 font-semibold whitespace-nowrap"
                      >
                        Direct →
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="glass-card p-6 space-y-4">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <Search className="h-5 w-5 text-[#66fcf1]" /> Cited Fact Research Ledger
            </h2>
            <div className="flex gap-2">
              <input
                value={researchTopic}
                onChange={(e) => setResearchTopic(e.target.value)}
                placeholder="Topic to research & cite..."
                className="flex-1 bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
              />
              <button
                onClick={() => runResearch()}
                disabled={researching || !researchTopic.trim()}
                className="px-4 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white font-bold text-xs disabled:opacity-50 flex items-center gap-1.5 whitespace-nowrap"
              >
                {researching ? <RefreshCw className="h-3.5 w-3.5 animate-spin" /> : null}
                {researching ? "Verifying..." : "Verify"}
              </button>
            </div>

            {researchLedger && (
              <div className="space-y-4 pt-2">
                <div className="p-4 rounded-xl bg-black/40 border border-white/10">
                  <div className="text-[10px] uppercase tracking-wider text-[#66fcf1] font-bold mb-1">
                    Executive Summary
                  </div>
                  <p className="text-xs text-zinc-200 leading-relaxed">{researchLedger.summary}</p>
                </div>

                <div className="space-y-2">
                  <div className="text-xs font-bold text-zinc-400">Verified Claims</div>
                  {(researchLedger.facts_ledger || []).map((f, i) => (
                    <div key={i} className="p-3 rounded-xl bg-black/30 border border-white/5 text-xs space-y-1">
                      <div className="text-white font-medium">{f.claim}</div>
                      <div className="flex items-center justify-between text-[11px] text-zinc-400">
                        <span>Source: {f.source_reference} ({f.confidence}% confidence)</span>
                        {f.source_url && (
                          <a href={f.source_url} target="_blank" rel="noreferrer" className="text-[#66fcf1] hover:underline">
                            Open Link
                          </a>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: PACKAGING & THUMBNAIL LAB */}
      {activeTab === "packaging" && (
        <div className="glass-card p-6 space-y-5">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              value={pkgTopic}
              onChange={(e) => setPkgTopic(e.target.value)}
              placeholder="Video topic (e.g. Why Quantum Chips Change AI)"
              className="md:col-span-2 bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
            />
            <input
              value={pkgNiche}
              onChange={(e) => setPkgNiche(e.target.value)}
              placeholder="Niche"
              className="bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
            />
          </div>
          <textarea
            value={pkgSummary}
            onChange={(e) => setPkgSummary(e.target.value)}
            rows={2}
            placeholder="Optional script summary or angle..."
            className="w-full bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
          />
          <button
            onClick={runPackaging}
            disabled={loadingPackaging || !pkgTopic.trim()}
            className="px-6 py-2.5 rounded-xl bg-[#66fcf1] text-black font-bold text-sm hover:bg-[#45f3e5] disabled:opacity-50"
          >
            {loadingPackaging ? "Designing Packaging..." : "Generate A/B Titles & Thumbnail Concepts"}
          </button>

          {packaging && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 pt-3">
              <div className="space-y-3">
                <h3 className="text-sm font-bold text-white">A/B Title Variants (CTR Ranked)</h3>
                {(packaging.title_variants || []).map((tv, idx) => (
                  <div key={idx} className="p-3.5 rounded-xl bg-black/40 border border-white/10 flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-sm font-bold text-white">{tv.title}</div>
                      <div className="text-[11px] text-zinc-400">Angle: {tv.angle}</div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className="px-2.5 py-1 rounded-lg bg-emerald-500/20 text-emerald-300 text-xs font-black">
                        CTR {tv.predicted_ctr_score}
                      </span>
                      <button
                        onClick={() => copyText(`tv_${idx}`, tv.title)}
                        className="text-xs text-zinc-400 hover:text-white px-2 py-1 rounded-md bg-white/5 hover:bg-white/10 flex items-center gap-1"
                      >
                        <Copy className="h-3 w-3" /> {copiedKey === `tv_${idx}` ? "Copied" : "Copy"}
                      </button>
                    </div>
                  </div>
                ))}
                <div className="p-3.5 rounded-xl bg-black/30 border border-white/10 text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-[#66fcf1]">Pinned Comment Hook</span>
                    <button onClick={() => copyText("pin", packaging.pinned_comment || "")} className="text-zinc-400 hover:text-white flex items-center gap-1">
                      <Copy className="h-3 w-3" /> {copiedKey === "pin" ? "Copied" : "Copy"}
                    </button>
                  </div>
                  <p className="text-zinc-300">{packaging.pinned_comment}</p>
                </div>
                {packaging.youtube_description && (
                  <div className="p-3.5 rounded-xl bg-black/30 border border-white/10 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-[#66fcf1]">YouTube SEO Description</span>
                      <button onClick={() => copyText("ytdesc", packaging.youtube_description || "")} className="text-zinc-400 hover:text-white flex items-center gap-1">
                        <Copy className="h-3 w-3" /> {copiedKey === "ytdesc" ? "Copied" : "Copy"}
                      </button>
                    </div>
                    <p className="text-zinc-300 whitespace-pre-line">{packaging.youtube_description}</p>
                  </div>
                )}
              </div>

              <div className="space-y-3">
                <h3 className="text-sm font-bold text-white">Thumbnail Concepts (CTR Ranked)</h3>
                {(packaging.thumbnail_concepts || []).map((tc, idx) => (
                  <div key={idx} className="p-4 rounded-xl bg-black/40 border border-white/10 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-black text-[#66fcf1] uppercase">{tc.concept_name}</span>
                      <div className="flex items-center gap-2">
                        <span className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300 text-[11px] font-bold">
                          Overlay: &ldquo;{tc.overlay_text}&rdquo; • CTR {tc.predicted_ctr_score}
                        </span>
                        <button
                          onClick={() => copyText(`tc_${idx}`, tc.visual_prompt)}
                          className="text-[11px] text-zinc-400 hover:text-white px-2 py-0.5 rounded bg-white/5 hover:bg-white/10 flex items-center gap-1"
                        >
                          <Copy className="h-3 w-3" /> {copiedKey === `tc_${idx}` ? "Copied" : "Copy"}
                        </button>
                      </div>
                    </div>
                    <p className="text-xs text-zinc-200">{tc.visual_prompt}</p>
                    <p className="text-[11px] text-zinc-400">Why it clicks: {tc.why_it_clicks}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: 1-TO-10 OMNICHANNEL FACTORY */}
      {activeTab === "omnichannel" && (
        <div className="glass-card p-6 space-y-4">
          <input
            value={omniTopic}
            onChange={(e) => setOmniTopic(e.target.value)}
            placeholder="Video title or topic"
            className="w-full bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
          />
          <textarea
            value={omniScript}
            onChange={(e) => setOmniScript(e.target.value)}
            rows={5}
            placeholder="Paste your video script or transcript here to transform into Shorts hooks, X thread, LinkedIn post, Newsletter, and IG caption..."
            className="w-full bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
          />
          <button
            onClick={runRepurpose}
            disabled={loadingRepurpose || !omniTopic.trim() || !omniScript.trim()}
            className="px-6 py-2.5 rounded-xl bg-[#66fcf1] text-black font-bold text-sm hover:bg-[#45f3e5] disabled:opacity-50"
          >
            {loadingRepurpose ? "Generating Omnichannel Pack..." : "Generate 1-to-10 Content Pack"}
          </button>

          {omniPack && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
              <div className="p-4 rounded-xl bg-black/40 border border-white/10 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#66fcf1]">X / Twitter Thread</span>
                  <button onClick={() => copyText("x", (omniPack.x_thread || []).join("\n\n"))} className="text-xs text-zinc-400 hover:text-white flex items-center gap-1">
                    <Copy className="h-3.5 w-3.5" /> {copiedKey === "x" ? "Copied" : "Copy"}
                  </button>
                </div>
                {(omniPack.x_thread || []).map((t: string, i: number) => (
                  <p key={i} className="text-xs text-zinc-200 border-l-2 border-[#66fcf1]/40 pl-2.5">{t}</p>
                ))}
              </div>

              <div className="p-4 rounded-xl bg-black/40 border border-white/10 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#66fcf1]">LinkedIn Authority Post</span>
                  <button onClick={() => copyText("li", omniPack.linkedin_post || "")} className="text-xs text-zinc-400 hover:text-white flex items-center gap-1">
                    <Copy className="h-3.5 w-3.5" /> {copiedKey === "li" ? "Copied" : "Copy"}
                  </button>
                </div>
                <p className="text-xs text-zinc-200 whitespace-pre-line">{omniPack.linkedin_post}</p>
              </div>

              <div className="p-4 rounded-xl bg-black/40 border border-white/10 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#66fcf1]">Vertical Short Hooks (3s)</span>
                  <button onClick={() => copyText("hooks", (omniPack.short_hooks || []).join("\n"))} className="text-xs text-zinc-400 hover:text-white flex items-center gap-1">
                    <Copy className="h-3.5 w-3.5" /> {copiedKey === "hooks" ? "Copied" : "Copy"}
                  </button>
                </div>
                <ul className="list-disc pl-4 space-y-1 text-xs text-zinc-200">
                  {(omniPack.short_hooks || []).map((h: string, i: number) => <li key={i}>{h}</li>)}
                </ul>
              </div>

              <div className="p-4 rounded-xl bg-black/40 border border-white/10 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold text-[#66fcf1]">Newsletter & IG Caption</span>
                  <button onClick={() => copyText("news", `${omniPack.newsletter_summary || ""}\n\n${omniPack.instagram_caption || ""}`)} className="text-xs text-zinc-400 hover:text-white flex items-center gap-1">
                    <Copy className="h-3.5 w-3.5" /> {copiedKey === "news" ? "Copied" : "Copy"}
                  </button>
                </div>
                <p className="text-xs text-zinc-200 whitespace-pre-line">{omniPack.newsletter_summary}</p>
                <p className="text-xs text-zinc-400 pt-1 whitespace-pre-line">{omniPack.instagram_caption}</p>
              </div>

              {omniPack.youtube_chapters && omniPack.youtube_chapters.length > 0 && (
                <div className="md:col-span-2 p-4 rounded-xl bg-black/40 border border-white/10 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-[#66fcf1]">YouTube Chapters</span>
                    <button onClick={() => copyText("chap", (omniPack.youtube_chapters || []).join("\n"))} className="text-xs text-zinc-400 hover:text-white flex items-center gap-1">
                      <Copy className="h-3.5 w-3.5" /> {copiedKey === "chap" ? "Copied" : "Copy"}
                    </button>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                    {omniPack.youtube_chapters.map((ch: string, i: number) => (
                      <div key={i} className="text-xs font-mono text-zinc-200 bg-white/[0.03] border border-white/[0.06] rounded-lg px-3 py-1.5">
                        {ch}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 4: CHANNEL PERFORMANCE BRAIN */}
      {activeTab === "brain" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="glass-card p-6 space-y-4">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <BarChart3 className="h-5 w-5 text-[#66fcf1]" /> Record Video Performance Snapshot
            </h2>
            <p className="text-xs text-zinc-400">
              Feed real YouTube/TikTok CTR & retention metrics into your Channel Brain so every future script & hook automatically adapts to what wins.
            </p>
            <input
              value={snapTitle}
              onChange={(e) => setSnapTitle(e.target.value)}
              placeholder="Published Video Title"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
            />
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="text-[10px] text-zinc-400 uppercase font-bold">Views</label>
                <input value={snapViews} onChange={(e) => setSnapViews(e.target.value)} className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white" />
              </div>
              <div>
                <label className="text-[10px] text-zinc-400 uppercase font-bold">CTR (%)</label>
                <input value={snapCtr} onChange={(e) => setSnapCtr(e.target.value)} className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white" />
              </div>
              <div>
                <label className="text-[10px] text-zinc-400 uppercase font-bold">Retention (%)</label>
                <input value={snapRet} onChange={(e) => setSnapRet(e.target.value)} className="w-full bg-black/50 border border-white/10 rounded-xl px-3 py-2 text-sm text-white" />
              </div>
            </div>
            <input
              value={snapStyle}
              onChange={(e) => setSnapStyle(e.target.value)}
              placeholder="Style used (e.g. Cinematic Documentary)"
              className="w-full bg-black/50 border border-white/10 rounded-xl px-3.5 py-2.5 text-sm text-white"
            />
            <button
              onClick={saveSnapshot}
              disabled={savingSnapshot || !snapTitle.trim()}
              className="w-full py-2.5 rounded-xl bg-[#66fcf1] text-black font-bold text-sm hover:bg-[#45f3e5] flex items-center justify-center gap-2 disabled:opacity-50"
            >
              <Plus className="h-4 w-4" /> {savingSnapshot ? "Training..." : "Train Channel Brain"}
            </button>
          </div>

          <div className="glass-card p-6 space-y-4">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <Brain className="h-5 w-5 text-[#66fcf1]" /> Active Learned Rules
            </h2>
            {brain ? (
              <div className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-center">
                  <div className="p-3 rounded-xl bg-black/40 border border-white/10">
                    <div className="text-xl font-black text-white">{brain.snapshots_analyzed}</div>
                    <div className="text-[10px] text-zinc-400 uppercase">Videos Analyzed</div>
                  </div>
                  <div className="p-3 rounded-xl bg-black/40 border border-white/10">
                    <div className="text-xl font-black text-[#66fcf1]">{brain.avg_ctr}%</div>
                    <div className="text-[10px] text-zinc-400 uppercase">Avg CTR</div>
                  </div>
                  <div className="p-3 rounded-xl bg-black/40 border border-white/10">
                    <div className="text-xl font-black text-emerald-400">{brain.avg_retention}%</div>
                    <div className="text-[10px] text-zinc-400 uppercase">Avg Retention</div>
                  </div>
                </div>
                <div className="space-y-2">
                  {(brain.winning_rules || []).length > 0 ? (
                    brain.winning_rules.map((r: string, i: number) => (
                      <div key={i} className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-200 flex items-start gap-2">
                        <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-emerald-400" />
                        <span>{r}</span>
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-zinc-500">Record your first published video snapshot to activate closed-loop learning.</p>
                  )}
                </div>
              </div>
            ) : (
              <p className="text-xs text-zinc-500">Loading Channel Brain...</p>
            )}
          </div>
        </div>
      )}

      {/* TAB 5: TELEMETRY, GPU & MCP TOOLS */}
      {activeTab === "telemetry" && (
        <div className="space-y-6">
          {/* 1-Click Plug-and-Play External Bot Bridge */}
          {botBridge && (
            <div className="glass-card p-6 space-y-4 border-[#66fcf1]/25">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-white/[0.07]">
                <div>
                  <h2 className="text-base font-extrabold text-white flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-[#66fcf1]" /> 1-Click External Bot Bridge (Antigravity • ChatGPT • Grok • Muse AI)
                  </h2>
                  <p className="text-xs text-zinc-400 mt-0.5">
                    Copy any ready-made config below to let external AI bots run AI Content Studio autonomously.
                  </p>
                </div>
                <span className="px-2.5 py-1 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 font-mono text-[10.5px] font-bold">
                  MCP + OpenAPI + Webhook Ready
                </span>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <div className="p-4 rounded-xl bg-[#05070b] border border-white/[0.07] space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-zinc-100">Antigravity / Claude MCP</span>
                    <button
                      onClick={() => copyText("mcp_cfg", JSON.stringify(botBridge.antigravity_mcp_json, null, 2))}
                      className="text-[11px] text-zinc-300 hover:text-white flex items-center gap-1 whitespace-nowrap shrink-0"
                    >
                      <Copy className="h-3 w-3" /> {copiedKey === "mcp_cfg" ? "Copied" : "Copy JSON"}
                    </button>
                  </div>
                  <pre className="text-[10px] font-mono text-zinc-400 overflow-x-auto max-h-32 leading-relaxed">
                    {JSON.stringify(botBridge.antigravity_mcp_json, null, 2)}
                  </pre>
                </div>

                <div className="p-4 rounded-xl bg-[#05070b] border border-white/[0.07] space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-zinc-100">ChatGPT Custom GPT Actions</span>
                    <button
                      onClick={() => copyText("openapi", botBridge.openapi_schema_url)}
                      className="text-[11px] text-zinc-300 hover:text-white flex items-center gap-1 whitespace-nowrap shrink-0"
                    >
                      <Copy className="h-3 w-3" /> {copiedKey === "openapi" ? "Copied" : "Copy URL"}
                    </button>
                  </div>
                  <div className="text-[10.5px] font-mono text-white bg-white/[0.04] px-2.5 py-1.5 rounded-lg break-all">
                    {botBridge.openapi_schema_url}
                  </div>
                  <p className="text-[11px] text-zinc-400 leading-relaxed">{botBridge.chatgpt_actions_instructions}</p>
                </div>

                <div className="p-4 rounded-xl bg-[#05070b] border border-white/[0.07] space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-zinc-100">Grok / Muse AI 1-Call Webhook</span>
                    <button
                      onClick={() => copyText("curl", botBridge.grok_muse_webhook_curl)}
                      className="text-[11px] text-zinc-300 hover:text-white flex items-center gap-1 whitespace-nowrap shrink-0"
                    >
                      <Copy className="h-3 w-3" /> {copiedKey === "curl" ? "Copied" : "Copy cURL"}
                    </button>
                  </div>
                  <pre className="text-[10px] font-mono text-zinc-400 overflow-x-auto max-h-32 leading-relaxed">
                    {botBridge.grok_muse_webhook_curl}
                  </pre>
                </div>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="glass-card p-6 space-y-4">
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <Cpu className="h-5 w-5 text-[#66fcf1]" /> Model Gateway v3 Providers
            </h2>
            <div className="space-y-2">
              {(telemetry?.providers || []).map((p) => (
                <div key={p.key} className="p-3 rounded-xl bg-black/40 border border-white/10 flex items-center justify-between text-xs">
                  <div>
                    <div className="font-bold text-white">{p.name}</div>
                    <div className="text-[11px] text-zinc-400 font-mono">{p.model}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    {p.multimodal && <span className="px-1.5 py-0.5 rounded bg-purple-500/20 text-purple-300 text-[10px] font-bold">VISION</span>}
                    {p.search_grounding && <span className="px-1.5 py-0.5 rounded bg-sky-500/20 text-sky-300 text-[10px] font-bold">SEARCH</span>}
                    <span className={`px-2 py-0.5 rounded text-[10px] font-black ${p.available ? "bg-emerald-500/20 text-emerald-300" : "bg-zinc-800 text-zinc-500"}`}>
                      {p.available ? "READY" : "NOT SET"}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="glass-card p-6 space-y-4">
            <h2 className="text-base font-bold text-white flex items-center gap-2 whitespace-nowrap">
              <Wrench className="h-5 w-5 text-[#66fcf1] shrink-0" /> MCP Studio Tools ({mcpTools.length})
            </h2>
            <div className="space-y-2">
              {mcpTools.map((tool) => (
                <div key={tool.name} className="p-3 rounded-xl bg-black/40 border border-white/10 space-y-1 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white font-mono">{tool.name}</span>
                    <span className="px-2 py-0.5 rounded bg-white/10 text-zinc-300 text-[10px] uppercase">{tool.category}</span>
                  </div>
                  <p className="text-zinc-400 text-[11px]">{tool.description}</p>
                </div>
              ))}
            </div>
          </div>
          </div>
        </div>
      )}
    </div>
  );
}
