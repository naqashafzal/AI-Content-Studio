"use client";

import { apiFetch } from "@/lib/api";
import { 
  Video, 
  Clock, 
  TrendingUp, 
  Sparkles, 
  Plus, 
  Play, 
  Scissors, 
  Film, 
  ArrowRight, 
  Activity, 
  Palette, 
  Bot,
  Zap,
  Cpu,
  Clapperboard,
  ArrowUpRight,
  Download,
  AlertCircle,
  Loader2
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { API_BASE_URL, getMediaUrl } from "@/lib/api";

interface ProjectVideo {
  title: string;
  path: string;
}

interface RecentProject {
  id: string;
  title: string;
  type: string;
  created_at: number;
  video_count: number;
  video_path?: string | null;
  videos?: ProjectVideo[];
}

interface PendingJob {
  id: string;
  topic: string;
  status: string;
  progress?: number;
  step?: string;
}

function getGreeting() {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

function subscribeToClock(onChange: () => void) {
  const interval = setInterval(onChange, 60_000);
  return () => clearInterval(interval);
}

function formatProjectTitle(title: string, type: string) {
  const cleaned = (title || "").trim();
  const uuidRegex = /^(?:plan[\s_-]*)?[0-9a-f]{8}(?:-[0-9a-f]{2,12})*$/i;
  if (uuidRegex.test(cleaned)) {
    const shortId = cleaned.replace(/^plan[\s_-]*/i, "").slice(0, 8).toUpperCase();
    const label = type === "clipper" ? "Viral Clipper" : type === "director" ? "Director Plan" : "Studio Project";
    return `${label} #${shortId}`;
  }
  return cleaned || "Untitled Project";
}

export default function Dashboard() {
  const greeting = useSyncExternalStore(subscribeToClock, getGreeting, () => "Welcome back");
  const [stats, setStats] = useState({
    total_generated: 0,
    total_projects: 0,
    render_hours: 0,
    active_jobs: 0,
    pending_approvals_count: 0,
    completed_jobs: 0,
    configured_providers: 0,
    engines_ready: 0,
    engines_total: 12,
  });
  const [recentProjects, setRecentProjects] = useState<RecentProject[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<PendingJob[]>([]);
  const [previewProject, setPreviewProject] = useState<RecentProject | null>(null);
  const [previewIndex, setPreviewIndex] = useState(0);
  const [videoLoading, setVideoLoading] = useState(false);

  useEffect(() => {
    apiFetch(`${API_BASE_URL}/api/generate/stats`)
      .then(res => (res.ok ? res.json() : null))
      .then(data => {
        if (data) {
          setStats({
            total_generated: data.total_generated ?? 0,
            total_projects: data.total_projects ?? 0,
            render_hours: data.render_hours ?? 0,
            active_jobs: data.active_jobs ?? 0,
            pending_approvals_count: data.pending_approvals_count ?? 0,
            completed_jobs: data.completed_jobs ?? 0,
            configured_providers: data.configured_providers ?? 0,
            engines_ready: data.engines_ready ?? data.configured_providers ?? 0,
            engines_total: data.engines_total ?? 12,
          });
          if (Array.isArray(data.recent_projects)) {
            setRecentProjects(data.recent_projects);
          }
          if (Array.isArray(data.pending_approvals)) {
            setPendingApprovals(data.pending_approvals);
          }
        }
      })
      .catch(err => console.error("Failed to load dashboard telemetry:", err));
  }, []);

  return (
    <div className="max-w-7xl mx-auto space-y-8 animate-in fade-in duration-500 pb-16">
      
      {/* Minimalist Hero Banner */}
      <div className="rounded-2xl bg-[#111113] border border-white/[0.08] p-6 sm:p-8 flex flex-col xl:flex-row items-start xl:items-center justify-between gap-6">
        <div className="max-w-2xl min-w-0">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white/[0.05] border border-white/[0.09] text-zinc-400 text-[10px] font-mono uppercase tracking-widest mb-3">
            <Sparkles className="h-3 w-3 text-zinc-300 shrink-0" />
            <span>Content Studio v3.0</span>
          </div>
          <h1 className="text-2xl sm:text-4xl font-bold text-white tracking-tight leading-tight mb-2">
            {greeting}, Creator.
          </h1>
          <p className="text-zinc-400 text-sm leading-relaxed">
            Autonomous pipelines online — <span className="text-zinc-100 font-medium">{stats.total_generated} videos</span> across{" "}
            <span className="text-zinc-100 font-medium">{stats.total_projects} projects</span>.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 w-full xl:w-auto shrink-0">
          <Link 
            href="/studio" 
            className="btn-primary !w-full sm:!w-auto px-5 py-2.5 text-sm whitespace-nowrap"
          >
            <Plus className="h-4 w-4 shrink-0" />
            New Video
          </Link>
          <Link 
            href="/studio/agent" 
            className="btn-secondary !w-full sm:!w-auto px-4 py-2.5 text-sm whitespace-nowrap"
          >
            <Sparkles className="h-4 w-4 text-zinc-400 shrink-0" />
            Intelligence Hub
          </Link>
        </div>
      </div>

      {/* Telemetry Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3.5">
        {[
          { label: "Videos Rendered", value: String(stats.total_generated), icon: Video, trend: `${stats.total_projects} Projects`, href: "/history" },
          { label: "Render Hours", value: String(stats.render_hours), icon: Clock, trend: `${stats.completed_jobs} Completed`, href: "/history" },
          {
            label: "Active Queue",
            value: String(stats.active_jobs),
            icon: TrendingUp,
            trend: stats.pending_approvals_count > 0
              ? `${stats.pending_approvals_count} Awaiting Approval`
              : stats.active_jobs > 0 ? "Running" : "Idle",
            href: "/director",
          },
          {
            label: "AI Engines",
            value: `${stats.engines_ready}/${stats.engines_total}`,
            icon: Cpu,
            trend: stats.engines_ready > 0 ? "Live Health Check" : "Configure APIs",
            href: "/settings",
          },
        ].map((stat, i) => (
          <Link key={i} href={stat.href} className="glass-card glass-card-hover p-5 flex items-center justify-between group">
            <div>
              <span className="text-[11px] font-medium text-zinc-500 block mb-1">
                {stat.label}
              </span>
              <div className="text-2xl font-bold font-mono text-white tracking-tight">
                {stat.value}
              </div>
              <span className="text-[11px] text-zinc-500 group-hover:text-zinc-300 transition-colors mt-1 block">
                {stat.trend}
              </span>
            </div>
            <div className="p-2.5 rounded-lg bg-white/[0.04] border border-white/[0.07] text-zinc-400 group-hover:text-white transition-colors">
              <stat.icon className="h-4 w-4" />
            </div>
          </Link>
        ))}
      </div>

      {/* Actionable Pending Approvals Banner */}
      {pendingApprovals.length > 0 && (
        <div className="rounded-xl bg-amber-500/[0.07] border border-amber-500/25 px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <AlertCircle className="h-4 w-4 text-amber-400 shrink-0" />
            <div className="min-w-0">
              <p className="text-xs font-semibold text-amber-200 truncate">
                {pendingApprovals.length} Director {pendingApprovals.length === 1 ? "plan" : "plans"} awaiting your approval:{" "}
                <span className="text-white font-normal">{pendingApprovals[0].topic.replace(/^plan_/i, "")}</span>
              </p>
              <p className="text-[11px] text-amber-300/70">
                Progress {Math.round((pendingApprovals[0].progress ?? 0) * 100)}% • {pendingApprovals[0].step || "Ready for review"}
              </p>
            </div>
          </div>
          <Link
            href="/director"
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-amber-400/15 hover:bg-amber-400/25 border border-amber-400/30 text-amber-200 text-xs font-semibold whitespace-nowrap shrink-0 transition-colors"
          >
            Review Plan <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
      )}

      {/* Creation Suites Launchpad */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-black text-white uppercase tracking-[0.15em] flex items-center gap-2">
            <Activity className="h-4 w-4 text-[#66fcf1]" /> Production Suites
          </h2>
          <span className="text-xs text-zinc-400 font-medium">Click to open production workflow</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {[
            { 
              title: "Autonomous Director", 
              desc: "Deep research, scene storyboard, script generation, and selective regeneration.", 
              icon: Film, 
              href: "/director", 
              tag: "Flagship",
              accent: "from-cyan-500/20 to-blue-500/10 border-cyan-500/30 text-[#66fcf1]" 
            },
            { 
              title: "Magic AI Clipper 3.0", 
              desc: "Auto-extract viral hooks from long videos using audio peaks and scene changes.", 
              icon: Scissors, 
              href: "/clipper", 
              tag: "Viral",
              accent: "from-amber-500/20 to-orange-500/10 border-amber-500/30 text-[#fca311]" 
            },
            { 
              title: "VideoFX Flow", 
              desc: "Interactive video generation pipeline with live browser automation frames.", 
              icon: Zap, 
              href: "/videofx", 
              tag: "Flow",
              accent: "from-violet-500/20 to-purple-500/10 border-violet-500/30 text-[#c084fc]" 
            },
            { 
              title: "Movie & Story Explainer", 
              desc: "Transform film summaries and stories into engaging animated commentary videos.", 
              icon: Clapperboard, 
              href: "/explainer", 
              tag: "Story",
              accent: "from-emerald-500/20 to-teal-500/10 border-emerald-500/30 text-[#34d399]" 
            },
            { 
              title: "Brand Assets & Styles", 
              desc: "Reverse-engineer editing rules from reference clips & configure logo watermarks.", 
              icon: Palette, 
              href: "/brand", 
              tag: "Studio Kit",
              accent: "from-pink-500/20 to-rose-500/10 border-pink-500/30 text-[#f43f5e]" 
            },
            { 
              title: "Auto-Pilot Campaigns", 
              desc: "Set-and-forget scheduling engine to publish automated content around the clock.", 
              icon: Bot, 
              href: "/campaigns", 
              tag: "24/7",
              accent: "from-sky-500/20 to-indigo-500/10 border-sky-500/30 text-[#38bdf8]" 
            },
          ].map((action, i) => (
            <Link 
              key={i} 
              href={action.href} 
              className="glass-card glass-card-hover p-6 flex flex-col justify-between group cursor-pointer"
            >
              <div>
                <div className="flex justify-between items-start mb-4">
                  <div className="p-2.5 rounded-lg bg-white/[0.04] border border-white/[0.08] text-zinc-300 group-hover:text-white transition-colors">
                    <action.icon className="h-4 w-4" />
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded bg-white/[0.04] border border-white/[0.07] text-zinc-500">
                      {action.tag}
                    </span>
                    <ArrowUpRight className="h-3.5 w-3.5 text-zinc-600 group-hover:text-zinc-200 transition-colors" />
                  </div>
                </div>
                <h3 className="text-sm font-semibold text-zinc-100 mb-1 group-hover:text-white transition-colors">
                  {action.title}
                </h3>
                <p className="text-xs text-zinc-400 leading-relaxed">
                  {action.desc}
                </p>
              </div>

              <div className="pt-4 mt-4 border-t border-white/5 flex items-center justify-between text-[11px] font-semibold text-zinc-500 group-hover:text-zinc-300 transition-colors">
                <span>Launch Tool</span>
                <span className="text-[#66fcf1] opacity-0 group-hover:opacity-100 transition-opacity">Open →</span>
              </div>
            </Link>
          ))}
        </div>
      </div>

      {/* Recent Workspace Projects */}
      {recentProjects.length > 0 && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-black text-white uppercase tracking-[0.15em] flex items-center gap-2">
              <Film className="h-4 w-4 text-[#66fcf1]" /> Recent Projects
            </h2>
            <Link href="/history" className="text-xs text-[#66fcf1] hover:underline font-semibold flex items-center gap-1">
              View all history <ArrowRight className="h-3 w-3" />
            </Link>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
            {recentProjects.slice(0, 3).map((proj) => (
              <div key={proj.id} className="glass-card p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="space-y-0.5 min-w-0 flex-1">
                    <h4 className="text-sm font-bold text-white truncate" title={proj.title}>
                      {formatProjectTitle(proj.title, proj.type)}
                    </h4>
                    <span className="text-[10px] text-zinc-400 font-medium uppercase tracking-wider block">
                      {proj.type} • {new Date(proj.created_at * 1000).toLocaleDateString()}
                    </span>
                  </div>
                  <span className="text-[10px] font-bold px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/20 shrink-0 whitespace-nowrap">
                    {proj.video_count} {proj.video_count === 1 ? "video" : "videos"}
                  </span>
                </div>

                {proj.video_path ? (
                  <button
                    onClick={() => {
                      setPreviewProject(proj);
                      setPreviewIndex(0);
                      setVideoLoading(true);
                    }}
                    className="w-full py-2 bg-white/5 hover:bg-white/10 text-white rounded-xl text-xs font-semibold flex items-center justify-center gap-2 transition-all border border-white/5"
                  >
                    <Play className="h-3.5 w-3.5 fill-white" /> Preview Video
                  </button>
                ) : (
                  <Link
                    href="/history"
                    className="w-full py-2 bg-white/5 hover:bg-white/10 text-zinc-400 hover:text-white rounded-xl text-xs font-semibold flex items-center justify-center gap-2 transition-all border border-white/5"
                  >
                    View in Project History
                  </Link>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Rich Video Modal Preview */}
      {previewProject && (() => {
        const clips: ProjectVideo[] =
          previewProject.videos && previewProject.videos.length > 0
            ? previewProject.videos
            : previewProject.video_path
              ? [{ title: formatProjectTitle(previewProject.title, previewProject.type), path: previewProject.video_path }]
              : [];
        const activeClip = clips[previewIndex] || clips[0];
        const mediaUrl = activeClip ? getMediaUrl(activeClip.path) : "";
        return (
          <div
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4 animate-in fade-in"
            onClick={() => setPreviewProject(null)}
          >
            <div
              className="max-w-4xl w-full bg-[#0c1017] border border-white/10 rounded-2xl overflow-hidden shadow-2xl p-4 space-y-3"
              onClick={e => e.stopPropagation()}
            >
              <div className="flex items-center justify-between gap-3 px-1">
                <div className="min-w-0">
                  <span className="text-[10px] font-mono text-zinc-500 uppercase tracking-widest block">
                    Rendered Media Preview • {previewProject.type}
                  </span>
                  <h3 className="text-sm font-bold text-white truncate">
                    {formatProjectTitle(previewProject.title, previewProject.type)}
                  </h3>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  {mediaUrl && (
                    <a
                      href={mediaUrl}
                      download
                      className="inline-flex items-center gap-1.5 text-xs text-zinc-200 hover:text-white px-3 py-1.5 rounded-lg bg-white/[0.06] hover:bg-white/[0.12] border border-white/10 transition-colors"
                    >
                      <Download className="h-3.5 w-3.5" /> Download MP4
                    </a>
                  )}
                  <button
                    onClick={() => setPreviewProject(null)}
                    className="text-xs text-zinc-400 hover:text-white px-2.5 py-1.5 rounded-lg bg-white/5 hover:bg-white/10"
                  >
                    Close ✕
                  </button>
                </div>
              </div>

              {clips.length > 1 && (
                <div className="flex flex-wrap gap-1.5 px-1">
                  {clips.map((c, idx) => (
                    <button
                      key={c.path}
                      onClick={() => {
                        setPreviewIndex(idx);
                        setVideoLoading(true);
                      }}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors border ${
                        idx === previewIndex
                          ? "bg-white text-black border-white"
                          : "bg-white/[0.04] text-zinc-400 hover:text-white border-white/10"
                      }`}
                    >
                      Clip {idx + 1}: {c.title.slice(0, 32)}
                    </button>
                  ))}
                </div>
              )}

              <div className="relative rounded-xl overflow-hidden bg-black min-h-[280px] flex items-center justify-center">
                {videoLoading && (
                  <div className="absolute inset-0 flex items-center justify-center bg-black/70 z-10 pointer-events-none">
                    <Loader2 className="h-6 w-6 text-zinc-300 animate-spin" />
                  </div>
                )}
                {mediaUrl && (
                  <video
                    key={mediaUrl}
                    src={mediaUrl}
                    controls
                    autoPlay
                    onLoadedData={() => setVideoLoading(false)}
                    onError={() => setVideoLoading(false)}
                    className="w-full rounded-xl max-h-[72vh] bg-black"
                  />
                )}
              </div>
            </div>
          </div>
        );
      })()}
    </div>
  );
}
