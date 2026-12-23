"use client";

import React, { useRef } from "react";
import { motion } from "framer-motion";
import { ArrowRight, Bot, Database, GitPullRequest, Code2, ShieldCheck, Terminal, Layers, Check, X } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";

// A subtle particle background effect
const GridBackground = () => (
  <div className="absolute inset-0 pointer-events-none z-0 overflow-hidden">
    <div className="absolute inset-0 bg-[linear-gradient(to_right,#1f1f1f_1px,transparent_1px),linear-gradient(to_bottom,#1f1f1f_1px,transparent_1px)] bg-[size:4rem_4rem] [mask-image:radial-gradient(ellipse_60%_50%_at_50%_0%,#000_70%,transparent_100%)] opacity-30" />
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 2 }}
      className="absolute top-0 inset-x-0 h-[500px] bg-gradient-to-b from-white/5 to-transparent blur-3xl"
    />
  </div>
);

const Hero = ({ onScrollToArch }: { onScrollToArch: () => void }) => {
  return (
    <section className="relative min-h-[90vh] flex flex-col items-center justify-center pt-24 pb-16 px-4 z-10">
      <GridBackground />
      <div className="max-w-4xl mx-auto text-center relative z-10">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, ease: "easeOut" }}
        >
          <div className="inline-flex items-center rounded-full border border-white/10 bg-white/5 px-3 py-1 text-sm text-neutral-300 backdrop-blur-sm mb-8">
            <span className="flex h-2 w-2 rounded-full bg-white mr-2 animate-pulse"></span>
            Autogenesis
          </div>
          <h1 className="text-5xl md:text-7xl font-bold tracking-tight mb-6 bg-clip-text text-transparent bg-gradient-to-b from-white to-neutral-500">
            The Self-Evolving AI Developer
          </h1>
          <p className="text-xl md:text-2xl text-neutral-400 mb-10 max-w-2xl mx-auto leading-relaxed">
            Autonomous multi-agent software generation with persistent memory, self-improving feedback loops, and automated deployment.
          </p>

          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link href="/agent" passHref>
              <Button size="lg" className="rounded-full px-8 h-14 text-base gap-2 group">
                Run the agent
                <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
              </Button>
            </Link>
            <Button size="lg" variant="outline" className="rounded-full px-8 h-14 text-base backdrop-blur-sm" onClick={onScrollToArch}>
              View Architecture
            </Button>
          </div>
        </motion.div>
      </div>

      <motion.div
        initial={{ opacity: 0, y: 40 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 1, delay: 0.3 }}
        className="mt-20 w-full max-w-5xl rounded-2xl border border-white/10 bg-neutral-950/50 backdrop-blur-xl shadow-2xl overflow-hidden relative z-10"
      >
        <div className="flex items-center px-4 py-3 border-b border-white/5 bg-neutral-900/50">
          <div className="flex space-x-2">
            <div className="w-3 h-3 rounded-full bg-red-500/20 border border-red-500/50"></div>
            <div className="w-3 h-3 rounded-full bg-yellow-500/20 border border-yellow-500/50"></div>
            <div className="w-3 h-3 rounded-full bg-green-500/20 border border-green-500/50"></div>
          </div>
          <div className="mx-auto text-xs text-neutral-500 font-mono">autogenesis-pipeline.log</div>
        </div>
        <div className="p-6 font-mono text-sm text-neutral-400 space-y-2 h-[200px] overflow-hidden relative">
          <motion.div
            initial={{ y: 20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{ delay: 0.8 }}
          >
            <span className="text-green-400">➜</span> <span className="text-blue-400">architect</span> Generating project schema and component tree...
          </motion.div>
          <motion.div
            initial={{ y: 20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{ delay: 1.4 }}
          >
            <span className="text-green-400">➜</span> <span className="text-purple-400">coder</span> Writing implementation for 12 files...
          </motion.div>
          <motion.div
            initial={{ y: 20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{ delay: 2.2 }}
          >
            <span className="text-green-400">➜</span> <span className="text-yellow-400">reviewer</span> Quality gate score: 0.65 (Below threshold 0.85)
          </motion.div>
          <motion.div
            initial={{ y: 20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{ delay: 2.8 }}
          >
            <span className="text-green-400">➜</span> <span className="text-purple-400">coder</span> Iteration 2: Fixing 4 review issues...
          </motion.div>
          <motion.div
            initial={{ y: 20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{ delay: 3.5 }}
          >
            <span className="text-green-400">➜</span> <span className="text-yellow-400">reviewer</span> Quality gate score: 0.92 (Passed)
          </motion.div>
          <motion.div
            initial={{ y: 20, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            transition={{ delay: 4.0 }}
          >
            <span className="text-green-400">➜</span> <span className="text-white">devops</span> Building Docker container... Done in 4.2s.
          </motion.div>
          <div className="absolute bottom-0 left-0 right-0 h-10 bg-gradient-to-t from-neutral-950/50 to-transparent"></div>
        </div>
      </motion.div>
    </section>
  );
};

const ConceptCards = () => {
  const concepts = [
    { icon: <Bot className="w-6 h-6 mb-4 text-white" />, title: "Multi-Agent Architecture", desc: "Specialized Architect, Coder, Reviewer, and DevOps agents working in parallel." },
    { icon: <Database className="w-6 h-6 mb-4 text-white" />, title: "Persistent Memory", desc: "Learns from past projects to avoid repeating mistakes and establish coding patterns." },
    { icon: <GitPullRequest className="w-6 h-6 mb-4 text-white" />, title: "Self-Improving Loop", desc: "Automated quality gating and feedback iteration via simulated execution sandboxes." }
  ];

  return (
    <section className="py-24 px-4 bg-black relative z-10">
      <div className="max-w-6xl mx-auto">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {concepts.map((concept, i) => (
            <motion.div
              key={i}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.1, duration: 0.5 }}
              whileHover={{ y: -5, transition: { duration: 0.2 } }}
              className="p-8 rounded-2xl bg-neutral-900/30 border border-white/5 hover:border-white/20 transition-colors backdrop-blur-sm"
            >
              <div className="p-3 bg-white/5 rounded-xl inline-block mb-4 border border-white/10">
                {concept.icon}
              </div>
              <h3 className="text-xl font-semibold mb-3">{concept.title}</h3>
              <p className="text-neutral-400 leading-relaxed">{concept.desc}</p>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
};

const HowItWorks = () => {
  const steps = [
    { name: "Prompt", desc: "User intent" },
    { name: "Plan", desc: "Architect designs schema" },
    { name: "Generate", desc: "Coder builds files" },
    { name: "Review", desc: "Quality gate scoring" },
    { name: "Improve", desc: "Targeted iteration" },
    { name: "Deploy", desc: "DevOps containerizes" }
  ];

  return (
    <section className="py-32 px-4 border-t border-white/5 bg-neutral-950">
      <div className="max-w-6xl mx-auto text-center">
        <h2 className="text-3xl md:text-5xl font-bold mb-16">The Generation Pipeline</h2>

        <div className="relative">
          {/* Connecting Line */}
          <div className="absolute top-1/2 left-0 right-0 h-px bg-white/10 -translate-y-1/2 hidden md:block z-0"></div>

          <div className="grid grid-cols-2 md:grid-cols-6 gap-8 md:gap-4 relative z-10">
            {steps.map((step, i) => (
              <motion.div
                key={i}
                initial={{ opacity: 0, scale: 0.8 }}
                whileInView={{ opacity: 1, scale: 1 }}
                viewport={{ once: true }}
                transition={{ delay: i * 0.1, duration: 0.4 }}
                className="flex flex-col items-center"
              >
                <div className="w-12 h-12 rounded-full bg-black border-2 border-white/20 flex items-center justify-center mb-4 text-sm font-bold text-white shadow-[0_0_15px_rgba(255,255,255,0.1)]">
                  {i + 1}
                </div>
                <h4 className="text-lg font-medium mb-1">{step.name}</h4>
                <p className="text-xs text-neutral-500">{step.desc}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
};

const Comparison = () => {
  const features = [
    { name: "Generate full projects from prompt", auto: "yes", cursor: "yes", claude: "yes", cli: "yes" },
    { name: "Production-reliable output consistently", auto: "no", cursor: "yes", claude: "yes", cli: "partial" },
    { name: "Persistent memory across sessions", auto: "yes", cursor: "no", claude: "no", cli: "partial" },
    { name: "Self-improvement via feedback loop", auto: "partial", cursor: "no", claude: "no", cli: "no" },
    { name: "Multi-agent architecture", auto: "yes", cursor: "no", claude: "no", cli: "yes" },
    { name: "Autonomous plan → build → test → fix loop", auto: "partial", cursor: "no", claude: "no", cli: "yes" },
    { name: "IDE-level editing experience", auto: "no", cursor: "yes", claude: "no", cli: "no" },
    { name: "Real execution environment integration", auto: "partial", cursor: "yes", claude: "no", cli: "yes" },
    { name: "Deployment automation", auto: "partial", cursor: "no", claude: "no", cli: "partial" },
    { name: "Stable preview/runtime environment", auto: "no", cursor: "yes", claude: "no", cli: "partial" },
    { name: "Code quality consistency", auto: "partial", cursor: "yes", claude: "yes", cli: "partial" },
    { name: "Learning from previous projects", auto: "partial", cursor: "no", claude: "no", cli: "no" },
    { name: "User-friendly polished UX", auto: "partial", cursor: "yes", claude: "yes", cli: "no" },
    { name: "Scales to large real repos reliably", auto: "no", cursor: "yes", claude: "yes", cli: "partial" },
    { name: "Runs autonomously without supervision", auto: "partial", cursor: "no", claude: "no", cli: "yes" },
    { name: "Commercial maturity", auto: "no", cursor: "yes", claude: "yes", cli: "partial" },
    { name: "Research novelty", auto: "yes", cursor: "partial", claude: "no", cli: "partial" },
    { name: "Unique growth/XP mechanics", auto: "yes", cursor: "no", claude: "no", cli: "no" },
  ];

  const renderIcon = (status: string) => {
    if (status === "yes") return <Check className="w-5 h-5 text-white mx-auto" />;
    if (status === "no") return <X className="w-4 h-4 text-neutral-600 mx-auto" />;
    return <span className="text-xs text-neutral-500 font-medium tracking-wide">(Partial)</span>;
  };

  return (
    <section className="py-24 px-4 bg-black border-t border-white/5 relative z-10">
      <div className="max-w-5xl mx-auto">
        <div className="text-center mb-16">
          <h2 className="text-3xl md:text-5xl font-bold mb-4">How Autogenesis Compares</h2>
          <p className="text-neutral-400 text-lg">A different paradigm for software creation.</p>
        </div>

        <div className="overflow-x-auto rounded-2xl border border-white/10 bg-neutral-900/20 backdrop-blur-sm">
          <table className="w-full text-left border-collapse min-w-[800px]">
            <thead>
              <tr className="border-b border-white/10 bg-black/50">
                <th className="py-5 px-6 text-sm font-medium text-neutral-400 w-[35%]">Capability</th>
                <th className="py-5 px-6 text-sm font-bold text-white text-center bg-white/5 border-l border-r border-white/10">Autogenesis</th>
                <th className="py-5 px-4 text-sm font-medium text-neutral-400 text-center">Cursor</th>
                <th className="py-5 px-4 text-sm font-medium text-neutral-400 text-center">Claude / ChatGPT</th>
                <th className="py-5 px-4 text-sm font-medium text-neutral-400 text-center">Agent CLIs</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {features.map((f, i) => (
                <motion.tr
                  key={i}
                  initial={{ opacity: 0, y: 10 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true }}
                  transition={{ delay: i * 0.05 }}
                  className="hover:bg-white/[0.02] transition-colors group"
                >
                  <td className="py-4 px-6 text-sm text-neutral-300 font-medium group-hover:text-white transition-colors">{f.name}</td>
                  <td className="py-4 px-6 text-center bg-white/[0.03] border-l border-r border-white/10">{renderIcon(f.auto)}</td>
                  <td className="py-4 px-4 text-center">{renderIcon(f.cursor)}</td>
                  <td className="py-4 px-4 text-center">{renderIcon(f.claude)}</td>
                  <td className="py-4 px-4 text-center">{renderIcon(f.cli)}</td>
                </motion.tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
};

const Ecosystem = () => {
  const integrations = [
    {
      name: "CodeRabbit",
      desc: "AI-powered code reviews and PR summaries.",
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className="w-8 h-8 text-neutral-300 group-hover:text-white transition-colors">
          <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
          <path d="M9 10h.01" />
          <path d="M15 10h.01" />
          <path d="M12 14c-1.5 0-2-.5-2-.5" />
        </svg>
      )
    },
    {
      name: "Oumi",
      desc: "Personalized RLHF state optimization.",
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className="w-8 h-8 text-neutral-300 group-hover:text-white transition-colors">
          <circle cx="12" cy="12" r="10" />
          <path d="M12 6v6l4 2" />
        </svg>
      )
    },
    {
      name: "Kestra",
      desc: "Orchestrating agent workflows and pipelines.",
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className="w-8 h-8 text-neutral-300 group-hover:text-white transition-colors">
          <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
          <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
          <line x1="12" y1="22.08" x2="12" y2="12" />
        </svg>
      )
    },
    {
      name: "Vercel",
      desc: "Instant serverless global deployments.",
      icon: (
        <svg viewBox="0 0 24 24" fill="currentColor" className="w-8 h-8 text-neutral-300 group-hover:text-white transition-colors">
          <path d="M12 1L24 22H0L12 1Z" />
        </svg>
      )
    },
    {
      name: "Groq",
      desc: "Ultra-low latency LLM inference API.",
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className="w-8 h-8 text-neutral-300 group-hover:text-white transition-colors">
          <path d="M18 10h-1.26A8 8 0 1 0 9 20h9a2 2 0 0 0 2-2v-8Z" />
          <polyline points="15 5 15 15 20 15" />
        </svg>
      )
    },
    {
      name: "Claude & OpenAI",
      desc: "State-of-the-art foundation models.",
      icon: (
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" className="w-8 h-8 text-neutral-300 group-hover:text-white transition-colors">
          <path d="M12 2A10 10 0 0 0 2 12c0 4.42 2.87 8.17 6.84 9.5c.5.08.66-.23.66-.5v-1.69c-2.77.6-3.36-1.34-3.36-1.34c-.45-1.15-1.11-1.46-1.11-1.46c-.9-.62.07-.6.07-.6c1 .07 1.53 1.03 1.53 1.03c.87 1.52 2.34 1.07 2.91.83c.09-.65.35-1.09.63-1.34c-2.22-.25-4.55-1.11-4.55-4.92c0-1.11.38-2 1.03-2.71c-.1-.25-.45-1.29.1-2.64c0 0 .84-.27 2.75 1.02c.79-.22 1.65-.33 2.5-.33c.85 0 1.71.11 2.5.33c1.91-1.29 2.75-1.02 2.75-1.02c.55 1.35.2 2.39.1 2.64c.65.71 1.03 1.6 1.03 2.71c0 3.82-2.34 4.66-4.57 4.91c.36.31.69.92.69 1.85V21c0 .27.16.59.67.5C19.14 20.16 22 16.42 22 12A10 10 0 0 0 12 2z" />
        </svg>
      )
    }
  ];

  return (
    <section className="py-24 px-4 bg-black relative z-10 border-t border-white/5">
      <div className="max-w-6xl mx-auto">
        <div className="text-center mb-16">
          <h2 className="text-3xl md:text-5xl font-bold mb-4">Ecosystem Integrations</h2>
          <p className="text-neutral-400 text-lg">Natively powered by modern developer tools.</p>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {integrations.map((item, i) => (
            <motion.div
              key={i}
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.1, duration: 0.5 }}
              whileHover={{ y: -5 }}
              className="group p-8 rounded-2xl bg-neutral-900/20 border border-white/5 hover:border-white/20 transition-all duration-300 relative overflow-hidden"
            >
              <div className="absolute inset-0 bg-gradient-to-br from-white/[0.04] to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-500" />
              <div className="relative z-10">
                <div className="w-16 h-16 rounded-2xl bg-neutral-950 border border-white/10 flex items-center justify-center mb-6 group-hover:scale-110 group-hover:shadow-[0_0_20px_rgba(255,255,255,0.05)] transition-all duration-300">
                  {item.icon}
                </div>
                <h3 className="text-xl font-semibold mb-2 text-white/90">{item.name}</h3>
                <p className="text-neutral-400 leading-relaxed text-sm">{item.desc}</p>
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
};

const Architecture = ({ archRef }: { archRef: React.RefObject<HTMLDivElement | null> }) => {
  return (
    <section ref={archRef} className="py-32 px-4 bg-black">
      <div className="max-w-6xl mx-auto">
        <div className="text-center mb-16">
          <h2 className="text-3xl md:text-5xl font-bold mb-4">Under the Hood</h2>
          <p className="text-neutral-400 text-lg">Four specialized agents orchestrate the software lifecycle.</p>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 30 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          className="relative rounded-3xl border border-white/10 bg-neutral-900/20 p-8 md:p-12 overflow-hidden"
        >
          {/* Minimalist Diagram */}
          <div className="flex flex-col md:flex-row items-stretch justify-between gap-6 relative z-10">
            {/* Orchestrator */}
            <div className="flex-1 rounded-2xl border border-white/20 bg-black p-6 relative">
              <div className="absolute -top-3 left-6 px-2 bg-black text-xs font-mono text-white/60">Orchestrator</div>
              <div className="space-y-4">
                <div className="p-4 rounded-xl border border-white/10 bg-white/5 flex items-center gap-4">
                  <Layers className="text-blue-400 w-5 h-5" />
                  <div>
                    <h5 className="font-semibold text-sm">Architect Agent</h5>
                    <p className="text-xs text-neutral-500">System design & component tree</p>
                  </div>
                </div>
                <div className="p-4 rounded-xl border border-white/10 bg-white/5 flex items-center gap-4">
                  <Code2 className="text-purple-400 w-5 h-5" />
                  <div>
                    <h5 className="font-semibold text-sm">Coder Agent</h5>
                    <p className="text-xs text-neutral-500">File generation & targeted fixes</p>
                  </div>
                </div>
                <div className="p-4 rounded-xl border border-white/10 bg-white/5 flex items-center gap-4">
                  <ShieldCheck className="text-yellow-400 w-5 h-5" />
                  <div>
                    <h5 className="font-semibold text-sm">Reviewer Agent</h5>
                    <p className="text-xs text-neutral-500">Static analysis & quality scoring</p>
                  </div>
                </div>
                <div className="p-4 rounded-xl border border-white/10 bg-white/5 flex items-center gap-4">
                  <Terminal className="text-white w-5 h-5" />
                  <div>
                    <h5 className="font-semibold text-sm">DevOps Agent</h5>
                    <p className="text-xs text-neutral-500">Tests, CI/CD, Containerization</p>
                  </div>
                </div>
              </div>
            </div>

            {/* Platform Layer */}
            <div className="flex-1 flex flex-col gap-6">
              <div className="flex-1 rounded-2xl border border-white/10 bg-neutral-950 p-6 flex flex-col justify-center">
                <h5 className="font-semibold mb-2">Quality Gate Sandbox</h5>
                <p className="text-sm text-neutral-400">Code is executed in an isolated subprocess. Frameworks are automatically detected and run. Dependency installs, builds, and runtime ports are validated before marking success.</p>
              </div>
              <div className="flex-1 rounded-2xl border border-white/10 bg-neutral-950 p-6 flex flex-col justify-center">
                <h5 className="font-semibold mb-2">Memory & RLHF</h5>
                <p className="text-sm text-neutral-400">Successes are archived to persistent memory. High-quality patterns are injected into the prompt context via adapter inference.</p>
              </div>
            </div>
          </div>
        </motion.div>
      </div>
    </section>
  );
};

const Footer = () => (
  <footer className="border-t border-white/10 py-12 px-4 bg-black text-center text-sm text-neutral-500">
    <div className="max-w-6xl mx-auto flex flex-col md:flex-row justify-between items-center">
      <div className="flex items-center gap-2 mb-4 md:mb-0">
        <Bot className="w-5 h-5 text-white" />
        <span className="font-semibold text-white">Autogenesis</span>
      </div>
      <div className="flex gap-6">
        <a href="#" className="hover:text-white transition-colors">GitHub</a>
        <a href="#" className="hover:text-white transition-colors">Documentation</a>
        <a href="#" className="hover:text-white transition-colors">MIT License</a>
      </div>
    </div>
  </footer>
);

export default function LandingPage() {
  const archRef = useRef<HTMLDivElement>(null);

  const scrollToArch = () => {
    archRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  return (
    <div className="min-h-screen bg-black text-white selection:bg-white selection:text-black font-sans w-full overflow-x-hidden">
      <nav className="fixed top-0 left-0 right-0 z-50 border-b border-white/5 bg-black/50 backdrop-blur-xl">
        <div className="max-w-6xl mx-auto px-4 h-16 flex items-center justify-between">
          <div className="flex items-center gap-2 font-semibold">
            <span className="w-5 h-5 bg-white rounded-sm"></span>
            Autogenesis
          </div>
          <Link href="/app" passHref>
            <Button size="sm" variant="secondary" className="rounded-full">Launch App</Button>
          </Link>
        </div>
      </nav>

      <main>
        <Hero onScrollToArch={scrollToArch} />
        <ConceptCards />
        <HowItWorks />
        <Comparison />
        <Ecosystem />
        <Architecture archRef={archRef} />
      </main>

      <Footer />
    </div>
  );
}
