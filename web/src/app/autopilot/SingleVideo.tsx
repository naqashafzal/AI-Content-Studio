"use client";

import { useRef, useState } from "react";
import { FileText, Newspaper, LoaderCircle, Search, Rocket, Upload, Mic, ImageIcon, Link2 } from "lucide-react";
import { apiFetch, API_BASE_URL } from "@/lib/api";

export type VideoOptions = { formats: Record<string, string>; lengths: string[]; voices: string[] };
export type AccountChoice = { id: string; name: string };

type Choices = {
  title: string; format: string; aspect: string; voice: string; language: string; upload: string;
  also_short: boolean; captions: boolean; music: boolean; account_channel: string; visuals: string;
};
type ScriptPreview = {
  mode: "directed" | "plain" | "brief"; summary: string; title: string; style: string; audience: string; kids: boolean;
  aspect: string; total_words: number; spoken_words: number; not_spoken_words: number; estimated_seconds: number;
  characters: { name: string; look: string }[]; voices: { speaker: string; voice: string }[];
  scenes: { title: string; visual: string; onscreen: string; lines: { speaker: string; text: string }[] }[];
  spoken_text?: string;
};
type BlogPreview = {
  title: string; site: string; url: string; words: number; sections: string[]; pictures: number; preview: string;
  suggested_length: string;
};

const START: Choices = {
  title: "", format: "", aspect: "", voice: "", language: "English", upload: "off",
  also_short: false, captions: true, music: true, account_channel: "", visuals: "",
};

/** Turns an API error into the plain sentence the server sent. */
export function errorText(e: unknown): string {
  const raw = e instanceof Error ? e.message : String(e);
  const body = raw.replace(/^API error \d+ \([^)]*\): /, "");
  try {
    const j = JSON.parse(body);
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) return j.detail.map((d: { msg?: string }) => d.msg || "").join("; ");
  } catch { /* not JSON: show the text as it is */ }
  return body || raw;
}

