import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

const projectRoot = process.cwd();

test("core app files exist", () => {
  assert.ok(fs.existsSync(path.join(projectRoot, "src", "app", "page.tsx")));
  assert.ok(fs.existsSync(path.join(projectRoot, "src", "app", "layout.tsx")));
  assert.ok(fs.existsSync(path.join(projectRoot, "next.config.ts")));
});

test("frontend API URL is environment-driven", () => {
  const pageContent = fs.readFileSync(path.join(projectRoot, "src", "app", "app", "page.tsx"), "utf8");
  assert.ok(pageContent.includes("NEXT_PUBLIC_API_URL"));
  assert.equal(pageContent.includes("onrender.com"), false);
});
