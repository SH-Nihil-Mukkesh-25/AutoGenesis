"use client";

import { useState, useRef, useEffect } from "react";
import { motion, AnimatePresence } from "framer-motion";
import Link from "next/link";
import {
  Send, Sparkles, Code2, Bot, Layers, Terminal, CheckCircle2,
  FileCode2, Palette, Braces, Globe, Box, TestTube2,
  Server, Database, Lock, CloudUpload, Zap, Shield,
  LayoutTemplate, BrainCircuit, TrendingUp, Eye, Paperclip
} from "lucide-react";

interface ProgressUpdate {
  step: string;
  message: string;
  percent: number;
  data: Record<string, unknown>;
}

interface Intelligence {
  level: number;
  xp: number;
  stage_name: string;
  stage_emoji: string;
  stage_desc: string;
  total_projects: number;
  total_files: number;
  languages: string[];
  next_stage: { name: string; emoji: string; xp_needed: number } | null;
}

interface Skill {
  id: string;
  name: string;
  unlocked: boolean;
}

interface SkillStage {
  name: string;
  level_min: number;
  unlocked: boolean;
  current: boolean;
  skills: Skill[];
}

interface SkillTree {
  stages: SkillStage[];
  current_stage: string;
  unlocked_count: number;
  total_count: number;
  progress_percent: number;
}

interface CodeError {
  line: number;
  code_snippet: string;
  error_type: string;
  message: string;
  explanation: string;
  fix: string | null;
}

interface AgentResult {
  success?: boolean;
  failed?: boolean;
  failure_reason?: string;
  idea: string;
  plan: Record<string, unknown>;
  code_files: string[];
  all_code: Record<string, string>;
  final_code: string;
  review: {
    has_errors?: boolean;
    errors?: CodeError[];
    issues?: CodeError[];
    summary?: string;
    score?: number;
    score_10?: number;
  };
  quality_gate?: {
    quality_score?: number;
    threshold?: number;
    passed?: boolean;
    failure_reasons?: string[];
  };
  attempts?: Array<{ attempt: number; quality_score?: number }>;
  total_attempts?: number;
  xp_gained?: number;
  intelligence?: Intelligence;
  learned_from: boolean;
  extras?: { tests: string; cicd: string; dockerfile: string };
  signals?: {
    success: boolean;
    error?: string;
    artifacts?: Record<string, string>;
    complexity_score?: {
      total: number;
      architecture_complexity: number;
      systems_depth: number;
      ai_integration: number;
      production_readiness: number;
      novelty: number;
    };
    metrics?: {
      total_files: number;
      total_loc: number;
      quality_score: number;
      total_attempts: number;
      [key: string]: unknown;
    };
    benchmarks?: {
      generation_time_seconds: number;
      files_per_second: number;
      loc_per_second: number;
      [key: string]: unknown;
    };
    validation?: { valid: boolean; issues: string[] };
    generation_time?: number;
    files_written?: string[];
  };
}

interface Template {
  id: string;
  name: string;
  icon: string;
  description: string;
  prompt: string;
  tags: string[];
}

interface MemoryProject {
  id: number;
  idea: string;
  xp_gained: number;
  languages: string[];
  file_count: number;
  files: string[];
  quality_score: number;
  timestamp: string;
}

