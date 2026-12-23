"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowLeft, Check, LoaderCircle, X } from "lucide-react";
import { apiFetch, API_BASE_URL } from "@/lib/api";

type Frame = {
  state: "starting" | "open" | "closed" | "failed"; error: string; signed_in: boolean; url: string;
  frame_no: number; frame: string | null; width?: number; height?: number;
};
type InputEvent =
  | { type: "click"; x: number; y: number } | { type: "text"; text: string }
  | { type: "key"; key: string } | { type: "scroll"; dy: number } | { type: "back" };

const KEYS = new Set(["Enter", "Backspace", "Tab", "Escape", "Delete", "ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown"]);

/**
 * Google sign-in for VideoFX. The sign-in browser runs on the server; this shows a live
 * picture of it and passes clicks and typing to it, so nothing has to open on the server's screen.
 */
export default function GoogleSignIn({ onClose }: { onClose: () => void }) {
  const [view, setView] = useState<Frame | null>(null);
  const [image, setImage] = useState("");
  const [paste, setPaste] = useState("");
  const [closing, setClosing] = useState(false);
  const [problem, setProblem] = useState("");
  const pending = useRef<InputEvent[]>([]);
  const frameNo = useRef(-1);
  const box = useRef<HTMLDivElement>(null);

  const push = (event: InputEvent) => {
    const last = pending.current[pending.current.length - 1];
    if (event.type === "text" && last?.type === "text") last.text += event.text;
    else if (event.type === "scroll" && last?.type === "scroll") last.dy += event.dy;
    else pending.current.push(event);
  };

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const loop = async () => {
      try {
        if (pending.current.length) {
          const events = pending.current;
          pending.current = [];
          await apiFetch(`${API_BASE_URL}/api/videofx/login/input`, {
            method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ events }),
          });
        }
        const r = await apiFetch(`${API_BASE_URL}/api/videofx/login/frame?after=${frameNo.current}`);
        const f: Frame = await r.json();
        if (!alive) return;
        if (f.frame) { setImage(f.frame); frameNo.current = f.frame_no; }
        setView(f);
        setProblem("");
        if (f.state === "closed" || f.state === "failed") return;
      } catch (e) {
        if (!alive) return;
        setProblem(e instanceof Error ? e.message.replace(/^API error \d+ \([^)]*\): /, "") : String(e));
      }
      timer = setTimeout(loop, pending.current.length ? 60 : 300);
    };
    apiFetch(`${API_BASE_URL}/api/videofx/login/start`, { method: "POST" })
      .then(() => { if (alive) { box.current?.focus(); void loop(); } })
      .catch(e => { if (alive) setProblem(e instanceof Error ? e.message : String(e)); });
    return () => { alive = false; clearTimeout(timer); };
  }, []);

  const finish = useCallback(async () => {
    setClosing(true);
    try { await apiFetch(`${API_BASE_URL}/api/videofx/login/stop`, { method: "POST" }); } catch { /* closing anyway */ }
    onClose();
  }, [onClose]);

  const onClick = (e: React.MouseEvent<HTMLImageElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    push({ type: "click", x: ((e.clientX - r.left) / r.width) * (view?.width || 1280), y: ((e.clientY - r.top) / r.height) * (view?.height || 800) });
    box.current?.focus();
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if ((e.target as HTMLElement).tagName === "INPUT") return;          // the paste box types for itself
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a") { e.preventDefault(); push({ type: "key", key: "Control+a" }); return; }
    if (e.ctrlKey || e.metaKey || e.altKey) return;                     // let Ctrl+V reach onPaste
    if (KEYS.has(e.key)) { e.preventDefault(); push({ type: "key", key: e.shiftKey && e.key === "Tab" ? "Shift+Tab" : e.key }); }
    else if (e.key.length === 1) { e.preventDefault(); push({ type: "text", text: e.key }); }
  };

  const onPaste = (e: React.ClipboardEvent) => {
    if ((e.target as HTMLElement).tagName === "INPUT") return;
    const text = e.clipboardData.getData("text");
    if (text) { e.preventDefault(); push({ type: "text", text }); }
  };

  const sendPaste = (e: React.FormEvent) => {
    e.preventDefault();
    if (paste) push({ type: "text", text: paste });
    setPaste("");
    box.current?.focus();
  };

  const ended = view?.state === "closed" || view?.state === "failed";

  return (
    <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div ref={box} tabIndex={0} onKeyDown={onKeyDown} onPaste={onPaste}
        className="glass-card w-full max-w-5xl max-h-full overflow-y-auto p-4 space-y-3 outline-none">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-white">Sign in to Google</h2>
            <p className="text-xs text-zinc-400">This is a live view of the studio&apos;s own browser. Click inside it and type, just like a normal sign-in page.</p>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" onClick={() => push({ type: "back" })} className="px-3 py-2 rounded-lg bg-white/5 border border-white/10 text-xs font-bold flex items-center gap-1.5"><ArrowLeft className="h-3.5 w-3.5" /> Back</button>
            <button type="button" onClick={finish} disabled={closing} className="px-4 py-2 rounded-lg bg-[#66fcf1]/15 border border-[#66fcf1]/40 text-[#66fcf1] text-xs font-bold flex items-center gap-1.5">
              {closing ? <LoaderCircle className="h-3.5 w-3.5 animate-spin" /> : view?.signed_in ? <Check className="h-3.5 w-3.5" /> : <X className="h-3.5 w-3.5" />}
              {view?.signed_in ? "Done" : "Close"}
            </button>
          </div>
        </div>

        {view?.signed_in && !ended && (
          <div className="text-sm text-emerald-300 bg-emerald-500/10 border border-emerald-500/20 rounded-lg px-3 py-2">
            You are signed in. If Google Flow shows a welcome or terms screen below, accept it, then press <b>Done</b>.
          </div>
        )}
        {(problem || view?.state === "failed") && (
          <div className="text-sm text-rose-300 bg-rose-500/10 border border-rose-500/20 rounded-lg px-3 py-2">{view?.error || problem}</div>
        )}
        {view?.state === "closed" && (
          <div className="text-sm text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
            The sign-in browser was closed (it closes by itself after 15 minutes without activity). Press Close and open it again.
          </div>
        )}

        <div className="bg-black rounded-lg overflow-hidden border border-white/10 flex items-center justify-center" style={{ aspectRatio: "1280 / 800" }}>
          {image && !ended ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={`data:image/jpeg;base64,${image}`} alt="Google sign-in browser" draggable={false}
              onClick={onClick} onWheel={e => push({ type: "scroll", dy: e.deltaY })}
              className="w-full h-full cursor-pointer select-none" />
          ) : !ended ? (
            <div className="text-[#66fcf1] flex flex-col items-center gap-3">
              <LoaderCircle className="h-7 w-7 animate-spin" />
              <p className="text-xs font-bold tracking-widest uppercase">Opening Google sign-in…</p>
            </div>
          ) : null}
        </div>

        <form onSubmit={sendPaste} className="flex flex-wrap items-center gap-2">
          <input value={paste} onChange={e => setPaste(e.target.value)} type="password" autoComplete="off"
            placeholder="Typing does not work? Click a field above, type or paste here, then press Send" className="modern-input flex-1 min-w-[240px] text-sm" />
          <button type="submit" className="px-4 py-2.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold">Send</button>
          <button type="button" onClick={() => push({ type: "key", key: "Enter" })} className="px-4 py-2.5 rounded-lg bg-white/5 border border-white/10 text-xs font-bold">Press Enter</button>
        </form>
        <p className="text-[11px] text-zinc-500">
          Your password goes only to Google, through your own server; the studio does not save it. If Google asks to confirm on your phone, approve it there and wait a few seconds.
        </p>
      </div>
    </div>
  );
}
