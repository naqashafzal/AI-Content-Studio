"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, API_BASE_URL } from "@/lib/api";
import { saveStudioHandoff, consumeStudioHandoff } from "@/lib/handoff";
import {
  Activity,
  Sparkles,
  AlertTriangle,
  Wand2,
  Copy,
  Check,
  Loader2,
  Users,
  TrendingUp,
  Clock,
  ArrowUpRight,
} from "lucide-react";

interface PersonaVerdict {
  persona_name: string;
  persona_role: string;
  hook_score: number;
  completion_probability: number;
  drop_off_second: number | null;
  drop_off_reason: string;
  exact_fix: string;
}

interface RetentionPoint {
  second: number;
  retention_pct: number;
  note: string;
}

interface SimulationResult {
  topic: string;
  platform: string;
  estimated_duration_sec: number;
  overall_retention_score: number;
  predicted_3s_hold_pct: number;
  predicted_avg_view_pct: number;
  viral_verdict: string;
  optimized_hook: string;
  critical_drop_offs: Array<{ second: number; severity: string; reason: string }>;
  retention_curve: RetentionPoint[];
  persona_verdicts: PersonaVerdict[];
  actionable_rewrites: string[];
  engine_used: string;
}

const SAMPLE_SCRIPT = `Hey guys, welcome back to the channel! Today we are going to talk about how AI chips work and why companies are spending so much money on them. Basically, modern AI models require huge amounts of parallel computation, and traditional CPUs were not built to process billions of matrix multiplications simultaneously. That is why GPUs and custom accelerators took over data centers around the world, turning a gaming graphics company into a multi-trillion dollar giant in less than a decade. Let me know what you think in the comments!`;