interface SpeechRecognitionEventLike {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike;

const SKILL_ICONS: Record<string, React.ReactNode> = {
  html: <FileCode2 className="w-3.5 h-3.5" />,
  css: <Palette className="w-3.5 h-3.5" />,
  js: <Code2 className="w-3.5 h-3.5" />,
  python: <Terminal className="w-3.5 h-3.5" />,
  json: <Braces className="w-3.5 h-3.5" />,
  api: <Globe className="w-3.5 h-3.5" />,
  docker: <Box className="w-3.5 h-3.5" />,
  testing: <TestTube2 className="w-3.5 h-3.5" />,
  react: <Layers className="w-3.5 h-3.5" />,
  flask: <Server className="w-3.5 h-3.5" />,
  cicd: <Code2 className="w-3.5 h-3.5" />,
  sql: <Database className="w-3.5 h-3.5" />,
  auth: <Lock className="w-3.5 h-3.5" />,
  deploy: <CloudUpload className="w-3.5 h-3.5" />,
  perf: <Zap className="w-3.5 h-3.5" />,
  security: <Shield className="w-3.5 h-3.5" />,
  arch: <LayoutTemplate className="w-3.5 h-3.5" />,
  ml: <BrainCircuit className="w-3.5 h-3.5" />,
  scale: <TrendingUp className="w-3.5 h-3.5" />,
  mentor: <Eye className="w-3.5 h-3.5" />
};

export default function Home() {
  const [idea, setIdea] = useState("");
  const [documentContext, setDocumentContext] = useState<{ title: string; type: string; prompt: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [progress, setProgress] = useState<ProgressUpdate | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgressMessage, setUploadProgressMessage] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [activityLogs, setActivityLogs] = useState<{ time: string; agent: string; message: string; provider?: string }[]>([]);
  const [result, setResult] = useState<AgentResult | null>(null);
  const [selectedFile, setSelectedFile] = useState<string>("");
  const [intelligence, setIntelligence] = useState<Intelligence | null>(null);
  const [skillTree, setSkillTree] = useState<SkillTree | null>(null);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [memory, setMemory] = useState<MemoryProject[]>([]);
  const [isListening, setIsListening] = useState(false);
  const [showPreview, setShowPreview] = useState(true);
  const [showSkillTree, setShowSkillTree] = useState(false);
  const [showMemory, setShowMemory] = useState(false);
  const [rateLimited, setRateLimited] = useState(false);
  const [deployUrl, setDeployUrl] = useState("");
  const [deployStatus, setDeployStatus] = useState("");
  const [explaining, setExplaining] = useState(false);
  const [optimizing, setOptimizing] = useState(false);
  const [isFullScreen, setIsFullScreen] = useState(false);
  const [explanations, setExplanations] = useState<{ line: number; code: string; explanation: string }[]>([]);
  const [feedbackRating, setFeedbackRating] = useState<number | null>(null);
  const [feedbackSubmitting, setFeedbackSubmitting] = useState(false);
  const [feedbackStatus, setFeedbackStatus] = useState("");
  const [userIssueText, setUserIssueText] = useState("");
  const [signalSection, setSignalSection] = useState<'architecture' | 'metrics' | 'resume' | 'interview' | 'readme'>('architecture');
  const [previewRuntimeUrl, setPreviewRuntimeUrl] = useState("");
  const [previewRuntimeMessage, setPreviewRuntimeMessage] = useState("");
  const [previewRuntimeLogs, setPreviewRuntimeLogs] = useState<string[]>([]);
  const [previewRuntimeLoading, setPreviewRuntimeLoading] = useState(false);
  const abortRef = useRef<AbortController | null>(null);

  const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

  useEffect(() => {
    fetch(`${API_URL}/intelligence`).then(r => r.json()).then(setIntelligence).catch(() => { });
    fetch(`${API_URL}/skills`).then(r => r.json()).then(setSkillTree).catch(() => { });
    fetch(`${API_URL}/templates`).then(r => r.json()).then(setTemplates).catch(() => { });
    fetch(`${API_URL}/memory`).then(r => r.json()).then(setMemory).catch(() => { });
    fetch(`${API_URL}/status`).then(r => r.json()).then(d => setRateLimited(d.rate_limited)).catch(() => { });
  }, [API_URL]);

  const refreshData = () => {
    fetch(`${API_URL}/intelligence`).then(r => r.json()).then(setIntelligence).catch(() => { });
    fetch(`${API_URL}/skills`).then(r => r.json()).then(setSkillTree).catch(() => { });
  };

  const startVoice = () => {
    const voiceWindow = window as Window & {
      SpeechRecognition?: SpeechRecognitionCtor;
      webkitSpeechRecognition?: SpeechRecognitionCtor;
    };
    const SR = voiceWindow.SpeechRecognition || voiceWindow.webkitSpeechRecognition;
    if (!SR) { alert("Voice input requires Chrome or Edge browser"); return; }
    setIsListening(true);
    const recognition = new SR();
    recognition.lang = "en-US";
    recognition.continuous = false;
    recognition.interimResults = false;
    recognition.onresult = (event: SpeechRecognitionEventLike) => {
      setIdea((prev) => prev + (prev ? " " : "") + event.results[0][0].transcript);
      setIsListening(false);
    };
    recognition.onerror = (event: SpeechRecognitionErrorEventLike) => {
      setIsListening(false);
      if (event.error === "not-allowed") alert("Microphone access denied.");
      else if (event.error === "network") alert("Network error. Speech requires internet.");
    };
    recognition.onend = () => setIsListening(false);
    try { recognition.start(); } catch { setIsListening(false); }
  };

  const optimizeIdea = async () => {
    if (!idea.trim()) return;
    setOptimizing(true);
    try {
      const res = await fetch(`${API_URL}/optimize`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ idea })
      });
      const data = await res.json();
      if (data.optimized_prompt) setIdea(data.optimized_prompt);
    } catch { } finally { setOptimizing(false); }
  };

  const submitFeedback = async (rating: number) => {
    if (!result || feedbackSubmitting) return;
    setFeedbackSubmitting(true);
    setFeedbackStatus("");
    try {
      const res = await fetch(`${API_URL}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          idea: result.idea || idea,
          code: result.final_code || "",
          rating,
          generated_files: result.code_files || [],
          provider: "autogenesis",
          auto_train: true,
          user_issues: userIssueText.trim(),
        }),
      });
      if (!res.ok) throw new Error("Feedback API request failed");
      setFeedbackRating(rating);
      setFeedbackStatus("Feedback saved. Training will use this rating.");
    } catch {
      setFeedbackStatus("Failed to save feedback. Please retry.");
    } finally {
      setFeedbackSubmitting(false);
    }
  };

  const getPreviewSrc = () => {
    if (!result?.all_code) return "";

    // Find HTML file
    let h = result.all_code["index.html"] || "";
    if (!h) {
      // Try to find any HTML file
      const htmlFile = Object.keys(result.all_code).find(f => f.endsWith(".html"));
      if (htmlFile) h = result.all_code[htmlFile];
    }
    if (!h) return "";

    // Find CSS file
    let c = result.all_code["styles.css"] || result.all_code["style.css"] || "";
    if (!c) {
      const cssFile = Object.keys(result.all_code).find(f => f.endsWith(".css"));
      if (cssFile) c = result.all_code[cssFile];
    }

    // Find JS file
    let j = result.all_code["main.js"] || result.all_code["script.js"] || "";
    if (!j) {
      const jsFile = Object.keys(result.all_code).find(f => f.endsWith(".js"));
      if (jsFile) j = result.all_code[jsFile];
    }

    // Build complete HTML - DON'T strip body, just inject CSS/JS
    let fullHtml = h;

    // If HTML has head, inject CSS there
    if (h.includes("</head>")) {
      fullHtml = h.replace("</head>", `<style>${c}</style></head>`);
    } else {
      fullHtml = `<!DOCTYPE html><html><head><style>${c}</style></head><body>${h}</body></html>`;
    }

    // If HTML has body end, inject JS there
    if (fullHtml.includes("</body>")) {
      fullHtml = fullHtml.replace("</body>", `<script>${j}</script></body>`);
    }

    return `data:text/html;charset=utf-8,${encodeURIComponent(fullHtml)}`;
  };

  const run = async (improve: boolean = false) => {
    let targetIdea = improve && result?.idea ? result.idea : idea;
    if (documentContext && !improve) {
      targetIdea = `${documentContext.prompt}\n\nUser Notes:\n${targetIdea}`;
    }
    if (!targetIdea.trim()) return;

    // Clear document context after submitting
    if (!improve) setDocumentContext(null);

    setLoading(true); setProgress(null); setResult(null); setSelectedFile("");
    setActivityLogs([]);
    setFeedbackRating(null);
    setFeedbackStatus("");
    setPreviewRuntimeUrl("");
    setPreviewRuntimeMessage("");
    setPreviewRuntimeLogs([]);
    setPreviewRuntimeLoading(false);
    abortRef.current = new AbortController();
    try {
      const res = await fetch(`${API_URL}/run-stream`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ idea: targetIdea, improve }), signal: abortRef.current.signal,
      });
      if (!res.body) throw new Error("No response body");
      const reader = res.body.getReader();
      const dec = new TextDecoder();

      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += dec.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.trim().startsWith("data: ")) {
            try {
              const u: ProgressUpdate = JSON.parse(line.trim().slice(6));
              setProgress(u);
              // Track agent activity for behind-the-scenes log
              if (u.message && u.step !== 'complete') {
                const agentName = (u.data as Record<string, unknown>)?.agent as string || u.step;
                const provider = (u.data as Record<string, unknown>)?.provider as string || '';
                setActivityLogs(prev => [...prev, {
                  time: new Date().toLocaleTimeString(),
                  agent: agentName,
                  message: u.message,
                  provider,
                }]);
              }
              const progressIntel = u.data?.intelligence as Intelligence | undefined;
              if (progressIntel) setIntelligence(progressIntel);
              if (u.step === "complete" && u.data) {
                const d = u.data as unknown as AgentResult;
                setResult(d);
                if (d.code_files?.length) setSelectedFile(d.code_files[0]);
                if (d.intelligence) setIntelligence(d.intelligence);
                refreshData();
              }
            } catch { } // Ignore partial JSON parse errors
          }
        }
      }
    } catch (e: unknown) {
      if (e instanceof Error && e.name === "AbortError") {
        console.log("Generation cancelled by user");
        return;
      }
      console.error("Streaming failed, falling back to standard request:", e);
      try {
        const res = await fetch(`${API_URL}/run`, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ idea: targetIdea, improve }),
        });
        const data = await res.json();
        if (data.result) {
          setResult(data.result);
          if (data.result.code_files?.length) setSelectedFile(data.result.code_files[0]);
          refreshData();
        }
      } catch (e2) {
        console.error("Fallback failed:", e2);
        // setResult(null); // Optional: show error state
      }
    } finally { setLoading(false); }
  };

  const hasWeb = result?.code_files?.some(f => f.endsWith(".html"));
  const hasFrameworkWeb = result?.code_files?.some(
    f =>
      /\.(tsx|jsx|vue|svelte)$/i.test(f) ||
      /package\.json|next\.config|vite\.config|nuxt\.config|angular\.json/i.test(f)
  );
  const previewSrc = hasWeb ? getPreviewSrc() : previewRuntimeUrl;
  const reviewScore10 = result?.review?.score_10 ?? ((result?.review?.score || 0) <= 1 ? (result?.review?.score || 0) * 10 : (result?.review?.score || 0));

  useEffect(() => {
    if (!result || !hasFrameworkWeb || hasWeb) {
      return;
    }
    let cancelled = false;
    let pollTimer: ReturnType<typeof setInterval> | null = null;

    const startFrameworkPreview = async () => {
      setPreviewRuntimeLoading(true);
      setPreviewRuntimeMessage("Starting framework preview runtime...");
      try {
        const response = await fetch(`${API_URL}/preview/start`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ project_path: "output" }),
        });
        const data = await response.json();
        if (cancelled) return;
        setPreviewRuntimeUrl(data.url || "");
        setPreviewRuntimeMessage(data.message || (data.success ? "Preview runtime started" : "Preview runtime failed"));
        setPreviewRuntimeLogs(Array.isArray(data.logs) ? data.logs.slice(-80) : []);

        pollTimer = setInterval(async () => {
          try {
            const statusRes = await fetch(`${API_URL}/preview/status`);
            const statusData = await statusRes.json();
            if (cancelled) return;
            setPreviewRuntimeUrl(statusData.url || "");
            setPreviewRuntimeMessage(statusData.message || "");
            setPreviewRuntimeLogs(Array.isArray(statusData.logs) ? statusData.logs.slice(-80) : []);
          } catch {
            // Keep previous state when polling fails.
          }
        }, 3000);
      } catch {
        if (cancelled) return;
        setPreviewRuntimeMessage("Failed to reach preview runtime service.");
      } finally {
        if (!cancelled) setPreviewRuntimeLoading(false);
      }
    };

    startFrameworkPreview();

    return () => {
      cancelled = true;
      if (pollTimer) clearInterval(pollTimer);
    };
  }, [result, hasFrameworkWeb, hasWeb, API_URL]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setIsUploading(true);
    setUploadProgressMessage("Uploading document...");

    const formData = new FormData();
    formData.append("file", file);

    try {
      const res = await fetch(`${API_URL}/ingest`, {
        method: "POST",
        body: formData,
      });

      if (!res.ok) throw new Error("Upload failed");
      if (!res.body) throw new Error("No response body");

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n\n");
        buffer = lines.pop() || "";

        for (const line of lines) {
          if (line.startsWith("data: ")) {
            try {
              const data = JSON.parse(line.slice(6));

              if (data.step === "error") {
                setUploadProgressMessage(`Error: ${data.message}`);
                setTimeout(() => setIsUploading(false), 3000);
                return;
              }

              else if (data.step === "processing_complete") {
                const structured = data.data.structured;
                const newPrompt = structured?.potential_prompt
                  ? `[Document: ${structured.title} | ${structured.type}]\n${structured.summary}\n\nBuild this:\n${structured.potential_prompt}`
                  : `[Parsed Document]\n${data.data.raw_text?.slice(0, 500)}...`;

                setDocumentContext({
                  title: structured?.title || "Uploaded Document",
                  type: structured?.type || "Document",
                  prompt: newPrompt
                });

                setUploadProgressMessage("Document parsed!");
                setTimeout(() => setIsUploading(false), 1500);
                return;
              }

              else {
                setUploadProgressMessage(data.message || "Processing...");
              }
            } catch (e) {
              console.error("Failed to parse SSE JSON", e);
            }
          }
        }
      }
    } catch (e) {
      console.error(e);
      setUploadProgressMessage("Upload connection failed.");
      setTimeout(() => setIsUploading(false), 3000);
    } finally {
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  // Check for Escape key to exit full screen
  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setIsFullScreen(false);
    };
    window.addEventListener("keydown", handleEsc);
    return () => window.removeEventListener("keydown", handleEsc);
  }, []);

  return (
    <div className="min-h-screen bg-[#000] text-[#fafafa] antialiased">
      {/* Nav */}
      <motion.nav
        initial={{ y: -20, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        className="fixed top-0 left-0 right-0 h-16 border-b border-white/5 bg-black/50 backdrop-blur-xl z-50 flex items-center justify-between px-6"
      >
        <div className="flex items-center gap-6">
          <Link href="/" className="flex items-center gap-3 hover:opacity-80 transition-opacity">
            <div className="w-6 h-6 rounded-md bg-white flex items-center justify-center">
              <Bot className="w-4 h-4 text-black" />
            </div>
            <span className="text-sm font-semibold tracking-wide">Autogenesis</span>
          </Link>
          <div className="h-5 w-px bg-white/10" />
          <button onClick={() => { setShowSkillTree(!showSkillTree); setShowMemory(false); }} className="text-xs font-medium text-neutral-400 hover:text-white transition-colors">
            Skills
          </button>
          <button onClick={() => { setShowMemory(!showMemory); setShowSkillTree(false); }} className="text-xs font-medium text-neutral-400 hover:text-white transition-colors">
            Memory
          </button>
        </div>
        <div className="flex items-center gap-6">
          {intelligence && (
            <div className="flex items-center gap-3 bg-white/5 px-3 py-1.5 rounded-full border border-white/5 cursor-help" title={`${intelligence.stage_name} Level`}>
              <span className="text-xs font-mono text-neutral-300">Level {intelligence.level}</span>
              <div className="w-24 h-1.5 bg-black rounded-full overflow-hidden shadow-inner">
                <div className="h-full bg-white shadow-[0_0_8px_rgba(255,255,255,0.8)] transition-all duration-1000 ease-out" style={{ width: `${skillTree?.progress_percent || intelligence.level}%` }} />
              </div>
            </div>
          )}
          <a href={`${API_URL}/export`} className="text-xs font-medium text-neutral-400 hover:text-white transition-colors">Export DB</a>
        </div>
      </motion.nav>

      <div className="max-w-5xl mx-auto px-6 pt-28 pb-52 relative">
        {/* Rate Limit Banner */}
        {rateLimited && (
          <div className="mb-4 px-4 py-2.5 rounded-lg bg-yellow-500/10 border border-yellow-500/30 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-yellow-400">!</span>
              <span className="text-xs text-yellow-400">Provider rate limited - backend will auto-fallback to alternate provider where available</span>
            </div>
            <span className="text-[10px] text-yellow-400/60">Resets in ~1 hour</span>
          </div>
        )}

        {/* Skill Tree Modal */}
        {showSkillTree && skillTree && (
          <div className="mb-6 rounded-lg border border-[#1a1a1a] bg-[#0a0a0a] overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#1a1a1a]">
              <div>
                <span className="text-sm font-medium">AI Skill Tree</span>
                <span className="ml-2 text-xs text-[#525252]">{skillTree.unlocked_count}/{skillTree.total_count} skills</span>
              </div>
              <button onClick={() => setShowSkillTree(false)} className="text-xs text-[#525252] hover:text-white">Close</button>
            </div>

            {/* Skill Tree Visual */}
            <div className="p-4 overflow-x-auto [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
              <div className="flex gap-1 min-w-max pr-4">
                {skillTree.stages.map((stage, i) => (
                  <div key={stage.name} className="flex items-center">
                    {/* Stage */}
                    <div className={`relative p-3 rounded-lg border transition-all duration-500 w-[130px] h-[140px] flex flex-col items-center justify-between ${stage.current ? "border-white/40 bg-white/5 shadow-[0_0_15px_rgba(255,255,255,0.05)]" :
                      stage.unlocked ? "border-white/10 bg-neutral-900/50" : "border-[#262626] bg-[#0a0a0a]"
                      }`}>
                      <div className="text-center mb-2">
                        <div className={`text-2xl font-light tracking-tight ${stage.unlocked ? "text-white" : "opacity-30"}`}>
                          {stage.name === "Baby" && "B"}
                          {stage.name === "Child" && "C"}
                          {stage.name === "Teen" && "T"}
                          {stage.name === "Adult" && "A"}
                          {stage.name === "Expert" && "E"}
                          {stage.name === "Sage" && "S"}
                        </div>
                        <div className={`text-[10px] font-medium tracking-widest uppercase mt-2 ${stage.current ? "text-white" : stage.unlocked ? "text-neutral-400" : "text-[#525252]"}`}>
                          {stage.name}
                        </div>
                        <div className="text-[9px] font-mono text-neutral-600 mt-1">LVL {stage.level_min}+</div>
                      </div>

                      {/* Skills */}
                      <div className="flex flex-wrap gap-1.5 justify-center mt-auto w-full px-2">
                        {stage.skills.slice(0, 3).map(skill => (
                          <div
                            key={skill.id}
                            title={skill.name}
                            className={`w-6 h-6 rounded-md flex items-center justify-center text-xs transition-all duration-300 ${skill.unlocked
                              ? "bg-white/5 border border-white/10 hover:border-white/30 hover:bg-white/10 hover:scale-110 cursor-default text-neutral-300"
                              : "bg-[#0a0a0a] border border-white/5 opacity-40 text-neutral-700"
                              }`}
                          >
                            {SKILL_ICONS[skill.id] || <Code2 className="w-3.5 h-3.5" />}
                          </div>
                        ))}
                      </div>

                      {/* Current indicator */}
                      {stage.current && (
                        <div className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full border-2 border-black bg-white shadow-[0_0_10px_rgba(255,255,255,0.8)]" />
                      )}
                    </div>

                    {/* Connector */}
                    {i < skillTree.stages.length - 1 && (
                      <div className={`w-8 h-px ${skillTree.stages[i + 1].unlocked ? "bg-white/20" : "bg-white/5"
                        }`} />
                    )}
                  </div>
                ))}
              </div>
            </div>

            {/* Progress bar */}
            <div className="px-4 pb-4">
              <div className="flex justify-between text-[10px] text-neutral-400 mb-2 uppercase tracking-widest font-medium">
                <span>Core Progression</span>
                <span className="text-white">{skillTree.progress_percent}%</span>
              </div>
              <div className="h-1 bg-white/5 rounded-full overflow-hidden border border-white/5">
                <div
                  className="h-full bg-white relative"
                  style={{ width: `${skillTree.progress_percent}%` }}
                >
                  <div className="absolute inset-0 bg-gradient-to-r from-transparent via-white/50 to-transparent animate-[shimmer_2s_infinite]" />
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Memory View */}
        {showMemory && (
          <div className="mb-6 rounded-lg border border-[#1a1a1a] bg-[#0a0a0a] overflow-hidden">
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#1a1a1a]">
              <div>
                <span className="text-sm font-medium">Project Memory</span>
                <span className="ml-2 text-xs text-[#525252]">{memory.length} projects</span>
              </div>
              <button onClick={() => setShowMemory(false)} className="text-xs text-[#525252] hover:text-white">Close</button>
            </div>
            {memory.length === 0 ? (
              <div className="p-6 text-center text-sm text-[#525252]">No projects yet. Generate your first!</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="bg-[#0f0f0f]">
                    <tr>
                      <th className="px-3 py-2 text-left text-[#525252]">#</th>
                      <th className="px-3 py-2 text-left text-[#525252]">Project</th>
                      <th className="px-3 py-2 text-left text-[#525252]">XP</th>
                      <th className="px-3 py-2 text-left text-[#525252]">Languages</th>
                      <th className="px-3 py-2 text-left text-[#525252]">Files</th>
                      <th className="px-3 py-2 text-left text-[#525252]">Quality</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1a1a1a]">
                    {memory.map((p) => (
                      <tr key={p.id} className="hover:bg-[#141414]">
                        <td className="px-3 py-2 text-[#404040]">{p.id}</td>
                        <td className="px-3 py-2 text-[#a3a3a3] max-w-[180px] truncate">{p.idea}</td>
                        <td className="px-3 py-2 text-emerald-400">+{p.xp_gained}</td>
                        <td className="px-3 py-2">
                          {p.languages.map((l) => (
                            <span key={l} className="mr-1 px-1.5 py-0.5 bg-[#1a1a1a] rounded text-[10px] text-[#737373]">{l}</span>
                          ))}
                        </td>
                        <td className="px-3 py-2 text-[#525252]">{p.file_count}</td>
                        <td className="px-3 py-2">
                          <span className={p.quality_score >= 8 ? "text-emerald-400" : "text-yellow-400"}>{p.quality_score}/10</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* Hero */}
        <motion.div
          initial={{ y: 20, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ duration: 0.6 }}
          className="text-center mb-10"
        >
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/5 border border-white/10 text-xs font-mono text-neutral-300 mb-6">
            <span className="w-2 h-2 rounded-full bg-white animate-pulse"></span>
            Autogenesis Core Engine
          </div>
          <h1 className="text-4xl md:text-5xl font-bold tracking-tight mb-4 bg-clip-text text-transparent bg-gradient-to-b from-white to-neutral-500">
            What are we building today?
          </h1>
          <p className="text-base text-neutral-400 max-w-xl mx-auto">
            Describe your project, architecture, or idea. The AI will design, generate, review, and fix the entire codebase autonomously.
          </p>
        </motion.div>

        {/* Templates */}
        <AnimatePresence>
          {templates.length > 0 && !result && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, height: 0 }}
              className="mb-8"
            >
              <div className="flex gap-3 flex-wrap justify-center max-w-3xl mx-auto">
                {templates.map((t) => (
                  <button
                    key={t.id}
                    onClick={() => setIdea(t.prompt)}
                    className="flex items-center gap-2 px-4 py-2 rounded-xl border border-white/5 bg-neutral-900/30 text-xs text-neutral-300 hover:border-white/20 hover:bg-neutral-800 transition-all hover:scale-105"
                    title={t.description}
                  >
                    <span className="text-base">{t.icon}</span>
                    <span className="font-medium">{t.name}</span>
                  </button>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>


        {/* Progress System */}
        <AnimatePresence>
          {loading && progress && (
            <motion.div
              initial={{ opacity: 0, height: 0, scale: 0.95 }}
              animate={{ opacity: 1, height: 'auto', scale: 1 }}
              exit={{ opacity: 0, height: 0, scale: 0.95 }}
              className="mb-8"
            >
              <div className="rounded-2xl border border-white/10 bg-neutral-900/50 backdrop-blur-md overflow-hidden p-6 shadow-2xl">

                {/* Mode Badge */}
                {progress.data && typeof progress.data.generation_mode === 'string' && (
                  <div className="mb-4 flex items-center gap-3">
                    <span className={`text-[10px] font-bold uppercase tracking-widest px-3 py-1 rounded-full border ${progress.data.generation_mode === 'simple'
                      ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400'
                      : progress.data.generation_mode === 'production'
                        ? 'bg-orange-500/10 border-orange-500/30 text-orange-400'
                        : 'bg-blue-500/10 border-blue-500/30 text-blue-400'
                      }`}>
                      {progress.data.generation_mode.toUpperCase()} MODE
                    </span>
                    <span className="text-[11px] text-neutral-500">{progress.message}</span>
                  </div>
                )}

                {/* Complexity Warning Banner */}
                {progress.step === 'complexity_warning' && (
                  <div className="mb-4 px-4 py-3 rounded-lg bg-orange-500/10 border border-orange-500/30">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-orange-400 text-sm font-semibold">⚠ Production Architecture Detected</span>
                    </div>
                    <p className="text-xs text-orange-300/80">
                      {(progress.data as Record<string, unknown>)?.message as string || 'This project requires backend infrastructure and production architecture.'}
                    </p>
                  </div>
                )}

                {/* Low Confidence Clarification Banner */}
                {progress.step === 'needs_clarification' && (
                  <div className="mb-4 px-4 py-3 rounded-lg bg-amber-500/10 border border-amber-500/30">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-amber-400 text-sm font-semibold">💡 Low Confidence Detection</span>
                    </div>
                    <p className="text-xs text-amber-300/80">
                      {progress.message}
                    </p>
                  </div>
                )}

                {/* Stages */}
                <div className="flex justify-between items-center mb-6 relative">
                  <div className="absolute left-0 right-0 top-1/2 h-px bg-white/10 -z-10 -translate-y-1/2"></div>
                  {[
                    { id: 'plan', label: 'Planning', icon: <Layers className="w-4 h-4" /> },
                    { id: 'code', label: 'Generating', icon: <Code2 className="w-4 h-4" /> },
                    { id: 'review', label: 'Reviewing', icon: <Bot className="w-4 h-4" /> },
                    { id: 'devops', label: 'Finalizing', icon: <Terminal className="w-4 h-4" /> }
                  ].map((stage, idx) => {
                    const isActive = progress.step === stage.id || progress.percent > (idx * 25 + 25);
                    const isDone = progress.percent >= (idx * 25 + 25);
                    return (
                      <div key={stage.id} className="flex flex-col items-center bg-neutral-900 px-2 rounded-full z-10">
                        <motion.div
                          animate={{
                            backgroundColor: isDone ? "#ffffff" : isActive ? "#333333" : "#000000",
                            color: isDone ? "#000000" : isActive ? "#ffffff" : "#a1a1aa",
                            borderColor: isActive || isDone ? "#ffffff" : "#27272a"
                          }}
                          className={`w-10 h-10 rounded-full border-2 flex items-center justify-center mb-2 transition-colors duration-500`}
                        >
                          {isDone ? <CheckCircle2 className="w-5 h-5" /> : stage.icon}
                        </motion.div>
                        <span className={`text-[10px] font-medium uppercase tracking-wider ${isActive ? 'text-white' : 'text-neutral-500'}`}>{stage.label}</span>
                      </div>
                    );
                  })}
                </div>

                {/* Progress Bar */}
                <div className="flex justify-between text-sm mb-2 font-medium">
                  <span className="text-white flex items-center gap-2">
                    <span className="flex h-2 w-2 relative">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-white opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-2 w-2 bg-white"></span>
                    </span>
                    {progress.message}
                  </span>
                  <span className="text-neutral-400 font-mono">{progress.percent}%</span>
                </div>
                <div className="h-1.5 bg-neutral-800 rounded-full overflow-hidden shadow-inner">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${progress.percent}%` }}
                    transition={{ type: "spring", stiffness: 50 }}
                    className="h-full bg-white shadow-[0_0_10px_rgba(255,255,255,0.5)]"
                  />
                </div>

                {/* Behind the Scenes — Agent Activity Log */}
                {activityLogs.length > 0 && (
                  <div className="mt-4 border-t border-white/5 pt-4">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-[10px] font-semibold uppercase tracking-wider text-neutral-500 flex items-center gap-1.5">
                        <Terminal className="w-3 h-3" /> Agent Activity
                      </span>
                      <span className="text-[10px] text-neutral-600">{activityLogs.length} events</span>
                    </div>
                    <div className="space-y-1 max-h-[160px] overflow-y-auto [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
                      {activityLogs.map((log, i) => (
                        <motion.div
                          key={i}
                          initial={{ opacity: 0, x: -10 }}
                          animate={{ opacity: 1, x: 0 }}
                          className="flex items-start gap-2 text-[11px] py-1 px-2 rounded bg-white/[0.02] hover:bg-white/[0.04] transition-colors"
                        >
                          <span className="text-neutral-600 font-mono shrink-0 w-16">{log.time}</span>
                          <span className={`font-semibold shrink-0 w-20 ${log.agent === 'architect' ? 'text-blue-400' :
                            log.agent === 'coder' ? 'text-emerald-400' :
                              log.agent === 'reviewer' ? 'text-amber-400' :
                                log.agent === 'devops' ? 'text-purple-400' :
                                  'text-neutral-400'
                            }`}>{log.agent}</span>
                          <span className="text-neutral-300 flex-1">{log.message}</span>
                          {log.provider && (
                            <span className="text-[9px] text-neutral-600 bg-white/5 px-1.5 py-0.5 rounded font-mono shrink-0">{log.provider}</span>
                          )}
                        </motion.div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* XP Gain + Actions */}
        {result?.xp_gained && (
          <div className="mb-4 flex items-center justify-between flex-wrap gap-2">
            <span className="text-xs text-[#737373]">
              +{result.xp_gained} XP earned{intelligence?.next_stage ? ` - ${intelligence.next_stage.xp_needed}% to next level` : ""}
            </span>
            <div className="flex gap-2">
              <button
                onClick={async () => {
                  const code = result.all_code?.[selectedFile] || "";
                  if (!code) return;
                  setExplaining(true);
                  try {
                    const res = await fetch(`${API_URL}/explain`, {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({ code, language: selectedFile.split(".").pop() || "Python" })
                    });
                    const data = await res.json();
                    setExplanations(data.explanations || []);
                  } catch { setExplanations([]); }
                  setExplaining(false);
                }}
                disabled={explaining}
                className="text-xs px-3 py-1.5 rounded border border-[#525252] text-[#737373] hover:border-white hover:text-white transition"
              >
                {explaining ? "..." : "Explain"}
              </button>
              <button
                onClick={async () => {
                  setDeployStatus("");
                  setDeployUrl("");
                  try {
                    const res = await fetch(`${API_URL}/deploy`, {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({
                        project_name: result.plan?.project_name || "autogenesis",
                        target: "vercel"
                      })
                    });
                    const data = await res.json();
                    if (!res.ok) {
                      setDeployStatus(data.detail || "Deployment failed");
                      return;
                    }
                    if (data.url) {
                      setDeployUrl(data.url);
                    }
                    setDeployStatus(data.message || "Deployment completed");
                  } catch {
                    setDeployStatus("Deployment request failed");
                  }
                }}
                className="text-xs px-3 py-1.5 rounded border border-emerald-500/50 text-emerald-400 hover:bg-emerald-500 hover:text-white transition"
              >
                Deploy to Vercel
              </button>
              <button
                onClick={() => run(true)}
                disabled={loading}
                className="text-xs px-3 py-1.5 rounded border border-[#7c3aed] text-[#7c3aed] hover:bg-[#7c3aed] hover:text-white transition disabled:opacity-30"
              >
                Build Again, But Better
              </button>
            </div>
          </div>
        )}

        {/* Feedback & Learning Section */}
        {result && (
          <div className="mb-4 rounded-2xl border border-white/10 bg-neutral-900/40 backdrop-blur-md overflow-hidden">
            <div className="px-5 py-4 border-b border-white/5">
              <div className="flex items-center gap-2 mb-1">
                <Sparkles className="w-4 h-4 text-violet-400" />
                <span className="text-sm font-semibold text-white">Help the AI Learn</span>
              </div>
              <span className="text-[10px] text-neutral-500">Your feedback directly improves future generations</span>
            </div>

            <div className="p-5 space-y-4">
              {/* Emoji Rating */}
              <div className="flex items-center gap-3">
                <span className="text-xs text-neutral-400 shrink-0">How was this?</span>
                <div className="flex gap-2">
                  {[
                    { rating: 1, emoji: '😞', label: 'Poor' },
                    { rating: 2, emoji: '😐', label: 'Okay' },
                    { rating: 3, emoji: '🙂', label: 'Good' },
                    { rating: 4, emoji: '😊', label: 'Great' },
                    { rating: 5, emoji: '🤩', label: 'Amazing' },
                  ].map(({ rating: r, emoji, label }) => (
                    <button
                      key={r}
                      onClick={() => submitFeedback(r)}
                      disabled={feedbackSubmitting || feedbackRating !== null}
                      className={`w-10 h-10 rounded-xl border transition-all duration-200 flex items-center justify-center text-lg hover:scale-110 ${feedbackRating === r
                        ? 'border-violet-500/50 bg-violet-500/20 scale-110 shadow-lg shadow-violet-500/20'
                        : feedbackRating !== null
                          ? 'border-white/5 bg-white/[0.02] opacity-40'
                          : 'border-white/10 bg-white/[0.03] hover:border-white/20 hover:bg-white/[0.06]'
                        }`}
                      title={label}
                    >
                      {emoji}
                    </button>
                  ))}
                </div>
                {feedbackRating !== null && (
                  <span className="text-xs text-emerald-400 flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" /> Saved
                  </span>
                )}
              </div>

              {/* User Issue Text Input */}
              <div>
                <label className="text-[10px] text-neutral-500 uppercase tracking-wider mb-2 block">Found an issue? Tell the AI what to fix next time</label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={userIssueText}
                    onChange={(e) => setUserIssueText(e.target.value)}
                    placeholder="e.g. The buttons don't work, the layout is broken on mobile..."
                    disabled={feedbackRating !== null && userIssueText.trim() !== ""}
                    className="flex-1 bg-white/[0.03] border border-white/10 rounded-xl px-4 py-2.5 text-xs text-white placeholder-neutral-600 focus:outline-none focus:border-violet-500/50 focus:ring-1 focus:ring-violet-500/20 transition-all disabled:opacity-40"
                  />
                  <button
                    onClick={() => {
                      if (userIssueText.trim()) {
                        submitFeedback(feedbackRating || 2);
                      }
                    }}
                    disabled={!userIssueText.trim() || feedbackSubmitting}
                    className="px-4 py-2.5 rounded-xl bg-violet-500/20 border border-violet-500/30 text-xs text-violet-300 hover:bg-violet-500/30 transition-all disabled:opacity-30 shrink-0 font-medium"
                  >
                    Submit Issue
                  </button>
                </div>
              </div>

              {/* Status */}
              {feedbackStatus && (
                <div className="text-[11px] text-emerald-400/80 flex items-center gap-1.5">
                  <BrainCircuit className="w-3.5 h-3.5" />
                  {feedbackStatus}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Deploy URL */}
        {deployUrl && (
          <div className="mb-4 px-4 py-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-emerald-400">OK</span>
              <span className="text-xs text-emerald-400">Deployed!</span>
              <a href={deployUrl} target="_blank" rel="noreferrer" className="text-xs text-white underline">{deployUrl}</a>
            </div>
            <button onClick={() => setDeployUrl("")} className="text-xs text-emerald-400/60 hover:text-white">x</button>
          </div>
        )}

        {deployStatus && !deployUrl && (
          <div className="mb-4 px-4 py-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
            {deployStatus}
          </div>
        )}

        {/* Explanations Panel */}
        {explanations.length > 0 && (
          <div className="mb-4 rounded-lg border border-[#1a1a1a] bg-[#0a0a0a] overflow-hidden">
            <div className="flex items-center justify-between px-4 py-2 border-b border-[#1a1a1a]">
              <span className="text-xs font-medium text-[#a78bfa]">Code Explanation</span>
              <button onClick={() => setExplanations([])} className="text-xs text-[#525252] hover:text-white">Close</button>
            </div>
            <div className="divide-y divide-[#1a1a1a]">
              {explanations.map((e, i) => (
                <div key={i} className="px-4 py-2 flex gap-3">
                  <span className="text-[10px] text-[#404040] w-6">L{e.line}</span>
                  <code className="text-xs text-[#737373] font-mono flex-1 truncate">{e.code}</code>
                  <span className="text-xs text-[#a3a3a3]">{e.explanation}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Results */}
        {result && (
          <div className="space-y-4">
            {result.failed && (
              <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-xs text-red-300">
                Generation failed quality gate after {result.total_attempts || 0} attempt(s): {result.failure_reason || "unknown failure"}
              </div>
            )}
            {/* Code Panel with Line Numbers */}
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              className="rounded-2xl border border-white/10 overflow-hidden shadow-2xl bg-[#050505]"
            >
              <div className="flex items-center overflow-x-auto border-b border-white/10 bg-neutral-900/80 backdrop-blur-md">
                <div className="flex flex-1">
                  {result.code_files?.map((f) => (
                    <button
                      key={f}
                      onClick={() => setSelectedFile(f)}
                      className={`px-4 py-3 text-xs transition-colors border-r border-white/5 whitespace-nowrap ${selectedFile === f
                        ? "bg-white/10 text-white font-medium shadow-[inset_0_-2px_0_0_#fff]"
                        : "text-neutral-400 hover:text-white hover:bg-white/5"
                        }`}
                    >
                      {f}
                    </button>
                  ))}
                </div>
                <button
                  onClick={() => {
                    navigator.clipboard.writeText(result.all_code?.[selectedFile] || "");
                    const btn = document.getElementById("copy-btn");
                    if (btn) { btn.textContent = "Copied!"; setTimeout(() => btn.textContent = "Copy", 1500); }
                  }}
                  id="copy-btn"
                  className="px-4 py-3 shrink-0 text-xs font-medium text-neutral-400 hover:text-white transition border-l border-white/10 hover:bg-white/5"
                >
                  Copy
                </button>
              </div>
              <div className="overflow-auto max-h-[500px] relative">
                <table className="w-full text-left border-collapse">
                  <tbody>
                    {(result.all_code?.[selectedFile] || "").split("\n").map((line, i) => {
                      const lineNum = i + 1;
                      return (
                        <tr key={i} className="group hover:bg-white/5 transition-colors">
                          <td className="px-3 py-1 text-[10px] text-neutral-600 select-none text-right border-r border-white/5 w-10 font-mono">
                            {lineNum}
                          </td>
                          <td className="px-4 py-1 text-xs font-mono text-neutral-300 whitespace-pre">
                            {line || " "}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </motion.div>

            {/* AI Learning Insights Panel — replaces old Error Panel */}
            <AnimatePresence>
              {result && !result.failed && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  className="rounded-2xl border border-white/10 overflow-hidden shadow-2xl backdrop-blur-md bg-neutral-900/40"
                >
                  <div className="px-5 py-4 border-b border-white/5 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500/20 to-blue-500/20 border border-violet-500/30 flex items-center justify-center">
                        <BrainCircuit className="w-4 h-4 text-violet-400" />
                      </div>
                      <div>
                        <span className="text-sm font-semibold text-white">AI Generation Insights</span>
                        <span className="text-[10px] text-neutral-500 block">What this generation learned &amp; produced</span>
                      </div>
                    </div>
                    {result.quality_gate?.quality_score !== undefined && (
                      <span className={`px-3 py-1 rounded-full text-[10px] uppercase tracking-wider font-bold border ${(result.quality_gate.quality_score || 0) >= 0.8 ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' :
                        (result.quality_gate.quality_score || 0) >= 0.6 ? 'bg-yellow-500/10 text-yellow-400 border-yellow-500/30' :
                          'bg-red-500/10 text-red-400 border-red-500/30'
                        }`}>
                        Quality: {((result.quality_gate.quality_score || 0) * 10).toFixed(1)}/10
                      </span>
                    )}
                  </div>

                  <div className="p-5 space-y-3">
                    {/* Generation Stats */}
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                      <div className="bg-white/[0.03] rounded-xl p-3 border border-white/5">
                        <div className="text-[10px] text-neutral-500 uppercase tracking-wider mb-1">Files</div>
                        <div className="text-lg font-semibold text-white">{result.code_files?.length || 0}</div>
                      </div>
                      <div className="bg-white/[0.03] rounded-xl p-3 border border-white/5">
                        <div className="text-[10px] text-neutral-500 uppercase tracking-wider mb-1">Attempts</div>
                        <div className="text-lg font-semibold text-white">{result.total_attempts || 1}</div>
                      </div>
                      <div className="bg-white/[0.03] rounded-xl p-3 border border-white/5">
                        <div className="text-[10px] text-neutral-500 uppercase tracking-wider mb-1">XP Gained</div>
                        <div className="text-lg font-semibold text-emerald-400">+{result.xp_gained || 0}</div>
                      </div>
                      <div className="bg-white/[0.03] rounded-xl p-3 border border-white/5">
                        <div className="text-[10px] text-neutral-500 uppercase tracking-wider mb-1">Gate</div>
                        <div className={`text-lg font-semibold ${result.quality_gate?.passed ? 'text-emerald-400' : 'text-amber-400'}`}>
                          {result.quality_gate?.passed ? '✓ Pass' : '△ Warn'}
                        </div>
                      </div>
                    </div>

                    {/* Summary */}
                    {result.review?.summary && (
                      <div className="bg-white/[0.02] rounded-xl p-3 border border-white/5">
                        <div className="text-[10px] text-neutral-500 uppercase tracking-wider mb-2 flex items-center gap-1.5">
                          <Sparkles className="w-3 h-3" /> Generation Summary
                        </div>
                        <p className="text-xs text-neutral-300 leading-relaxed">{result.review.summary}</p>
                      </div>
                    )}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Preview Panel */}
            <AnimatePresence>
              {(hasWeb || hasFrameworkWeb) && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="rounded-2xl border border-white/10 overflow-hidden shadow-2xl mt-8 bg-black relative"
                >
                  <div className="flex items-center gap-4 px-5 py-4 border-b border-white/10 bg-neutral-900/80 backdrop-blur-md">
                    <div className="flex gap-2 shrink-0 opacity-80">
                      <div className="w-3 h-3 rounded-full bg-red-500/20 border border-red-500/50" />
                      <div className="w-3 h-3 rounded-full bg-yellow-500/20 border border-yellow-500/50" />
                      <div className="w-3 h-3 rounded-full bg-green-500/20 border border-green-500/50" />
                    </div>
                    <div className="flex-1 overflow-hidden flex justify-center">
                      <div className="bg-black/50 border border-white/5 rounded-lg px-4 py-1.5 text-xs text-neutral-400 font-mono truncate max-w-sm flex items-center gap-2">
                        <span className="w-2 h-2 rounded-full bg-green-500 animate-pulse"></span>
                        {hasWeb ? "localhost:preview" : (previewRuntimeUrl || previewRuntimeMessage || "framework preview")}
                      </div>
                    </div>
                    <div className="shrink-0 flex gap-2">
                      <button onClick={() => setShowPreview(!showPreview)} className="h-8 px-3 rounded-lg bg-white/5 hover:bg-white/10 text-xs text-white transition-colors border border-white/5">
                        {showPreview ? "Hide" : "Show"}
                      </button>
                      <button onClick={() => setIsFullScreen(true)} className="h-8 px-3 rounded-lg bg-white/5 hover:bg-white/10 text-xs text-white transition-colors border border-white/5">
                        Expand
                      </button>
                    </div>
                  </div>

                  {showPreview && (
                    <motion.div
                      initial={{ height: 0 }}
                      animate={{ height: "auto" }}
                      className={`${hasWeb ? "bg-white" : "bg-neutral-950"} aspect-[16/10] max-h-[600px] w-full`}
                    >
                      {previewSrc ? (
                        <iframe src={previewSrc} className="w-full h-full border-0" sandbox="allow-scripts allow-same-origin allow-forms allow-popups" />
                      ) : (
                        <div className="h-full w-full flex flex-col items-center justify-center p-8 text-center bg-black/50">
                          {previewRuntimeLoading ? (
                            <div className="flex flex-col items-center gap-6">
                              <div className="relative w-12 h-12">
                                <div className="absolute inset-0 rounded-full border-2 border-white/10"></div>
                                <div className="absolute inset-0 rounded-full border-2 border-transparent border-t-white animate-spin"></div>
                              </div>
                              <p className="text-neutral-400 font-mono text-sm animate-pulse">Initializing execution sandbox...</p>
                            </div>
                          ) : (
                            <div className="p-6 rounded-2xl border border-white/5 bg-white/5 border-dashed max-w-sm">
                              <Terminal className="w-8 h-8 text-neutral-600 mb-4 mx-auto" />
                              <p className="text-sm text-neutral-400">{previewRuntimeMessage || "Preview runtime not available for this architectural pattern."}</p>
                            </div>
                          )}
                        </div>
                      )}
                    </motion.div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>

            {/* Runtime Logs */}
            {!hasWeb && hasFrameworkWeb && previewRuntimeLogs.length > 0 && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="rounded-2xl border border-white/10 bg-[#050505] overflow-hidden mt-6"
              >
                <div className="px-5 py-3 border-b border-white/10 text-xs font-semibold tracking-wide text-neutral-500 uppercase flex items-center gap-2 bg-neutral-900/50">
                  <Terminal className="w-4 h-4" /> Runtime Console
                </div>
                <div className="p-4 overflow-auto max-h-48 custom-scrollbar">
                  <pre className="m-0 text-[11px] leading-relaxed text-neutral-400 font-mono whitespace-pre-wrap">{previewRuntimeLogs.join("\n")}</pre>
                </div>
              </motion.div>
            )}

            {/* Full Screen Overlay */}
            {isFullScreen && (
              <div className="fixed inset-0 z-50 bg-[#000] flex flex-col">
                <div className="h-10 bg-[#0a0a0a] border-b border-[#1a1a1a] flex items-center justify-between px-4">
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-[#a3a3a3]">Local Preview</span>
                    <div className="bg-[#22c55e] w-1.5 h-1.5 rounded-full animate-pulse"></div>
                  </div>
                  <button
                    onClick={() => setIsFullScreen(false)}
                    className="text-xs bg-[#1a1a1a] border border-[#262626] px-3 py-1 rounded text-[#a3a3a3] hover:text-white transition"
                  >
                    Close (Esc)
                  </button>
                </div>
                <div className={`flex-1 ${hasWeb ? "bg-white" : "bg-[#050505]"}`}>
                  {previewSrc ? (
                    <iframe src={previewSrc} className="w-full h-full border-0" sandbox="allow-scripts allow-same-origin" />
                  ) : (
                    <div className="h-full w-full flex items-center justify-center text-xs text-[#737373]">
                      {previewRuntimeMessage || "Preview unavailable"}
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Resume Signals */}
            <AnimatePresence>
              {result.signals?.success && (
                <motion.div
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="rounded-2xl border border-white/10 overflow-hidden shadow-2xl bg-[#050505] mt-6"
                >
                  {/* Header */}
                  <div className="px-5 py-4 border-b border-white/10 bg-neutral-900/80 backdrop-blur-md flex items-center justify-between">
                    <div className="flex items-center gap-3">
                      <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-600/30 to-fuchsia-600/30 border border-violet-500/40 flex items-center justify-center">
                        <BrainCircuit className="w-5 h-5 text-violet-400" />
                      </div>
                      <div>
                        <span className="text-sm font-bold text-white">Resume Signals</span>
                        <span className="text-[10px] text-neutral-500 block">AI-generated career artifacts from your project</span>
                      </div>
                    </div>
                    <div className="flex items-center gap-3">
                      {result.signals.complexity_score && (
                        <div className="flex items-center gap-2">
                          <div className={`w-10 h-10 rounded-full border-2 flex items-center justify-center text-xs font-bold ${result.signals.complexity_score.total >= 70 ? 'border-emerald-500 text-emerald-400' :
                            result.signals.complexity_score.total >= 40 ? 'border-yellow-500 text-yellow-400' :
                              'border-neutral-500 text-neutral-400'
                            }`}>
                            {result.signals.complexity_score.total}
                          </div>
                          <span className="text-[10px] text-neutral-500">Complexity</span>
                        </div>
                      )}
                      <a
                        href={`${API_URL}/signals/latest`}
                        target="_blank"
                        rel="noreferrer"
                        className="text-xs px-3 py-1.5 rounded-lg bg-violet-500/20 border border-violet-500/30 text-violet-300 hover:bg-violet-500/30 transition-all font-medium"
                      >
                        Download All
                      </a>
                    </div>
                  </div>

                  {/* Sub-section tabs */}
                  <div className="flex border-b border-white/5 bg-neutral-900/40 px-2 overflow-x-auto">
                    {[
                      { key: 'architecture' as const, label: 'Architecture', icon: '🏗️' },
                      { key: 'metrics' as const, label: 'Metrics', icon: '📊' },
                      { key: 'resume' as const, label: 'Resume', icon: '📝' },
                      { key: 'interview' as const, label: 'Interview', icon: '🎯' },
                      { key: 'readme' as const, label: 'README', icon: '📖' },
                    ].map((tab) => (
                      <button
                        key={tab.key}
                        onClick={() => setSignalSection(tab.key)}
                        className={`px-4 py-3 text-xs transition-all border-b-2 whitespace-nowrap flex items-center gap-1.5 ${signalSection === tab.key
                          ? 'border-violet-500 text-white font-medium'
                          : 'border-transparent text-neutral-500 hover:text-white hover:border-white/20'
                          }`}
                      >
                        <span>{tab.icon}</span> {tab.label}
                      </button>
                    ))}
                  </div>

                  {/* Content */}
                  <div className="p-5 overflow-auto max-h-[600px]">
                    {/* Copy button */}
                    <div className="flex justify-end mb-3">
                      <button
                        onClick={() => {
                          const content = signalSection === 'metrics'
                            ? JSON.stringify(result.signals?.metrics || {}, null, 2)
                            : (result.signals?.artifacts?.[signalSection] || '');
                          navigator.clipboard.writeText(content);
                        }}
                        className="text-[10px] px-3 py-1 rounded-lg bg-white/5 text-neutral-400 hover:text-white hover:bg-white/10 transition-all border border-white/5"
                      >
                        Copy
                      </button>
                    </div>

                    {signalSection === 'metrics' && result.signals?.metrics && (
                      <div className="space-y-4">
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                          {[
                            { label: 'Files', value: result.signals.metrics.total_files, color: 'text-white' },
                            { label: 'Lines of Code', value: result.signals.metrics.total_loc?.toLocaleString(), color: 'text-white' },
                            { label: 'Quality', value: `${((result.signals.metrics.quality_score || 0) * 100).toFixed(0)}%`, color: 'text-emerald-400' },
                            { label: 'Attempts', value: result.signals.metrics.total_attempts, color: 'text-white' },
                          ].map((stat, i) => (
                            <div key={i} className="bg-white/[0.03] rounded-xl p-4 border border-white/5">
                              <div className="text-[10px] text-neutral-500 uppercase tracking-wider mb-1">{stat.label}</div>
                              <div className={`text-2xl font-bold ${stat.color}`}>{stat.value}</div>
                            </div>
                          ))}
                        </div>
                        {result.signals.complexity_score && (
                          <div className="bg-white/[0.02] rounded-xl p-4 border border-white/5">
                            <div className="text-[10px] text-neutral-500 uppercase tracking-wider mb-3">Complexity Breakdown</div>
                            <div className="space-y-2">
                              {[
                                { label: 'Architecture', value: result.signals.complexity_score.architecture_complexity, max: 20 },
                                { label: 'Systems Depth', value: result.signals.complexity_score.systems_depth, max: 20 },
                                { label: 'AI Integration', value: result.signals.complexity_score.ai_integration, max: 20 },
                                { label: 'Production Ready', value: result.signals.complexity_score.production_readiness, max: 20 },
                                { label: 'Novelty', value: result.signals.complexity_score.novelty, max: 20 },
                              ].map((dim, i) => (
                                <div key={i} className="flex items-center gap-3">
                                  <span className="text-xs text-neutral-400 w-28 shrink-0">{dim.label}</span>
                                  <div className="flex-1 h-2 bg-white/5 rounded-full overflow-hidden">
                                    <div
                                      className="h-full bg-gradient-to-r from-violet-600 to-fuchsia-500 rounded-full transition-all"
                                      style={{ width: `${(dim.value / dim.max) * 100}%` }}
                                    />
                                  </div>
                                  <span className="text-xs text-neutral-500 w-8 text-right">{dim.value}/{dim.max}</span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                        {result.signals.benchmarks && (
                          <div className="bg-white/[0.02] rounded-xl p-4 border border-white/5">
                            <div className="text-[10px] text-neutral-500 uppercase tracking-wider mb-3">Benchmarks</div>
                            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                              {[
                                { label: 'Gen Time', value: `${result.signals.benchmarks.generation_time_seconds}s` },
                                { label: 'Files/sec', value: result.signals.benchmarks.files_per_second },
                                { label: 'LOC/sec', value: result.signals.benchmarks.loc_per_second },
                              ].map((b, i) => (
                                <div key={i} className="text-center">
                                  <div className="text-lg font-semibold text-white">{b.value}</div>
                                  <div className="text-[10px] text-neutral-500">{b.label}</div>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    {signalSection !== 'metrics' && (
                      <div className="prose prose-invert prose-sm max-w-none">
                        <pre className="whitespace-pre-wrap text-xs text-neutral-300 leading-relaxed font-sans bg-transparent p-0 m-0">
                          {result.signals?.artifacts?.[signalSection] || 'No content available for this section.'}
                        </pre>
                      </div>
                    )}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Extras */}
            {result.extras && (
              <div className="flex items-center gap-3 text-xs text-[#525252]">
                <span className="text-[#737373]">Also generated:</span>
                <span className="px-2 py-1 bg-[#1a1a1a] rounded">Tests</span>
                <span className="px-2 py-1 bg-[#1a1a1a] rounded">CI/CD</span>
                <span className="px-2 py-1 bg-[#1a1a1a] rounded">Dockerfile</span>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Sticky Input Bar — outside content wrapper so it never overlaps results */}
      <div className="fixed bottom-0 left-0 right-0 p-4 md:p-6 bg-gradient-to-t from-black via-black to-transparent pointer-events-none z-40">
        <div className="max-w-4xl mx-auto relative pointer-events-auto flex flex-col items-center">

          <AnimatePresence>
            {(isUploading || uploadProgressMessage) && (
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.95 }}
                className="mb-2 z-50 flex items-center gap-2 bg-violet-600/90 backdrop-blur-md border border-violet-400/30 shadow-lg shadow-violet-500/20 text-white px-4 py-2 rounded-full text-sm font-medium"
              >
                {isUploading && <div className="w-4 h-4 rounded-full border-2 border-white/30 border-t-white animate-spin" />}
                {uploadProgressMessage}
              </motion.div>
            )}
          </AnimatePresence>

          <motion.div
            initial={{ y: 20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            className="w-full rounded-2xl border border-white/10 bg-black/60 backdrop-blur-2xl shadow-2xl overflow-hidden p-2 flex flex-col md:flex-row gap-2 items-end md:items-center"
          >
            <div className="w-full relative flex flex-col justify-end">
              {documentContext && (
                <div className="mx-2 mt-2 mb-1 flex items-center justify-between bg-violet-500/10 border border-violet-500/20 text-violet-300 px-3 py-1.5 rounded-lg">
                  <div className="flex items-center gap-2 text-xs">
                    <Paperclip className="w-3.5 h-3.5" />
                    <span className="font-medium truncate max-w-[150px] sm:max-w-xs">{documentContext.title}</span>
                    <span className="opacity-60 hidden sm:inline">({documentContext.type}) attached</span>
                  </div>
                  <button onClick={() => setDocumentContext(null)} className="hover:text-white transition-colors" title="Remove attachment">
                    &times;
                  </button>
                </div>
              )}
              <textarea
                className="w-full bg-transparent p-3 text-base text-white placeholder-neutral-500 resize-none focus:outline-none min-h-[60px] max-h-[300px] overflow-y-auto [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]"
                rows={1}
                placeholder="Describe your next great app..."
                value={idea}
                onChange={(e) => {
                  setIdea(e.target.value);
                  e.target.style.height = 'auto';
                  e.target.style.height = (e.target.scrollHeight) + 'px';
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    if (idea.trim() && !loading) run(false);
                  }
                }}
                disabled={loading}
              />
            </div>
            <div className="flex items-center gap-2 px-2 pb-2 md:pb-0 shrink-0 self-end md:self-auto w-full md:w-auto justify-between md:justify-end">
              <div className="flex gap-2">
                <input
                  type="file"
                  ref={fileInputRef}
                  onChange={handleFileUpload}
                  className="hidden"
                  accept=".pdf,.png,.jpg,.jpeg,.txt,.md,.csv,.json"
                />
                <button
                  onClick={() => fileInputRef.current?.click()}
                  disabled={loading || isUploading}
                  className={`p-2 rounded-xl transition-colors ${isUploading ? "bg-violet-500/20 text-violet-400" : "bg-white/5 text-neutral-400 hover:text-white hover:bg-white/10"} disabled:opacity-30`}
                  title="Upload Document"
                >
                  <Paperclip className="w-5 h-5" />
                </button>
                <button
                  onClick={startVoice}
                  className={`p-2 rounded-xl transition-colors ${isListening ? "bg-red-500/20 text-red-400" : "bg-white/5 text-neutral-400 hover:text-white hover:bg-white/10"}`}
                  title="Voice input"
                >
                  <Bot className="w-5 h-5" />
                </button>
                <button
                  onClick={optimizeIdea}
                  disabled={optimizing || !idea.trim()}
                  className="p-2 rounded-xl text-neutral-400 hover:text-white hover:bg-white/10 transition disabled:opacity-30"
                  title="Optimize Prompt"
                >
                  <Sparkles className="w-5 h-5" />
                </button>
              </div>
              <button
                onClick={loading ? () => abortRef.current?.abort() : () => run(false)}
                disabled={!idea.trim() && !loading}
                className={`h-10 px-4 rounded-xl font-medium transition-all shadow-lg flex items-center justify-center gap-2 ${loading ? "bg-red-500 text-white hover:bg-red-600" : "bg-white text-black hover:bg-neutral-200"}`}
              >
                {loading ? (
                  "Stop"
                ) : (
                  <>
                    Generate <Send className="w-4 h-4" />
                  </>
                )}
              </button>
            </div>
          </motion.div>
        </div>
      </div>
    </div >
  );
}

