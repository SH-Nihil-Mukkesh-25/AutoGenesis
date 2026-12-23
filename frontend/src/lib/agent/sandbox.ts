export type TestReport = { ok: boolean; output: string };

const HARNESS = `
const __r=[];const __s=(v)=>{try{return JSON.stringify(v)}catch{return String(v)}};
function assertEqual(a,b){if(__s(a)!==__s(b))throw new Error("expected "+__s(b)+", got "+__s(a))}
function test(n,f){__r.push([n,f])}
`;
const REPORT = `
;(async()=>{const out=[];let bad=0;for(const [n,f] of __r){try{await f();out.push("PASS "+n)}catch(e){bad++;out.push("FAIL "+n+": "+e.message)}}
postMessage({ok:__r.length>0&&bad===0,output:__r.length?out.join("\\n"):"No tests were registered"})})();`;

/**
 * Runs model-written code in a Worker inside an opaque-origin iframe.
 * The CSP blocks all network access and the timeout kills infinite loops.
 */
export function runTests(solution: string, tests: string, timeoutMs = 4000): Promise<TestReport> {
  return new Promise((resolve) => {
    const frame = document.createElement("iframe");
    frame.setAttribute("sandbox", "allow-scripts");
    frame.style.display = "none";
    const source = JSON.stringify(`${HARNESS}\n${solution}\n${tests}\n${REPORT}`).replace(/</g, "\\u003c");
    frame.srcdoc = `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' blob:; worker-src blob:">
<script>const w=new Worker(URL.createObjectURL(new Blob([${source}],{type:"text/javascript"})));
w.onmessage=e=>parent.postMessage(e.data,"*");w.onerror=e=>parent.postMessage({ok:false,output:"Error: "+e.message},"*");</script>`;

    const done = (report: TestReport) => {
      clearTimeout(timer);
      window.removeEventListener("message", onMessage);
      frame.remove();
      resolve(report);
    };
    const onMessage = (event: MessageEvent) => {
      if (event.source !== frame.contentWindow) return;
      done({ ok: event.data?.ok === true, output: String(event.data?.output ?? "").slice(0, 3000) });
    };
    const timer = setTimeout(() => done({ ok: false, output: `Timed out after ${timeoutMs} ms` }), timeoutMs);
    window.addEventListener("message", onMessage);
    document.body.appendChild(frame);
  });
}