const postJson = (url: string, body: unknown) => apiFetch(`${API_BASE_URL}${url}`, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
const voiceLabel = (v: string) => v.replace(/Neural$/, "").replace(/Multilingual$/, "").replace(/^([a-z]{2}-[A-Z]{2})-(.+)$/, "$2 ($1)");
const label = "block text-xs font-bold text-zinc-500 mb-2 uppercase tracking-wider";

function ChoiceFields({ value, onChange, opts, accounts, autoShape }: {
  value: Choices; onChange: (c: Choices) => void; opts: VideoOptions | null; accounts: AccountChoice[]; autoShape: string;
}) {
  const set = <K extends keyof Choices>(k: K, v: Choices[K]) => onChange({ ...value, [k]: v });
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className={label}>Video shape</label>
          <select className="modern-select" value={value.aspect} onChange={e => set("aspect", e.target.value)}>
            <option className="bg-black" value="">{autoShape}</option>
            <option className="bg-black" value="16:9">Normal video (wide)</option>
            <option className="bg-black" value="9:16">YouTube Short (vertical)</option>
          </select>
        </div>
        <div>
          <label className={label}>Look</label>
          <select className="modern-select" value={value.format} onChange={e => set("format", e.target.value)}>
            <option className="bg-black" value="">Automatic</option>
            {Object.keys(opts?.formats || {}).map(f => <option key={f} className="bg-black" value={f}>{f}</option>)}
          </select>
        </div>
        <div className="col-span-2">
          <label className={label}>Pictures</label>
          <select className="modern-select" value={value.visuals} onChange={e => set("visuals", e.target.value)}>
            <option className="bg-black" value="">Automatic (3D cartoon when the script has characters)</option>
            <option className="bg-black" value="3d">3D cartoon animation: characters move and talk, always look the same</option>
            <option className="bg-black" value="pictures">Animated explainer: checked pictures, real photos and moving graphics</option>
          </select>
          {value.visuals !== "pictures" && (
            <p className="text-[11px] text-zinc-500 mt-1">The 3D cartoon is drawn on your own server: free, no daily limit. It needs about 6 to 10 minutes for each minute of video.</p>
          )}
        </div>
        <div>
          <label className={label}>Narrator voice</label>
          <select className="modern-select" value={value.voice} onChange={e => set("voice", e.target.value)}>
            <option className="bg-black" value="">Best for this look</option>
            {(opts?.voices || []).map(v => <option key={v} className="bg-black" value={v}>{v}</option>)}
          </select>
        </div>
        <div>
          <label className={label}>Language</label>
          <input className="modern-input" value={value.language} onChange={e => set("language", e.target.value)} />
        </div>
        <div className="col-span-2">
          <label className={label}>Upload to YouTube</label>
          <select className="modern-select" value={value.upload} onChange={e => set("upload", e.target.value)}>
            <option className="bg-black" value="off">Don&apos;t upload (I check it first)</option>
            <option className="bg-black" value="private">Upload as Private</option>
            <option className="bg-black" value="unlisted">Upload as Unlisted</option>
            <option className="bg-black" value="public">Upload as Public</option>
          </select>
        </div>
        {accounts.length > 0 && value.upload !== "off" && (
          <div className="col-span-2">
            <label className={label}>YouTube account</label>
            <select className="modern-select" value={value.account_channel} onChange={e => set("account_channel", e.target.value)}>
              <option className="bg-black" value="">Main account</option>
              {accounts.map(a => <option key={a.id} className="bg-black" value={a.id}>{a.name}</option>)}
            </select>
          </div>
        )}
      </div>
      <label className={`flex items-start gap-2 text-sm ${value.aspect === "9:16" ? "text-zinc-600" : "text-zinc-300"}`}>
        <input type="checkbox" className="mt-1" disabled={value.aspect === "9:16"} checked={value.also_short && value.aspect !== "9:16"} onChange={e => set("also_short", e.target.checked)} />
        <span>Also make a <b>YouTube Short</b> (vertical teaser, under 1 minute) from this video</span>
      </label>
      <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-zinc-300">
        <label className="flex items-center gap-2"><input type="checkbox" checked={value.captions} onChange={e => set("captions", e.target.checked)} /> Captions</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={value.music} onChange={e => set("music", e.target.checked)} /> Background music</label>
      </div>
    </div>
  );
}

