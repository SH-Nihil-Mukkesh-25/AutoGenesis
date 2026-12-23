"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Brain, Check, FileCode, FlaskConical, ListChecks, Play, RotateCcw, ShieldCheck, Square, X } from "lucide-react";
import { canFinish, isStuck, MAX_STEPS, OFFLINE_GOAL } from "@/lib/agent/core.mjs";
import { runTests } from "@/lib/agent/sandbox";

type Decision = { thought: string; tool: string; args: Record<string, string> };
type Step = Decision & { observation: string; ok: boolean; ms: number };
type Status = "idle" | "thinking" | "acting" | "approval" | "done" | "stopped" | "error";

const LESSONS_KEY = "autogenesis.lessons";
const EXAMPLES = [
  "Write parseDuration(text) that turns '1h 30m' into seconds and returns null for invalid input.",
  "Write an LRUCache class with get and put in O(1) and eviction of the least recently used key.",
];
const ICONS: Record<string, typeof Brain> = { plan: ListChecks, write_file: FileCode, read_file: FileCode, run_tests: FlaskConical, reflect: Brain, finish: ShieldCheck };
const LABELS: Record<Status, string> = { idle: "Ready", thinking: "Deciding next action", acting: "Running tool", approval: "Waiting for approval", done: "Goal verified", stopped: "Stopped", error: "Failed" };

function loadLessons(): string[] {
  try {
    const value = JSON.parse(localStorage.getItem(LESSONS_KEY) ?? "[]");
    return Array.isArray(value) ? value.map(String) : [];
  } catch {
    return [];
  }
}

