import { buildPrompt, MAX_STEPS, offlineDecision, parseDecision } from "@/lib/agent/core.mjs";

export const runtime = "nodejs";
export const maxDuration = 30;

// Best effort: each serverless instance keeps its own window. Use a shared store for strict limits.
const hits = new Map<string, number[]>();
function limited(ip: string) {
  const now = Date.now();
  const recent = (hits.get(ip) ?? []).filter((t) => now - t < 60_000);
  recent.push(now);
  if (hits.size > 5000) hits.clear();
  hits.set(ip, recent);
  return recent.length > 40;
}

export function GET() {
  return Response.json({ live: Boolean(process.env.GEMINI_API_KEY) });
}

export async function POST(request: Request) {
  const ip = request.headers.get("x-forwarded-for")?.split(",")[0].trim() || "local";
  if (limited(ip)) return Response.json({ error: "Rate limit reached. Try again in a minute." }, { status: 429 });

  const text = await request.text();
  if (text.length > 60_000) return Response.json({ error: "Request is too large." }, { status: 413 });
  let body;
  try {
    body = JSON.parse(text);
  } catch {
    return Response.json({ error: "Invalid JSON." }, { status: 400 });
  }
  const goal = typeof body?.goal === "string" ? body.goal.trim() : "";
  const history = Array.isArray(body?.history) ? body.history : [];
  const lessons = Array.isArray(body?.lessons) ? body.lessons.slice(-5).map((l: unknown) => String(l).slice(0, 300)) : [];
  if (!goal || goal.length > 1000) return Response.json({ error: "Goal must be 1 to 1000 characters." }, { status: 400 });
  if (history.length >= MAX_STEPS) return Response.json({ error: "Step budget exhausted." }, { status: 400 });

  const key = process.env.GEMINI_API_KEY;
  if (!key) return Response.json({ source: "offline", decision: offlineDecision(history.length) });

  const model = process.env.GEMINI_MODEL || "gemini-2.5-flash";
  try {
    const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-goog-api-key": key },
      body: JSON.stringify({
        contents: [{ role: "user", parts: [{ text: buildPrompt(goal, history, lessons) }] }],
        generationConfig: { temperature: 0.2, responseMimeType: "application/json" },
      }),
      signal: AbortSignal.timeout(25_000),
    });
    if (!res.ok) return Response.json({ error: `Model provider returned ${res.status}.` }, { status: 502 });
    const data = await res.json();
    const reply = (data.candidates?.[0]?.content?.parts ?? []).map((p: { text?: string }) => p.text ?? "").join("");
    return Response.json({ source: model, decision: parseDecision(reply) });
  } catch (error) {
    console.error("agent step failed", error);
    return Response.json({ error: "The model did not return a usable decision. Run again." }, { status: 502 });
  }
}
