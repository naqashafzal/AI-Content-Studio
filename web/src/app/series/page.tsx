"use client";

import React, { useState, useEffect } from "react";
import { apiFetch, API_BASE_URL } from "@/lib/api";
import { Shield, Users, Plus, Trash2, Save, CheckCircle2, Sliders } from "lucide-react";

interface CharacterProfile {
  name: string;
  role: string;
  visual_description: string;
  wardrobe: string;
  voice_id: string;
}

interface SeriesBible {
  id: string;
  name: string;
  niche: string;
  visual_mood: string;
  characters: CharacterProfile[];
  guardrails?: {
    min_shot_duration_sec: number;
    max_cuts_per_min: number;
    let_punchlines_breathe_sec: number;
  };
}

export default function SeriesVaultPage() {
  const [bibles, setBibles] = useState<SeriesBible[]>([]);
  const [name, setName] = useState("");
  const [niche, setNiche] = useState("Tech Documentary");
  const [visualMood, setVisualMood] = useState("Cinema Obsidian 35mm Anamorphic");
  const [minShot, setMinShot] = useState(3.5);
  const [maxCuts, setMaxCuts] = useState(18);
  const [punchlineBreath, setPunchlineBreath] = useState(1.2);
  const [customRule, setCustomRule] = useState("Never cut away from speaker during emotional reveals or punchlines");
  const [charName, setCharName] = useState("Host Alex");
  const [charVisual, setCharVisual] = useState("Sharp cinematic studio portrait, soft rim light, calm authoritative expression");
  const [charWardrobe, setCharWardrobe] = useState("Minimalist charcoal mock-neck jacket");
  const [charVoice, setCharVoice] = useState("en-US-AndrewMultilingualNeural");
  const [characters, setCharacters] = useState<CharacterProfile[]>([]);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState("");

  const loadBibles = async () => {
    try {
      const res = await apiFetch(`${API_BASE_URL}/api/series/`);
      if (res.ok) {
        const d = await res.json();
        setBibles(d.series || []);
      }
    } catch {}
  };

  useEffect(() => {
    const timer = window.setTimeout(loadBibles, 0);
    return () => window.clearTimeout(timer);
  }, []);

  const addCharacter = () => {
    if (!charName.trim() || !charVisual.trim()) return;
    setCharacters((prev) => [
      ...prev,
      { name: charName, role: "Host", visual_description: charVisual, wardrobe: charWardrobe, voice_id: charVoice },
    ]);
    setCharName("");
    setCharVisual("");
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setSaving(true);
    setSavedMsg("");
    try {
      const finalChars = characters.length > 0
        ? characters
        : charName.trim()
        ? [{ name: charName, role: "Host", visual_description: charVisual, wardrobe: charWardrobe, voice_id: charVoice }]
        : [];
      const res = await apiFetch(`${API_BASE_URL}/api/series/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          niche,
          visual_mood: visualMood,
          characters: finalChars,
          guardrails: {
            min_shot_duration_sec: minShot,
            max_cuts_per_min: maxCuts,
            let_punchlines_breathe_sec: punchlineBreath,
            preserve_screen_recordings: true,
            strict_literal_broll: true,
            custom_rules: customRule.trim() ? [customRule.trim()] : [],
          },
        }),
      });
      if (res.ok) {
        setSavedMsg("Series Continuity Bible saved!");
        setName("");
        setCharacters([]);
        await loadBibles();
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    await apiFetch(`${API_BASE_URL}/api/series/${id}`, { method: "DELETE" });
    loadBibles();
  };

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-16 animate-in fade-in duration-500">
      <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-white/[0.07]">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#66fcf1]/10 border border-[#66fcf1]/25 text-[#66fcf1] text-[10px] font-bold uppercase tracking-widest mb-2">
            <Shield className="h-3 w-3" /> Episode-to-Episode Continuity
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Series Continuity Vault &amp; Guardrails
          </h1>
          <p className="text-zinc-400 text-sm mt-1">
            Lock recurring characters, voice IDs, visual mood, and human storytelling pacing guardrails across every episode.
          </p>
        </div>
        <span className="font-mono text-[11px] px-3 py-1.5 rounded-lg bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/25">
          {bibles.length} Saved Bibles
        </span>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        <form onSubmit={handleSave} className="xl:col-span-6 glass-card p-5 sm:p-6 space-y-5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label className="block text-[10.5px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Series / Channel Name</label>
              <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Future Tech Explained" className="modern-input" required />
            </div>
            <div>
              <label className="block text-[10.5px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Niche</label>
              <input value={niche} onChange={(e) => setNiche(e.target.value)} className="modern-input" />
            </div>
          </div>

          <div>
            <label className="block text-[10.5px] font-bold text-zinc-400 mb-1.5 uppercase tracking-wider">Locked Visual Mood &amp; Grade</label>
            <input value={visualMood} onChange={(e) => setVisualMood(e.target.value)} className="modern-input" />
          </div>

          <div className="pt-4 border-t border-white/[0.07] space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-1.5">
                <Users className="h-3.5 w-3.5 text-[#66fcf1]" /> Recurring Cast Member
              </span>
              <button type="button" onClick={addCharacter} className="text-[11px] text-[#66fcf1] hover:underline flex items-center gap-1 font-bold">
                <Plus className="h-3 w-3" /> Add to Cast
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input value={charName} onChange={(e) => setCharName(e.target.value)} placeholder="Character Name" className="modern-input" />
              <input value={charVoice} onChange={(e) => setCharVoice(e.target.value)} placeholder="Locked Voice ID" className="modern-input font-mono text-xs" />
            </div>
            <input value={charVisual} onChange={(e) => setCharVisual(e.target.value)} placeholder="Visual appearance sheet" className="modern-input" />
            <input value={charWardrobe} onChange={(e) => setCharWardrobe(e.target.value)} placeholder="Recurring wardrobe / setting" className="modern-input" />
            {characters.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {characters.map((c, i) => (
                  <span key={i} className="text-[11px] px-2.5 py-1 rounded-lg bg-[#66fcf1]/10 text-[#66fcf1] border border-[#66fcf1]/25 font-semibold">
                    {c.name} ({c.voice_id})
                  </span>
                ))}
              </div>
            )}
          </div>

          <div className="pt-4 border-t border-white/[0.07] space-y-3">
            <span className="text-[11px] font-bold text-zinc-300 uppercase tracking-wider flex items-center gap-1.5">
              <Sliders className="h-3.5 w-3.5 text-[#66fcf1]" /> Director Pacing Guardrails
            </span>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="block text-[10px] text-zinc-400 uppercase mb-1">Min Shot (s)</label>
                <input type="number" step="0.5" value={minShot} onChange={(e) => setMinShot(parseFloat(e.target.value) || 3)} className="modern-input" />
              </div>
              <div>
                <label className="block text-[10px] text-zinc-400 uppercase mb-1">Max Cuts/Min</label>
                <input type="number" value={maxCuts} onChange={(e) => setMaxCuts(parseInt(e.target.value, 10) || 18)} className="modern-input" />
              </div>
              <div>
                <label className="block text-[10px] text-zinc-400 uppercase mb-1">Punchline (s)</label>
                <input type="number" step="0.2" value={punchlineBreath} onChange={(e) => setPunchlineBreath(parseFloat(e.target.value) || 1)} className="modern-input" />
              </div>
            </div>
            <input value={customRule} onChange={(e) => setCustomRule(e.target.value)} placeholder="Custom director guardrail rule..." className="modern-input" />
          </div>

          {savedMsg && (
            <div className="text-xs text-emerald-300 flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4" /> {savedMsg}
            </div>
          )}

          <button type="submit" disabled={saving || !name.trim()} className="btn-primary disabled:opacity-50">
            <Save className="h-4 w-4" /> {saving ? "Saving Bible..." : "Save Series Continuity Bible"}
          </button>
        </form>

        <div className="xl:col-span-6 space-y-4">
          {bibles.length === 0 ? (
            <div className="glass-card p-8 text-center space-y-3 min-h-[360px] flex flex-col items-center justify-center">
              <Shield className="h-8 w-8 text-[#66fcf1]/70" />
              <h3 className="text-sm font-bold text-white">No Series Bibles Locked Yet</h3>
              <p className="text-xs text-zinc-500 max-w-sm">
                Save your channel&apos;s recurring cast, visual mood, and pacing guardrails in the form so every episode stays 100% consistent.
              </p>
            </div>
          ) : (
            bibles.map((b) => (
              <div key={b.id} className="glass-card p-5 space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-bold text-white">{b.name}</h3>
                    <p className="text-xs text-zinc-400">{b.niche} • {b.visual_mood}</p>
                  </div>
                  <button onClick={() => handleDelete(b.id)} className="p-2 rounded-lg bg-white/5 hover:bg-rose-500/20 text-zinc-400 hover:text-rose-300">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>

                {(b.characters || []).length > 0 && (
                  <div className="space-y-1.5">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-[#66fcf1]">Locked Cast</div>
                    {b.characters.map((c, idx) => (
                      <div key={idx} className="p-2.5 rounded-xl bg-[#05070b] border border-white/[0.06] text-xs">
                        <span className="font-bold text-white">{c.name}</span>{" "}
                        <span className="font-mono text-[10px] text-zinc-400">({c.voice_id})</span>
                        <p className="text-[11px] text-zinc-400 mt-0.5">{c.visual_description}</p>
                      </div>
                    ))}
                  </div>
                )}

                {b.guardrails && (
                  <div className="flex flex-wrap gap-2 pt-1 font-mono text-[10.5px]">
                    <span className="px-2 py-0.5 rounded bg-white/[0.05] text-zinc-300">Min Shot: {b.guardrails.min_shot_duration_sec}s</span>
                    <span className="px-2 py-0.5 rounded bg-white/[0.05] text-zinc-300">Max Cuts: {b.guardrails.max_cuts_per_min}/min</span>
                    <span className="px-2 py-0.5 rounded bg-white/[0.05] text-zinc-300">Punchline Breath: {b.guardrails.let_punchlines_breathe_sec}s</span>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
