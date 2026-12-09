"use client";

import { apiFetch } from "@/lib/api";

import { API_BASE_URL } from "@/lib/api";

import { useState, useEffect } from "react";
import { Plus, Play, Pause, Trash2, Bot, Clock, Sparkles } from "lucide-react";

interface Campaign {
  id: string;
  name: string;
  niche: string;
  preset: string;
  active: boolean;
  next_run: number;
}

async function loadCampaigns(): Promise<Campaign[]> {
  const response = await apiFetch(`${API_BASE_URL}/api/campaigns`);
  if (!response.ok) throw new Error("Failed to load campaigns");
  return (await response.json()).campaigns || [];
}

export default function CampaignsPage() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  
  // New Campaign Form
  const [name, setName] = useState("");
  const [niche, setNiche] = useState("");
  const [preset, setPreset] = useState("Tech News Short");
  const [frequency, setFrequency] = useState("24"); // hours

  const fetchCampaigns = async () => {
    try {
      setCampaigns(await loadCampaigns());
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    let active = true;
    const refresh = () => loadCampaigns()
      .then(campaigns => { if (active) setCampaigns(campaigns); })
      .catch(error => console.error(error));
    void refresh();
    const interval = setInterval(refresh, 30_000);
    return () => { active = false; clearInterval(interval); };
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name || !niche) return;
    try {
      await apiFetch(`${API_BASE_URL}/api/campaigns`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, niche, preset, frequency_hours: parseFloat(frequency) })
      });
      setName("");
      setNiche("");
      fetchCampaigns();
    } catch {
      alert("Failed to create campaign");
    }
  };

  const handleToggle = async (cid: string) => {
    await apiFetch(`${API_BASE_URL}/api/campaigns/${cid}/toggle`, { method: "POST" });
    fetchCampaigns();
  };

  const handleDelete = async (cid: string) => {
    if (!confirm("Are you sure?")) return;
    await apiFetch(`${API_BASE_URL}/api/campaigns/${cid}`, { method: "DELETE" });
    fetchCampaigns();
  };

  return (
    <div className="max-w-[1400px] mx-auto animate-in fade-in duration-500">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 mb-6 border-b border-white/[0.07]">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold uppercase tracking-widest mb-2">
            <Bot className="h-3 w-3" /> 24/7 Autonomous Scheduler
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">Auto-Pilot Campaigns</h1>
          <p className="text-zinc-400 text-sm mt-1">Schedule hands-free video generation sequences on autopilot.</p>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        
        {/* Left Side: Create New Campaign */}
        <div className="xl:col-span-5">
          <div className="glass-card p-6">
            <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 mb-6 flex items-center gap-2">
              <Plus className="h-4 w-4 text-[#66fcf1]" /> Deploy New Bot
            </h2>

            <form onSubmit={handleCreate} className="space-y-5">
              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Campaign Name</label>
                <input 
                  type="text" 
                  value={name} 
                  onChange={e => setName(e.target.value)} 
                  placeholder="e.g. Daily Tech Short" 
                  className="modern-input" 
                  required 
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Niche / Broad Topic</label>
                <input 
                  type="text" 
                  value={niche} 
                  onChange={e => setNiche(e.target.value)} 
                  placeholder="e.g. AI News, Scary Stories" 
                  className="modern-input" 
                  required 
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Style Preset</label>
                <select value={preset} onChange={e => setPreset(e.target.value)} className="modern-select">
                  <option className="bg-black" value="Tech News Short">Tech News Short (9:16)</option>
                  <option className="bg-black" value="Scary Story">Scary Story (9:16)</option>
                  <option className="bg-black" value="Motivation / Hustle">Motivation (9:16)</option>
                  <option className="bg-black" value="Historical Deep Dive">Historical Deep Dive (16:9)</option>
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider">Frequency</label>
                <select value={frequency} onChange={e => setFrequency(e.target.value)} className="modern-select">
                  <option className="bg-black" value="0.016">Every 1 Minute (Testing)</option>
                  <option className="bg-black" value="1">Every 1 Hour</option>
                  <option className="bg-black" value="12">Every 12 Hours</option>
                  <option className="bg-black" value="24">Every 24 Hours</option>
                  <option className="bg-black" value="168">Weekly</option>
                </select>
              </div>

              <button type="submit" className="btn-primary mt-4">
                Deploy Auto-Pilot Bot
              </button>
            </form>
          </div>
        </div>

        {/* Right Side: Active Campaigns */}
        <div className="xl:col-span-7">
          <div className="glass-card p-6 min-h-[500px]">
            <h2 className="text-xs font-bold text-white uppercase tracking-widest border-b border-white/10 pb-3 mb-6">
              Active Bots ({campaigns.length})
            </h2>

            {campaigns.length === 0 ? (
              <div className="h-64 flex items-center justify-center text-zinc-500 flex-col gap-4 opacity-50">
                <Sparkles className="h-10 w-10" />
                <p>No active campaigns. Deploy a bot to start automating.</p>
              </div>
            ) : (
              <div className="space-y-4">
                {campaigns.map(c => (
                  <div key={c.id} className={`p-5 rounded-xl border transition-all flex items-center justify-between ${c.active ? 'bg-white/5 border-white/20' : 'bg-transparent border-white/5 opacity-50'}`}>
                    
                    <div className="flex items-center gap-4">
                      <div className={`h-12 w-12 rounded-full flex items-center justify-center ${c.active ? 'bg-[#66fcf1]/20 text-[#66fcf1]' : 'bg-zinc-800 text-zinc-500'}`}>
                        <Bot className="h-6 w-6" />
                      </div>
                      
                      <div>
                        <h3 className="font-bold text-white text-lg flex items-center gap-2">
                          {c.name}
                          {c.active && <span className="h-2 w-2 bg-[#66fcf1] rounded-full shadow-[0_0_10px_#66fcf1] animate-pulse"></span>}
                        </h3>
                        <p className="text-zinc-400 text-sm">{c.niche} &bull; {c.preset}</p>
                      </div>
                    </div>

                    <div className="flex items-center gap-8">
                      <div className="text-right hidden sm:block">
                        <p className="text-xs font-bold text-zinc-500 uppercase tracking-widest flex items-center gap-1 justify-end"><Clock className="h-3 w-3" /> Next Run</p>
                        <p className="text-sm text-zinc-300">
                          {c.active ? new Date(c.next_run * 1000).toLocaleString() : 'Paused'}
                        </p>
                      </div>

                      <div className="flex items-center gap-2">
                        <button 
                          onClick={() => handleToggle(c.id)} 
                          className={`p-3 rounded-lg border transition-all ${c.active ? 'bg-amber-500/10 border-amber-500/30 text-amber-500 hover:bg-amber-500/20' : 'bg-emerald-500/10 border-emerald-500/30 text-emerald-500 hover:bg-emerald-500/20'}`}
                        >
                          {c.active ? <Pause className="h-5 w-5" /> : <Play className="h-5 w-5" />}
                        </button>
                        <button 
                          onClick={() => handleDelete(c.id)} 
                          className="p-3 bg-red-500/10 border border-red-500/30 text-red-500 rounded-lg hover:bg-red-500/20 transition-all"
                        >
                          <Trash2 className="h-5 w-5" />
                        </button>
                      </div>
                    </div>

                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
