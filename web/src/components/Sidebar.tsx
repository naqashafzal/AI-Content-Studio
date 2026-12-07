"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Video,
  Settings,
  History,
  Wrench,
  Share2,
  Layers,
  Sparkles,
  Bot,
  Scissors,
  Film,
  MonitorPlay,
  Clapperboard,
  Zap,
  Coffee,
  Heart,
  Brain,
  Menu,
  X,
} from "lucide-react";

export function Sidebar() {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  // Close mobile drawer automatically on route navigation
  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  const navGroups = [
    {
      group: "Core Studio",
      items: [
        { name: "Dashboard", href: "/", icon: LayoutDashboard },
        { name: "Intelligence Hub", href: "/studio/agent", icon: Brain, badge: "v3" },
        { name: "Quick Creator", href: "/studio", icon: Video, badge: "Hot" },
        { name: "VideoFX Flow", href: "/videofx", icon: MonitorPlay },
        { name: "Director Mode", href: "/director", icon: Film, badge: "AI" },
      ],
    },
    {
      group: "AI Production",
      items: [
        { name: "Magic Clipper", href: "/clipper", icon: Scissors },
        { name: "Movie Explainer", href: "/explainer", icon: Clapperboard },
        { name: "Auto-Pilot Bots", href: "/campaigns", icon: Bot },
        { name: "Brand & Styles", href: "/brand", icon: Layers },
      ],
    },
    {
      group: "Manage & Export",
      items: [
        { name: "Project History", href: "/history", icon: History },
        { name: "Media Utilities", href: "/tools", icon: Wrench },
        { name: "Publish & SEO", href: "/publish", icon: Share2 },
        { name: "Settings & APIs", href: "/settings", icon: Settings },
      ],
    },
  ];

  const isRouteActive = (href: string) =>
    href === "/" || href === "/studio"
      ? pathname === href
      : pathname === href || pathname?.startsWith(href + "/");

  return (
    <>
      {/* Mobile / Tablet Sticky Top Bar (< 1024px) */}
      <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 border-b border-white/10 bg-[#080b12]/95 backdrop-blur-2xl shrink-0">
        <Link href="/" className="flex items-center gap-2.5">
          <div className="p-2 bg-gradient-to-br from-[#66fcf1] via-[#45f3e5] to-[#38bdf8] rounded-xl text-slate-950 shadow-[0_0_15px_rgba(102,252,241,0.35)]">
            <Sparkles className="h-4 w-4 fill-slate-950" />
          </div>
          <div className="flex items-center gap-1.5">
            <span className="font-black text-white tracking-wider text-sm">STUDIO</span>
            <span className="px-1.5 py-0.5 rounded-md bg-[#66fcf1]/15 border border-[#66fcf1]/30 text-[9px] font-black text-[#66fcf1]">
              PRO 3.0
            </span>
          </div>
        </Link>

        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          aria-label="Toggle navigation menu"
          className="p-2 rounded-xl bg-white/5 border border-white/10 text-zinc-200 hover:text-[#66fcf1] hover:border-[#66fcf1]/40 transition-colors"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </header>

      {/* Mobile Drawer Backdrop */}
      {mobileOpen && (
        <div
          onClick={() => setMobileOpen(false)}
          className="lg:hidden fixed inset-0 z-40 bg-black/70 backdrop-blur-sm animate-in fade-in duration-200"
        />
      )}

      {/* Responsive Sidebar Rail (Slide-over Drawer on Mobile/Tablet, Fixed Rail on Desktop >= lg) */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw] h-screen border-r border-white/5 bg-[#080b12]/98 backdrop-blur-2xl p-5 flex flex-col shadow-[8px_0_32px_rgba(0,0,0,0.65)] select-none transition-transform duration-300 ease-out lg:static lg:translate-x-0 lg:z-20 lg:shrink-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex-1 flex flex-col min-h-0">
          {/* Brand Header */}
          <div className="flex items-center justify-between mb-5 shrink-0">
            <Link href="/" className="flex items-center gap-3.5 px-2 py-2 group cursor-pointer">
              <div className="relative">
                <div className="p-2.5 bg-gradient-to-br from-[#66fcf1] via-[#45f3e5] to-[#38bdf8] rounded-2xl text-slate-950 shadow-[0_0_20px_rgba(102,252,241,0.45)] group-hover:scale-105 transition-transform duration-300">
                  <Sparkles className="h-5 w-5 fill-slate-950" />
                </div>
                <div className="absolute -inset-1 bg-[#66fcf1] rounded-2xl blur-md opacity-25 group-hover:opacity-60 transition-opacity" />
              </div>
              <div>
                <div className="flex items-center gap-1.5">
                  <h1 className="font-black text-white tracking-wider text-base">STUDIO</h1>
                  <span className="px-1.5 py-0.5 rounded-md bg-[#66fcf1]/15 border border-[#66fcf1]/30 text-[10px] font-black text-[#66fcf1] tracking-wider">
                    PRO 3.0
                  </span>
                </div>
                <span className="text-[10px] text-zinc-400 font-semibold tracking-wider block uppercase opacity-75">
                  Next-Gen AI Media Engine
                </span>
              </div>
            </Link>

            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close menu"
              className="lg:hidden p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-white/10"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Navigation Categories */}
          <div className="space-y-5 overflow-y-auto flex-1 min-h-0 pr-1 pb-2 scrollbar-hide">
            {navGroups.map((group, gIdx) => (
              <div key={gIdx} className="space-y-1.5">
                <div className="px-3 text-[10px] font-extrabold uppercase tracking-[0.18em] text-zinc-500">
                  {group.group}
                </div>
                <nav className="space-y-1">
                  {group.items.map((item) => {
                    const isActive = isRouteActive(item.href);
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setMobileOpen(false)}
                        className={`group flex items-center justify-between px-3.5 py-2.5 text-xs font-bold rounded-xl transition-all duration-200 relative ${
                          isActive
                            ? "text-white bg-gradient-to-r from-[#66fcf1]/15 to-transparent border border-[#66fcf1]/30 shadow-[0_0_20px_rgba(102,252,241,0.08)]"
                            : "text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.04] border border-transparent"
                        }`}
                      >
                        <div className="flex items-center gap-3">
                          <item.icon
                            className={`h-4 w-4 transition-colors ${
                              isActive
                                ? "text-[#66fcf1] drop-shadow-[0_0_8px_rgba(102,252,241,0.6)]"
                                : "text-zinc-400 group-hover:text-zinc-200"
                            }`}
                          />
                          <span>{item.name}</span>
                        </div>

                        {item.badge && (
                          <span
                            className={`text-[9px] font-black px-1.5 py-0.5 rounded-md uppercase tracking-wider ${
                              item.badge === "Hot"
                                ? "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                                : "bg-[#66fcf1]/15 text-[#66fcf1] border border-[#66fcf1]/30"
                            }`}
                          >
                            {item.badge}
                          </span>
                        )}
                      </Link>
                    );
                  })}
                </nav>
              </div>
            ))}
          </div>
        </div>

        {/* Bottom Actions: Buy Me a Coffee & System Status */}
        <div className="pt-3 border-t border-white/5 space-y-2.5 shrink-0">
          <a
            href="https://buymeacoffee.com/naqash"
            target="_blank"
            rel="noopener noreferrer"
            className="group flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-gradient-to-r from-[#FFDD00]/15 via-[#FFDD00]/10 to-transparent border border-[#FFDD00]/30 hover:border-[#FFDD00]/60 transition-all duration-300 shadow-[0_0_15px_rgba(255,221,0,0.08)] hover:shadow-[0_0_20px_rgba(255,221,0,0.2)]"
          >
            <div className="flex items-center gap-2.5">
              <div className="p-1.5 rounded-lg bg-[#FFDD00] text-black shadow-sm group-hover:rotate-6 transition-transform">
                <Coffee className="h-4 w-4 stroke-[2.5]" />
              </div>
              <div>
                <span className="text-xs font-black text-white group-hover:text-[#FFDD00] transition-colors block">
                  Buy Me a Coffee
                </span>
                <span className="text-[9px] font-semibold text-zinc-400 block">
                  Support Open-Source
                </span>
              </div>
            </div>
            <Heart className="h-3.5 w-3.5 text-[#FFDD00] fill-[#FFDD00]/30 group-hover:scale-125 transition-transform" />
          </a>

          <div className="flex items-center justify-between bg-black/40 p-2.5 rounded-xl border border-white/5 backdrop-blur-md">
            <div className="flex items-center gap-2">
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#66fcf1] opacity-75" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-[#66fcf1]" />
              </span>
              <div>
                <span className="text-[10px] font-bold text-white block leading-tight">Engine Ready</span>
                <span className="text-[8.5px] font-semibold text-zinc-500 block leading-tight">Port 8008 • Next 16</span>
              </div>
            </div>
            <div className="p-1 rounded-md bg-white/5 text-zinc-400">
              <Zap className="h-3 w-3 text-[#66fcf1]" />
            </div>
          </div>
        </div>
      </aside>
    </>
  );
}
