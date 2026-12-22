"use client";

import { useState } from "react";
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
  Coffee,
  Brain,
  Menu,
  X,
  Activity,
  Globe,
  Shield,
} from "lucide-react";

export function Sidebar() {
  const pathname = usePathname();
  if (pathname === "/login") return null;
  return <SidebarNavigation key={pathname} pathname={pathname} />;
}

// Remount navigation state when the route changes, so mobile menus close
// without a synchronous state update from an effect.
function SidebarNavigation({ pathname }: { pathname: string }) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const navGroups = [
    {
      group: "Core Studio",
      items: [
        { name: "Dashboard", href: "/", icon: LayoutDashboard },
        { name: "Intelligence Hub", href: "/studio/agent", icon: Brain, badge: "v3" },
        { name: "Quick Creator", href: "/studio", icon: Video },
        { name: "VideoFX Flow", href: "/videofx", icon: MonitorPlay },
        { name: "Director Mode", href: "/director", icon: Film },
      ],
    },
    {
      group: "AI Production",
      items: [
        { name: "Retention Lab", href: "/retention", icon: Activity },
        { name: "Global Dubbing", href: "/localize", icon: Globe },
        { name: "Series Vault", href: "/series", icon: Shield },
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
      {/* Mobile / Tablet Top Bar (< 1024px) */}
      <header className="lg:hidden sticky top-0 z-30 flex items-center justify-between px-4 py-3 border-b border-white/[0.08] bg-[#09090b]/95 backdrop-blur-md shrink-0">
        <Link href="/" className="flex items-center gap-2.5">
          <div className="h-7 w-7 rounded-lg bg-zinc-100 text-zinc-950 flex items-center justify-center">
            <Sparkles className="h-4 w-4" />
          </div>
          <span className="font-semibold text-zinc-100 tracking-tight text-sm">Content Studio</span>
          <span className="text-[10px] font-mono text-zinc-500">3.0</span>
        </Link>

        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          aria-label="Toggle navigation menu"
          className="p-1.5 rounded-lg bg-zinc-900 border border-white/[0.08] text-zinc-300 hover:text-white transition-colors"
        >
          {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
        </button>
      </header>

      {/* Mobile Backdrop */}
      {mobileOpen && (
        <div
          onClick={() => setMobileOpen(false)}
          className="lg:hidden fixed inset-0 z-40 bg-black/60 backdrop-blur-xs"
        />
      )}

      {/* Minimalist Sidebar Rail */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-64 max-w-[85vw] h-screen border-r border-white/[0.07] bg-[#09090b] px-3.5 py-4 flex flex-col select-none transition-transform duration-200 ease-out lg:static lg:translate-x-0 lg:z-20 lg:shrink-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex-1 flex flex-col min-h-0">
          {/* Minimal Brand Header */}
          <div className="flex items-center justify-between px-2 pb-4 mb-3 border-b border-white/[0.06] shrink-0">
            <Link href="/" className="flex items-center gap-2.5 group">
              <div className="h-7 w-7 rounded-lg bg-zinc-100 text-zinc-950 flex items-center justify-center">
                <Sparkles className="h-3.5 w-3.5" />
              </div>
              <div className="flex items-baseline gap-1.5">
                <span className="font-semibold text-zinc-100 tracking-tight text-sm">Studio</span>
                <span className="text-[10px] font-mono text-zinc-500">v3.0</span>
              </div>
            </Link>

            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close menu"
              className="lg:hidden p-1 rounded-md text-zinc-500 hover:text-zinc-200"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Navigation Groups */}
          <div className="space-y-5 overflow-y-auto flex-1 min-h-0 pr-0.5 pb-2 scrollbar-hide">
            {navGroups.map((group, gIdx) => (
              <div key={gIdx} className="space-y-1">
                <div className="px-2.5 pb-1 text-[10px] font-medium uppercase tracking-[0.12em] text-zinc-500">
                  {group.group}
                </div>
                <nav className="space-y-0.5">
                  {group.items.map((item) => {
                    const isActive = isRouteActive(item.href);
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setMobileOpen(false)}
                        className={`flex items-center justify-between px-2.5 py-2 text-[13px] font-medium rounded-lg transition-colors ${
                          isActive
                            ? "text-white bg-zinc-800/90"
                            : "text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.04]"
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <item.icon
                            className={`h-4 w-4 shrink-0 ${
                              isActive ? "text-white" : "text-zinc-500"
                            }`}
                          />
                          <span className="truncate">{item.name}</span>
                        </div>

                        {item.badge && (
                          <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white/[0.06] text-zinc-400">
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

        {/* Minimal Footer */}
        <div className="pt-3 border-t border-white/[0.06] space-y-1.5 shrink-0">
          <a
            href="https://buymeacoffee.com/naqash"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center gap-2.5 px-2.5 py-1.5 rounded-lg text-xs text-zinc-400 hover:text-zinc-100 hover:bg-white/[0.04] transition-colors"
          >
            <Coffee className="h-3.5 w-3.5 text-zinc-500" />
            <span>Support Studio</span>
          </a>

          <div className="flex items-center justify-between px-2.5 py-1.5 text-[11px] text-zinc-500 font-mono">
            <span className="flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              Engine Online
            </span>
            <span>:8008</span>
          </div>
        </div>
      </aside>
    </>
  );
}