/** My script -> video: only the lines are spoken, the directions steer the pictures. */
export function ScriptVideoForm({ opts, accounts, onStarted, initialText = "" }: {
  opts: VideoOptions | null; accounts: AccountChoice[]; onStarted: () => void; initialText?: string;
}) {
  const [text, setText] = useState(initialText);
  const [choices, setChoices] = useState<Choices>(START);
  const [preview, setPreview] = useState<ScriptPreview | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [checkError, setCheckError] = useState("");
  const [notice, setNotice] = useState("");

  const check = async () => {
    setBusy("check"); setError(""); setCheckError(""); setNotice("");
    try { setPreview(await (await postJson("/api/autopilot/script/preview", { text })).json()); }
    catch (e) { setPreview(null); setCheckError(errorText(e)); }
    finally { setBusy(""); }
  };

  const make = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy("make"); setError(""); setNotice("");
    try {
      await postJson("/api/autopilot/script/video", { ...choices, text });
      setNotice("Your video is being made. You can follow it in the list “Videos” on the right.");
      setPreview(null); setText(""); setChoices(c => ({ ...c, title: "" }));
      onStarted();
    } catch (err) { setError(errorText(err)); }
    finally { setBusy(""); }
  };

  return (
    <form onSubmit={make} className="space-y-4">
      <p className="text-sm text-zinc-400">
        Paste your full script or video prompt. The tool <b className="text-white">speaks only the lines</b> (for example
        what is written after <code className="text-[#66fcf1]">Narrator:</code> or <code className="text-[#66fcf1]">Toto:</code>).
        Headings, hashtags, scene notes and instructions are <b className="text-white">not read aloud</b>; they are used to draw the pictures.
      </p>
      <div>
        <label className={label}>Your script</label>
        <textarea className="modern-textarea min-h-[220px] font-mono text-[13px]" required value={text}
          onChange={e => { setText(e.target.value); setPreview(null); }}
          placeholder={"SCENE 1\nSunrise over a green valley. Toto wakes up.\n\nNarrator (warm voice):\n\"Once upon a time, a little dinosaur named Toto lived in a valley.\"\n\nToto:\n\"Wow! What is that?\""} />
        <div className="flex items-center justify-between mt-2">
          <span className="text-[11px] text-zinc-500">{text.trim() ? `${text.trim().split(/\s+/).length} words` : "Each character gets its own voice."}</span>
          <button type="button" onClick={check} disabled={text.trim().length < 20 || busy !== ""} className="px-3 py-1.5 rounded-lg bg-[#66fcf1]/15 border border-[#66fcf1]/40 text-[#66fcf1] text-xs font-bold flex items-center gap-1.5 disabled:opacity-40">
            {busy === "check" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />} Check what will be spoken
          </button>
        </div>
      </div>

      {checkError && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{checkError}</div>}
      {preview && preview.mode === "directed" && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4 space-y-3">
          <p className="text-sm text-emerald-200">
            <Mic className="inline h-4 w-4 mr-1" />
            <b>{preview.spoken_words} words will be spoken</b> (about {mmss(preview.estimated_seconds)}).{" "}
            {preview.not_spoken_words > 0 && <>The other {preview.not_spoken_words} words are directions: used for the pictures, <b>not read aloud</b>.</>}
          </p>
          {preview.voices.length > 1 && (
            <div className="flex flex-wrap gap-1.5">
              {preview.voices.map(v => <span key={v.speaker} className="px-2 py-0.5 rounded-md border border-white/10 bg-black/40 text-[11px] text-zinc-300"><b className="text-white">{v.speaker}</b> · {voiceLabel(v.voice)}</span>)}
            </div>
          )}
          {preview.style && <p className="text-xs text-zinc-400"><ImageIcon className="inline h-3.5 w-3.5 mr-1" />Picture style from your script: {preview.style}</p>}
          <div className="max-h-72 overflow-y-auto space-y-3 pr-1">
            {preview.scenes.map((sc, i) => (
              <div key={i} className="text-sm">
                <div className="text-[11px] font-bold uppercase tracking-wider text-zinc-500">{sc.title || `Scene ${i + 1}`}</div>
                {sc.visual && <div className="text-xs text-zinc-500 italic">Picture: {sc.visual}</div>}
                {sc.lines.map((l, k) => <div key={k} className="text-zinc-200"><b className="text-[#66fcf1]">{l.speaker}:</b> {l.text}</div>)}
              </div>
            ))}
          </div>
        </div>
      )}
      {preview && preview.mode === "brief" && (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-amber-200 space-y-2">
          <p><b>This text has instructions only, no lines to speak.</b> The AI writer will first write the story from your instructions, then make the video.</p>
          <p className="text-xs text-amber-100/80">To speak your exact words, add lines like: <code>Narrator: &quot;Once upon a time…&quot;</code></p>
        </div>
      )}
      {preview && preview.mode === "plain" && (
        <div className="rounded-xl border border-sky-500/30 bg-sky-500/5 p-4 space-y-2">
          <p className="text-sm text-sky-200"><Mic className="inline h-4 w-4 mr-1" /><b>{preview.spoken_words} words will be spoken</b> (about {mmss(preview.estimated_seconds)}) by one narrator. Headings, hashtags and notes in brackets are skipped.</p>
          <div className="max-h-56 overflow-y-auto text-sm text-zinc-300 whitespace-pre-wrap pr-1">{preview.spoken_text}</div>
        </div>
      )}

      <div>
        <label className={label}>Video title (optional)</label>
        <input className="modern-input" value={choices.title} onChange={e => setChoices({ ...choices, title: e.target.value })} placeholder={preview?.title || "Taken from your script"} />
      </div>
      <ChoiceFields value={choices} onChange={setChoices} opts={opts} accounts={accounts}
        autoShape={preview?.aspect === "9:16" ? "From the script (vertical Short)" : "From the script (normal if not said)"} />

      {error && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{error}</div>}
      {notice && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">{notice}</div>}
      <button type="submit" disabled={busy !== "" || text.trim().length < 20} className="w-full py-3 bg-white text-black font-bold rounded-xl hover:bg-zinc-200 transition-all flex items-center justify-center gap-2 disabled:opacity-50">
        {busy === "make" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Rocket className="h-4 w-4" />} Make the video from my script
      </button>
    </form>
  );
}