export default function AgentLab() {
  const [goal, setGoal] = useState<string>(OFFLINE_GOAL);
  const [steps, setSteps] = useState<Step[]>([]);
  const [files, setFiles] = useState<Record<string, string>>({});
  const [active, setActive] = useState("solution.js");
  const [lessons, setLessons] = useState<string[]>([]);
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState("");
  const [live, setLive] = useState<boolean | null>(null);
  const [approve, setApprove] = useState(false);
  const stop = useRef(false);
  const gate = useRef<((ok: boolean) => void) | null>(null);
  const busy = status === "thinking" || status === "acting" || status === "approval";

  useEffect(() => {
    fetch("/api/agent").then((r) => r.json()).then((d) => { setLive(d.live); setLessons(loadLessons()); }).catch(() => setLive(false));
  }, []);

  async function run() {
    stop.current = false;
    const history: Step[] = [];
    const workspace: Record<string, string> = {};
    let memory = loadLessons();
    setSteps([]); setFiles({}); setError("");
    try {
      while (history.length < MAX_STEPS) {
        if (stop.current) return setStatus("stopped");
        setStatus("thinking");
        const started = performance.now();
        const res = await fetch("/api/agent", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ goal, history, lessons: memory }) });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error);
        if (stop.current) return setStatus("stopped");
        const next: Decision = data.decision;
        if (isStuck(history, next)) throw new Error("Loop guard: the agent repeated the same action three times.");

        let observation = "", ok = true;
        if (next.tool === "plan") observation = "Plan recorded.";
        else if (next.tool === "write_file") {
          ok = ["solution.js", "test.js"].includes(next.args.path);
          if (ok) {
            workspace[next.args.path] = next.args.content ?? "";
            setFiles({ ...workspace }); setActive(next.args.path);
          }
          observation = ok ? `Wrote ${next.args.path} (${workspace[next.args.path].split("\n").length} lines).` : "Denied: only solution.js and test.js are writable.";
        } else if (next.tool === "read_file") {
          ok = next.args.path in workspace;
          observation = ok ? workspace[next.args.path] : "File not found.";
        } else if (next.tool === "run_tests") {
          let allowed = true;
          if (approve) {
            setStatus("approval");
            allowed = await new Promise<boolean>((resolve) => { gate.current = resolve; });
            gate.current = null;
          }
          if (!allowed) return setStatus("stopped");
          setStatus("acting");
          const report = await runTests(workspace["solution.js"] ?? "", workspace["test.js"] ?? "");
          ok = report.ok; observation = report.output;
        } else if (next.tool === "reflect") {
          memory = [...new Set([...memory, next.args.lesson ?? ""])].filter(Boolean).slice(-5);
          localStorage.setItem(LESSONS_KEY, JSON.stringify(memory));
          setLessons(memory); observation = "Lesson saved to memory for future runs.";
        } else {
          ok = canFinish(history);
          observation = ok ? next.args.summary : "Rejected: tests have not passed since the last write.";
        }
        history.push({ ...next, observation, ok, ms: Math.round(performance.now() - started) });
        setSteps([...history]);
        if (next.tool === "finish" && ok) return setStatus("done");
        if (data.source === "offline") await new Promise((r) => setTimeout(r, 450));
      }
      throw new Error(`Step budget of ${MAX_STEPS} exhausted before the goal was verified.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Run failed.");
      setStatus("error");
    }
  }

  function halt() {
    stop.current = true;
    gate.current?.(false);
  }

  return (
    <main className="min-h-screen bg-[#0c0f0e] font-sans text-[#e7ece9]">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#25302c] px-5 py-4 md:px-8">
        <Link href="/" className="font-semibold">Autogenesis <span className="text-[#8fa39b]">/ Agent Lab</span></Link>
        <span className="text-sm text-[#8fa39b]">{live === null ? "Checking model" : live ? "Live model decisions" : "Offline demo: scripted decisions, real tool runs"}</span>
      </header>

      <div className="mx-auto grid max-w-7xl gap-8 px-5 py-8 md:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <section>
          <h1 className="text-3xl font-semibold tracking-tight">Watch an agent prove its own work</h1>
          <p className="mt-2 max-w-prose text-[#a9bab3]">It plans, writes code, runs tests in a sandbox, learns from failures, and can only finish once the tests pass.</p>

          <label htmlFor="goal" className="mt-6 block text-sm font-medium">Goal</label>
          <textarea id="goal" value={goal} maxLength={1000} rows={3} disabled={busy || !live} onChange={(e) => setGoal(e.target.value)}
            className="mt-2 w-full resize-y rounded-lg border border-[#33413c] bg-[#131816] p-3 outline-none focus-visible:border-[#5fd3a2] disabled:opacity-70" />
          {live && <div className="mt-2 flex flex-wrap gap-2">{EXAMPLES.map((x) => (
            <button key={x} disabled={busy} onClick={() => setGoal(x)} className="rounded-md border border-[#33413c] px-3 py-1.5 text-left text-sm text-[#a9bab3] hover:text-white">{x.split(" ")[1] === "an" ? "LRU cache" : "Duration parser"}</button>
          ))}</div>}

          <div className="mt-4 flex flex-wrap items-center gap-4">
            {busy
              ? <button onClick={halt} className="flex items-center gap-2 rounded-lg border border-[#e58b7b] px-4 py-2.5 font-medium text-[#f0a899]"><Square size={16} />Stop</button>
              : <button onClick={run} disabled={live === null || !goal.trim()} className="flex items-center gap-2 rounded-lg bg-[#5fd3a2] px-4 py-2.5 font-medium text-[#07130e] hover:bg-[#7be0b5] disabled:opacity-50">{steps.length ? <RotateCcw size={16} /> : <Play size={16} />}{steps.length ? "Run again" : "Run agent"}</button>}
            <label className="flex items-center gap-2 text-sm text-[#a9bab3]"><input type="checkbox" checked={approve} disabled={busy} onChange={(e) => setApprove(e.target.checked)} className="accent-[#5fd3a2]" />Ask me before running code</label>
          </div>

          <div role="status" className="mt-6 flex justify-between border-y border-[#25302c] py-3 text-sm">
            <span className={status === "done" ? "text-[#5fd3a2]" : status === "error" ? "text-[#f0a899]" : ""}>{LABELS[status]}</span>
            <span className="tabular-nums text-[#8fa39b]">{steps.length} of {MAX_STEPS} steps</span>
          </div>
          {status === "approval" && <div className="mt-4 flex items-center justify-between gap-3 rounded-lg bg-[#2a2415] p-4"><span>Run the generated code in the sandbox?</span><span className="flex gap-2"><button onClick={() => gate.current?.(true)} className="rounded-md bg-[#e8c56a] px-3 py-1.5 font-medium text-black">Approve</button><button onClick={halt} className="rounded-md border border-[#6b5c30] px-3 py-1.5">Deny</button></span></div>}
          {error && <p role="alert" className="mt-4 rounded-lg bg-[#2b1714] p-4 text-[#f0a899]">{error}</p>}

          <ol className="mt-4">
            {steps.map((s, i) => {
              const Icon = ICONS[s.tool] ?? Brain;
              return (
                <li key={i} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-3 border-b border-[#1c2421] py-4">
                  <Icon size={18} className={s.ok ? "mt-1 text-[#5fd3a2]" : "mt-1 text-[#f0a899]"} />
                  <div>
                    <div className="flex justify-between gap-3 font-mono text-sm"><span>{s.tool}{s.args.path ? ` ${s.args.path}` : ""}</span><span className="flex items-center gap-1 text-[#8fa39b]">{s.ms} ms {s.ok ? <Check size={14} aria-label="ok" /> : <X size={14} aria-label="failed" />}</span></div>
                    <p className="mt-1">{s.thought}</p>
                    <pre className="mt-2 max-h-52 overflow-auto whitespace-pre-wrap font-mono text-xs leading-5 text-[#a9bab3]">{s.args.steps ?? s.args.lesson ?? s.observation}</pre>
                  </div>
                </li>
              );
            })}
          </ol>
        </section>

        <aside className="lg:sticky lg:top-6 lg:self-start">
          <div className="overflow-hidden rounded-lg border border-[#25302c] bg-[#101413]">
            <div className="flex border-b border-[#25302c]">{["solution.js", "test.js"].map((f) => (
              <button key={f} aria-pressed={active === f} onClick={() => setActive(f)} className={`px-4 py-3 font-mono text-sm ${active === f ? "bg-[#1a211e] text-white" : "text-[#8fa39b]"}`}>{f}</button>
            ))}</div>
            <pre className="min-h-72 overflow-auto p-4 font-mono text-[13px] leading-6">{files[active] ?? "The agent's code appears here."}</pre>
          </div>
          <h2 className="mt-8 font-semibold">Lessons in memory</h2>
          {lessons.length ? <ul className="mt-2 space-y-2 text-[#a9bab3]">{lessons.map((l) => <li key={l}>{l}</li>)}</ul> : <p className="mt-2 text-[#8fa39b]">Nothing yet. The agent saves a lesson after each failure and reads it on the next run.</p>}
          {lessons.length > 0 && <button disabled={busy} onClick={() => { localStorage.removeItem(LESSONS_KEY); setLessons([]); }} className="mt-3 text-sm underline underline-offset-4">Clear memory</button>}
        </aside>
      </div>
    </main>
  );
}