export default function RetentionLabPage() {
  const router = useRouter();
  const [topic, setTopic] = useState("Why AI Chips Changed Computing Forever");
  const [platform, setPlatform] = useState("YouTube Shorts");
  const [scriptText, setScriptText] = useState("");

  useEffect(() => {
    // Read and consume the browser-only handoff after mounting.
    const timer = window.setTimeout(() => {
      const incoming = consumeStudioHandoff();
      if (incoming?.topic) setTopic(incoming.topic);
      if (incoming?.script) setScriptText(incoming.script);
      if (incoming?.platform) setPlatform(incoming.platform);
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);
  const [loading, setLoading] = useState(false);
  const [fixing, setFixing] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [autofix, setAutofix] = useState<{
    rewritten_script: string;
    changes_summary: string[];
    estimated_retention_lift_pct: number;
  } | null>(null);
  const [copiedKey, setCopiedKey] = useState("");

  const wordCount = scriptText.trim() ? scriptText.trim().split(/\s+/).length : 0;
  const estSeconds = Math.max(0, Math.round(wordCount / 2.6));

  const copyText = (key: string, val: string) => {
    navigator.clipboard.writeText(val);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(""), 1600);
  };

  const handleSimulate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!scriptText.trim()) return;
    setLoading(true);
    setError("");
    setAutofix(null);
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/intelligence/retention/simulate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic: topic.trim() || "Untitled Video",
          script_text: scriptText,
          platform,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Simulation failed");
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retention simulation failed");
    } finally {
      setLoading(false);
    }
  };

  const handleAutoFix = async () => {
    if (!result) return;
    setFixing(true);
    setError("");
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/intelligence/retention/autofix`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic: result.topic,
          script_text: scriptText,
          optimized_hook: result.optimized_hook,
          actionable_rewrites: result.actionable_rewrites,
          platform: result.platform,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Auto-fix failed");
      setAutofix(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Auto-fix failed");
    } finally {
      setFixing(false);
    }
  };

  // Build SVG path coordinates for the retention curve
  const buildCurveGeometry = (points: RetentionPoint[]) => {
    if (!points || points.length < 2) return { line: "", area: "", coords: [] as Array<{ x: number; y: number; pt: RetentionPoint }> };
    const W = 560;
    const H = 170;
    const padX = 24;
    const padY = 16;
    const maxSec = Math.max(1, points[points.length - 1].second);
    const coords = points.map((pt) => {
      const x = padX + (pt.second / maxSec) * (W - padX * 2);
      const y = padY + ((100 - pt.retention_pct) / 100) * (H - padY * 2);
      return { x, y, pt };
    });
    const line = coords.map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`).join(" ");
    const area = `${line} L ${coords[coords.length - 1].x.toFixed(1)} ${H - padY} L ${coords[0].x.toFixed(1)} ${H - padY} Z`;
    return { line, area, coords };
  };

  const curve = result ? buildCurveGeometry(result.retention_curve) : null;

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-16 animate-in fade-in duration-500">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-white/[0.07]">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold uppercase tracking-widest mb-2">
            <Activity className="h-3 w-3" /> Pre-Publish Synthetic Audience
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Audience Retention Lab
          </h1>
          <p className="text-zinc-400 text-sm mt-1">
            Simulate 5 realistic viewer personas before rendering—pinpoint exact swipe-away seconds and auto-fix weak hooks.
          </p>
        </div>

        <div className="flex items-center gap-2 font-mono text-[11px] text-zinc-400">
          <span className="px-2.5 py-1 rounded-lg bg-white/[0.04] border border-white/[0.08]">{platform}</span>
          <span className="px-2.5 py-1 rounded-lg bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/25">
            {wordCount} words • ~{estSeconds}s
          </span>
        </div>
      </div>

      {error && (
        <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs font-medium">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left Column: Script Input & Auto-Fix */}
        <div className="xl:col-span-5 space-y-5">
          <form onSubmit={handleSimulate} className="glass-card p-5 sm:p-6 space-y-5">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
              <div>
                <label className="block text-[10.5px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">
                  Video Topic
                </label>
                <input
                  type="text"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g. Why AI Chips Changed Computing"
                  className="modern-input"
                />
              </div>
              <div>
                <label className="block text-[10.5px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">
                  Target Platform
                </label>
                <select
                  value={platform}
                  onChange={(e) => setPlatform(e.target.value)}
                  className="modern-select"
                >
                  <option value="YouTube Shorts" className="bg-[#0b0f17]">YouTube Shorts</option>
                  <option value="TikTok / Reels" className="bg-[#0b0f17]">TikTok / Reels</option>
                  <option value="YouTube Long" className="bg-[#0b0f17]">YouTube Long</option>
                </select>
              </div>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label className="text-[10.5px] font-bold text-zinc-400 uppercase tracking-wider">
                  Draft Script / Narration
                </label>
                <button
                  type="button"
                  onClick={() => setScriptText(SAMPLE_SCRIPT)}
                  className="text-[11px] text-[#66fcf1] hover:underline font-semibold"
                >
                  Load Weak-Hook Sample
                </button>
              </div>
              <textarea
                value={scriptText}
                onChange={(e) => setScriptText(e.target.value)}
                rows={9}
                placeholder="Paste your draft script or storyboard narration here to test 3-second hold and drop-off points before spending render time..."
                className="modern-textarea"
                required
              />
            </div>

            <div className="flex flex-wrap gap-3">
              <button
                type="submit"
                disabled={loading || !scriptText.trim()}
                className="btn-primary !w-auto flex-1 min-w-[180px] whitespace-nowrap disabled:opacity-50"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" /> Simulating 5 Personas...
                  </>
                ) : (
                  <>
                    <Users className="h-4 w-4" /> Simulate Audience
                  </>
                )}
              </button>

              {result && (
                <button
                  type="button"
                  onClick={handleAutoFix}
                  disabled={fixing}
                  className="btn-secondary !w-auto flex-1 min-w-[160px] whitespace-nowrap border-[#66fcf1]/35 text-[#66fcf1] hover:bg-[#66fcf1]/10"
                >
                  {fixing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wand2 className="h-4 w-4" />}
                  {fixing ? "Rewriting..." : "1-Click Auto-Fix"}
                </button>
              )}
            </div>
          </form>

          {/* Auto-Fixed Rewritten Script Card */}
          {autofix && (
            <div className="glass-card p-5 space-y-4 border-emerald-500/30">
              <div className="flex items-center justify-between gap-2 pb-3 border-b border-white/[0.07]">
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-emerald-400" />
                  <h3 className="text-xs font-extrabold text-white uppercase tracking-wider">
                    High-Retention Rewrite Ready
                  </h3>
                </div>
                <span className="px-2.5 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 font-mono text-[11px] font-bold whitespace-nowrap shrink-0">
                  +{autofix.estimated_retention_lift_pct}% Est. Lift
                </span>
              </div>

              <div className="p-3.5 rounded-xl bg-[#05070b] border border-white/[0.06] text-xs text-zinc-200 whitespace-pre-line leading-relaxed max-h-60 overflow-y-auto">
                {autofix.rewritten_script}
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setScriptText(autofix.rewritten_script);
                    setAutofix(null);
                  }}
                  className="btn-primary !w-auto px-4 py-2 text-xs"
                >
                  <ArrowUpRight className="h-3.5 w-3.5" /> Apply &amp; Re-Test
                </button>
                <button
                  type="button"
                  onClick={() => {
                    saveStudioHandoff({ topic: result?.topic || topic, script: autofix.rewritten_script, source: "retention_lab" });
                    router.push("/localize");
                  }}
                  className="btn-secondary !w-auto px-4 py-2 text-xs whitespace-nowrap"
                >
                  Dub Globally →
                </button>
                <button
                  type="button"
                  onClick={() => copyText("rewrite", autofix.rewritten_script)}
                  className="btn-secondary !w-auto px-4 py-2 text-xs"
                >
                  {copiedKey === "rewrite" ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedKey === "rewrite" ? "Copied" : "Copy Script"}
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Right Column: Retention Curve Viewport & 5 Personas */}
        <div className="xl:col-span-7 space-y-5">
          {!result ? (
            <div className="glass-card p-5 min-h-[520px] flex flex-col">
              <div className="flex items-center justify-between pb-3 mb-3 border-b border-white/[0.06] text-[11px]">
                <div className="flex items-center gap-2">
                  <span className="h-2 w-2 rounded-full bg-zinc-600" />
                  <span className="font-bold text-zinc-300 uppercase tracking-wider">Retention Telemetry Viewport</span>
                </div>
                <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-white/[0.05] border border-white/[0.07] text-zinc-400">
                  5 Synthetic Personas
                </span>
              </div>

              <div className="flex-1 rounded-xl bg-[#05070b] border border-white/[0.06] flex items-center justify-center relative overflow-hidden min-h-[420px]">
                <div className="pointer-events-none absolute top-4 left-4 w-5 h-5 border-t-2 border-l-2 border-white/15 rounded-tl-sm" />
                <div className="pointer-events-none absolute top-4 right-4 w-5 h-5 border-t-2 border-r-2 border-white/15 rounded-tr-sm" />
                <div className="pointer-events-none absolute bottom-4 left-4 w-5 h-5 border-b-2 border-l-2 border-white/15 rounded-bl-sm" />
                <div className="pointer-events-none absolute bottom-4 right-4 w-5 h-5 border-b-2 border-r-2 border-white/15 rounded-br-sm" />

                <div className="text-center px-6 py-8 max-w-md space-y-4">
                  <div className="mx-auto h-12 w-12 rounded-2xl bg-white/[0.04] border border-white/[0.08] flex items-center justify-center text-[#66fcf1]/80">
                    <TrendingUp className="h-5 w-5" />
                  </div>
                  <h3 className="text-sm font-bold text-zinc-100">Test Your Script Before Rendering</h3>
                  <p className="text-xs text-zinc-500 leading-relaxed">
                    Five distinct viewer personas (Busy Scroller, Skeptical Fact-Checker, Niche Enthusiast, Pacing Critic, and Story Viewer) watch your draft and predict the exact second viewers will swipe away.
                  </p>
                </div>
              </div>
            </div>
          ) : (
            <>
              {/* KPI Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="glass-card p-4">
                  <div className="text-[10px] font-bold text-zinc-400 uppercase tracking-wider">Retention Score</div>
                  <div className="text-2xl font-black font-mono text-[#66fcf1] mt-1">{result.overall_retention_score}/100</div>
                </div>
                <div className="glass-card p-4">
                  <div className="text-[10px] font-bold text-zinc-400 uppercase tracking-wider">3s Hook Hold</div>
                  <div className="text-2xl font-black font-mono text-white mt-1">{result.predicted_3s_hold_pct}%</div>
                </div>
                <div className="glass-card p-4">
                  <div className="text-[10px] font-bold text-zinc-400 uppercase tracking-wider">Avg View %</div>
                  <div className="text-2xl font-black font-mono text-emerald-400 mt-1">{result.predicted_avg_view_pct}%</div>
                </div>
                <div className="glass-card p-4">
                  <div className="text-[10px] font-bold text-zinc-400 uppercase tracking-wider">Verdict</div>
                  <div className="text-xs font-extrabold text-amber-300 mt-2 leading-snug">{result.viral_verdict}</div>
                </div>
              </div>

              {/* SVG Retention Curve */}
              {curve && curve.coords.length > 1 && (
                <div className="glass-card p-5 space-y-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-white uppercase tracking-wider flex items-center gap-2">
                      <Activity className="h-4 w-4 text-[#66fcf1]" /> Predicted Retention Curve
                    </span>
                    <span className="font-mono text-[10.5px] text-zinc-400">
                      0s → {result.estimated_duration_sec}s ({result.engine_used.toUpperCase()})
                    </span>
                  </div>

                  <div className="rounded-xl bg-[#05070b] border border-white/[0.06] p-3 overflow-hidden">
                    <svg viewBox="0 0 560 185" className="w-full h-44">
                      <defs>
                        <linearGradient id="retGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#66fcf1" stopOpacity="0.32" />
                          <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.0" />
                        </linearGradient>
                      </defs>
                      {/* Horizontal grid lines */}
                      {[25, 50, 75, 100].map((pct) => {
                        const y = 16 + ((100 - pct) / 100) * 138;
                        return (
                          <g key={pct}>
                            <line x1="24" y1={y} x2="536" y2={y} stroke="rgba(255,255,255,0.06)" strokeDasharray="3 4" />
                            <text x="4" y={y + 3} fill="#64748b" fontSize="9" fontFamily="monospace">{pct}</text>
                          </g>
                        );
                      })}
                      <path d={curve.area} fill="url(#retGrad)" />
                      <path d={curve.line} fill="none" stroke="#66fcf1" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
                      {curve.coords.map((c, idx) => {
                        const isRisk = c.pt.note.toLowerCase().includes("drop");
                        return (
                          <g key={idx}>
                            <circle cx={c.x} cy={c.y} r={isRisk ? 5 : 3.2} fill={isRisk ? "#fb7185" : "#66fcf1"} stroke="#05070b" strokeWidth="1.5" />
                            <text x={c.x} y={176} textAnchor="middle" fill="#64748b" fontSize="9" fontFamily="monospace">
                              {c.pt.second}s
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                  </div>

                  {/* Optimized 3-Second Hook Banner */}
                  <div className="p-3.5 rounded-xl bg-[#66fcf1]/[0.07] border border-[#66fcf1]/25 flex items-start justify-between gap-3">
                    <div className="space-y-1">
                      <div className="text-[10px] font-extrabold text-[#66fcf1] uppercase tracking-widest">
                        Recommended 3-Second Hook
                      </div>
                      <p className="text-sm font-bold text-white leading-snug">&ldquo;{result.optimized_hook}&rdquo;</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => copyText("hook", result.optimized_hook)}
                      className="p-2 rounded-lg bg-white/[0.06] hover:bg-white/[0.12] text-zinc-200 shrink-0"
                      title="Copy hook"
                    >
                      {copiedKey === "hook" ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}
                    </button>
                  </div>
                </div>
              )}

              {/* 5 Persona Verdicts */}
              <div className="space-y-3">
                <h3 className="text-xs font-extrabold text-zinc-300 uppercase tracking-widest flex items-center gap-2">
                  <Users className="h-4 w-4 text-[#66fcf1]" /> Synthetic Audience Verdicts ({result.persona_verdicts.length})
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {result.persona_verdicts.map((p, idx) => (
                    <div key={idx} className="glass-card p-4 space-y-2.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-xs font-bold text-white truncate">{p.persona_name}</div>
                          <div className="text-[10px] text-zinc-500">{p.persona_role}</div>
                        </div>
                        <span className={`px-2 py-0.5 rounded font-mono text-[10.5px] font-bold shrink-0 ${
                          p.completion_probability >= 75
                            ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/25"
                            : p.completion_probability >= 55
                            ? "bg-amber-500/15 text-amber-300 border border-amber-500/25"
                            : "bg-rose-500/15 text-rose-300 border border-rose-500/25"
                        }`}>
                          {p.completion_probability}% finish
                        </span>
                      </div>

                      {p.drop_off_second != null && (
                        <div className="inline-flex items-center gap-1 text-[10px] font-mono text-rose-300 bg-rose-500/10 border border-rose-500/20 px-2 py-0.5 rounded">
                          <AlertTriangle className="h-3 w-3" /> Drop-off risk @ {p.drop_off_second}s
                        </div>
                      )}

                      <p className="text-[11.5px] text-zinc-300 leading-relaxed">{p.drop_off_reason}</p>
                      <div className="pt-2 border-t border-white/[0.06] text-[11px] text-[#66fcf1]/90 flex items-start gap-1.5">
                        <Clock className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                        <span><strong>Fix:</strong> {p.exact_fix}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