/** Blog -> video: read a post (link, pasted text or file) and explain it in a video. */
export function BlogVideoForm({ opts, accounts, onStarted }: {
  opts: VideoOptions | null; accounts: AccountChoice[]; onStarted: () => void;
}) {
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [fileName, setFileName] = useState("");
  const [length, setLength] = useState("");
  const [useImages, setUseImages] = useState(true);
  const [choices, setChoices] = useState<Choices>(START);
  const [preview, setPreview] = useState<BlogPreview | null>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [checkError, setCheckError] = useState("");
  const [notice, setNotice] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const hasSource = url.trim().length > 7 || text.trim().length >= 200;

  const check = async () => {
    setBusy("check"); setError(""); setCheckError(""); setNotice("");
    try { setPreview(await (await postJson("/api/autopilot/blog/preview", { url, text, title: choices.title })).json()); }
    catch (e) { setPreview(null); setCheckError(errorText(e)); }
    finally { setBusy(""); }
  };

  const pickFile = async (file: File | undefined) => {
    if (!file) return;
    setBusy("file"); setError(""); setCheckError(""); setNotice(""); setPreview(null);
    try {
      const form = new FormData();
      form.append("file", file);
      const d = await (await apiFetch(`${API_BASE_URL}/api/autopilot/blog/file`, { method: "POST", body: form })).json();
      setText(d.text); setUrl(""); setFileName(`${file.name} (${d.words} words)`);
      setChoices(c => ({ ...c, title: c.title || d.title || "" }));
    } catch (e) { setCheckError(errorText(e)); }
    finally { setBusy(""); if (fileInput.current) fileInput.current.value = ""; }
  };

  const make = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy("make"); setError(""); setNotice("");
    try {
      const d = await (await postJson("/api/autopilot/blog/video", { ...choices, url, text, length, use_images: useImages })).json();
      setNotice(`${d.message} You can follow it in the list “Videos” on the right.`);
      setPreview(null); setUrl(""); setText(""); setFileName(""); setChoices(c => ({ ...c, title: "" }));
      onStarted();
    } catch (err) { setError(errorText(err)); }
    finally { setBusy(""); }
  };

  return (
    <form onSubmit={make} className="space-y-4">
      <p className="text-sm text-zinc-400">
        Give a blog post. The AI reads it and makes an <b className="text-white">explainer video</b>: a hook, every main idea explained
        in simple words with key points on screen, and a short recap. It only uses facts that are in your post.
      </p>
      <div>
        <label className={label}><Link2 className="inline h-3.5 w-3.5 mr-1" />Link of the blog post</label>
        <input className="modern-input" type="url" value={url} disabled={text.trim().length > 0}
          onChange={e => { setUrl(e.target.value); setPreview(null); }} placeholder="https://yourblog.com/your-post" />
      </div>
      <div className="flex items-center gap-3 text-[11px] text-zinc-500 uppercase font-bold tracking-wider"><span className="h-px flex-1 bg-white/10" />or<span className="h-px flex-1 bg-white/10" /></div>
      <div>
        <div className="flex items-center justify-between mb-2">
          <label className="text-xs font-bold text-zinc-500 uppercase tracking-wider">Paste the text, or upload a file</label>
          <button type="button" onClick={() => fileInput.current?.click()} disabled={busy !== ""} className="px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5">
            {busy === "file" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />} Upload file
          </button>
          <input ref={fileInput} type="file" className="hidden" accept=".txt,.md,.markdown,.html,.htm,.docx,.pdf" onChange={e => void pickFile(e.target.files?.[0])} />
        </div>
        <textarea className="modern-textarea min-h-[130px] text-[13px]" value={text}
          onChange={e => { setText(e.target.value); setPreview(null); setFileName(""); }}
          placeholder="Paste the blog text here (a line starting with # is a heading). Files: .txt .md .html .docx .pdf" />
        <div className="flex items-center justify-between mt-2">
          <span className="text-[11px] text-zinc-500">{fileName || (text.trim() ? `${text.trim().split(/\s+/).length} words pasted (the link is not used)` : "")}</span>
          <button type="button" onClick={check} disabled={!hasSource || busy !== ""} className="px-3 py-1.5 rounded-lg bg-[#66fcf1]/15 border border-[#66fcf1]/40 text-[#66fcf1] text-xs font-bold flex items-center gap-1.5 disabled:opacity-40">
            {busy === "check" ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />} Check the post
          </button>
        </div>
      </div>

      {checkError && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{checkError}</div>}
      {preview && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4 space-y-2">
          <p className="text-sm text-emerald-200"><b>{preview.title}</b></p>
          <p className="text-xs text-zinc-400">
            {preview.words.toLocaleString()} words · {preview.sections.length} section(s){preview.pictures ? ` · ${preview.pictures} with pictures` : ""}{preview.site ? ` · ${preview.site}` : ""}
            {" · "}suggested length: <b className="text-white">{preview.suggested_length}</b>
          </p>
          <p className="text-xs text-zinc-400 line-clamp-3">{preview.preview}…</p>
          <div className="flex flex-wrap gap-1.5 max-h-24 overflow-y-auto">
            {preview.sections.map((s, i) => <span key={i} className="px-2 py-0.5 rounded-md border border-white/10 bg-black/40 text-[11px] text-zinc-300">{s}</span>)}
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className={label}>Video length</label>
          <select className="modern-select" value={length} onChange={e => setLength(e.target.value)}>
            <option className="bg-black" value="">Automatic{preview ? ` (${preview.suggested_length})` : ""}</option>
            {(opts?.lengths || []).map(l => <option key={l} className="bg-black" value={l}>{l}</option>)}
          </select>
        </div>
        <div>
          <label className={label}>Video title (optional)</label>
          <input className="modern-input" value={choices.title} onChange={e => setChoices({ ...choices, title: e.target.value })} placeholder="AI writes one" />
        </div>
      </div>
      <ChoiceFields value={choices} onChange={setChoices} opts={opts} accounts={accounts} autoShape="Automatic (from the length)" />
      <label className="flex items-center gap-2 text-sm text-zinc-300">
        <input type="checkbox" checked={useImages} onChange={e => setUseImages(e.target.checked)} /> Show the pictures of the post in the video
      </label>

      {error && <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-sm text-rose-200">{error}</div>}
      {notice && <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-sm text-emerald-200">{notice}</div>}
      <button type="submit" disabled={busy !== "" || !hasSource} className="w-full py-3 bg-white text-black font-bold rounded-xl hover:bg-zinc-200 transition-all flex items-center justify-center gap-2 disabled:opacity-50">
        {busy === "make" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Rocket className="h-4 w-4" />} Make a video from this blog post
      </button>
    </form>
  );
}

export const TAB_ICONS = { script: FileText, blog: Newspaper };
