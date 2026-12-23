import assert from "node:assert/strict";
import test from "node:test";
import { canFinish, isStuck, offlineDecision, parseDecision } from "../src/lib/agent/core.mjs";

const step = (tool, ok = true, args = {}) => ({ thought: "", tool, args, ok, observation: "" });

test("finish needs a passing run after the last write", () => {
  assert.equal(canFinish([]), false);
  assert.equal(canFinish([step("run_tests")]), false);
  assert.equal(canFinish([step("write_file"), step("run_tests", false)]), false);
  assert.equal(canFinish([step("write_file"), step("run_tests")]), true);
  assert.equal(canFinish([step("write_file"), step("run_tests"), step("write_file")]), false);
});

test("decisions are validated", () => {
  assert.equal(parseDecision('```json\n{"thought":"x","tool":"run_tests","args":{}}\n```').tool, "run_tests");
  assert.throws(() => parseDecision('{"tool":"shell","args":{}}'), /Unknown tool/);
  assert.throws(() => parseDecision("nope"), /no JSON/);
});

test("loop guard trips on the third identical action", () => {
  assert.equal(isStuck([step("run_tests")], step("run_tests")), false);
  assert.equal(isStuck([step("run_tests"), step("run_tests")], step("run_tests")), true);
});

test("offline policy ends with finish", () => {
  assert.equal(offlineDecision(0).tool, "plan");
  assert.equal(offlineDecision(99).tool, "finish");
});
