#!/usr/bin/env bash
# Starts everything on this machine and races it. LITELLM=path/to/litellm adds LiteLLM.
cd "$(dirname "$0")/.." && B=target/release; P=/v1/chat/completions
for p in 9001 8787 8788 4000; do (exec 3<>/dev/tcp/127.0.0.1/$p) 2>/dev/null && { echo "port $p is busy; stop what is using it first"; exit 1; }; done
pids=(); trap 'for p in "${pids[@]}"; do pkill -P $p; kill $p; done 2>/dev/null; wait 2>/dev/null' EXIT
$B/fake-provider 9001 20 20 0 & pids+=($!)
$B/autogenesis bench/fast.toml >/dev/null & pids+=($!); fast=$!
$B/autogenesis bench/slow.toml >/dev/null & pids+=($!); slow=$!
if [ -n "$LITELLM" ]; then
  LITELLM_MASTER_KEY=sk-bench-0123456789 LITELLM_LOG=ERROR LITELLM_TELEMETRY=False $LITELLM --config bench/litellm.yaml --host 127.0.0.1 --port 4000 --num_workers ${WORKERS:-1} >/tmp/litellm.log 2>&1 & pids+=($!); lite=$!
  until curl -s -m 2 127.0.0.1:4000/health/liveliness >/dev/null; do sleep 1; done
fi
sleep 1
# Processor time of a process and its children, in milliseconds.
cpu() { cat /proc/$1/stat $(for c in $(pgrep -P $1); do echo /proc/$c/stat; done) 2>/dev/null | awk '{s+=$14+$15} END {print s*10}'; }
for bytes in ${BYTES:-4000}; do for rate in ${RATES:-20 100}; do for x in ${ONLY:-direct:9001 autogenesis:8787 first-version:8788 ${LITELLM:+litellm:4000}}; do
  $B/race http://127.0.0.1:${x##*:}$P fast 20 2 $bytes sk-bench-0123456789 >/dev/null
  case ${x##*:} in 8787) pid=$fast;; 8788) pid=$slow;; 4000) pid=$lite;; *) pid=${pids[0]};; esac
  before=$(cpu $pid); printf '%-14s %7s byte prompt  ' "${x%%:*}" "$bytes"; $B/race http://127.0.0.1:${x##*:}$P fast "$rate" "${SECS:-10}" "$bytes" sk-bench-0123456789
  echo "               processor time: $(( ($(cpu $pid) - before) * 1000 / (rate * ${SECS:-10}) )) microseconds per request"
done; done; done
