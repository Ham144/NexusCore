#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import process from "node:process";
import { resolve } from "node:path";

for (const file of [".env", resolve(process.cwd(), ".env")]) {
  if (!existsSync(file)) continue;
  for (const line of readFileSync(file, "utf8").split("\n")) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eq = trimmed.indexOf("=");
    if (eq < 1) continue;
    const key = trimmed.slice(0, eq).trim();
    let value = trimmed.slice(eq + 1).trim();
    if ((value.startsWith('"') && value.endsWith('"')) || (value.startsWith("'") && value.endsWith("'"))) {
      value = value.slice(1, -1);
    }
    if (process.env[key] == null) process.env[key] = value;
  }
  break;
}

let fail = 0;
let warn = 0;

function clip(text) {
  return String(text || "")
    .replace(/sk-[^\s]+/g, "sk-***")
    .replace(/Bearer\s+[^\s]+/gi, "Bearer ***")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 120);
}

function ok(name, extra = "") {
  console.log(`  ✅ ${name}${extra ? `  ${clip(extra)}` : ""}`);
}

function bad(name, extra = "") {
  fail += 1;
  console.log(`  ❌ ${name}${extra ? `  ${clip(extra)}` : ""}`);
}

function warnLine(name) {
  warn += 1;
  console.log(`  ⚠️  ${name}  (opsional)`);
}

function pm2Status(name) {
  try {
    const raw = execFileSync("pm2", ["jlist"], { encoding: "utf8", env: process.env });
    const apps = JSON.parse(raw || "[]");
    const row = apps.find((item) => item.name === name);
    if (!row) return { ok: false, extra: "tidak ada" };
    const status = row.pm2_env?.status || row.status || "?";
    return { ok: status === "online", extra: status };
  } catch (error) {
    return { ok: false, extra: error.message };
  }
}

async function httpGet(url, headers = {}, ms = 8000) {
  const res = await fetch(url, { headers, signal: AbortSignal.timeout(ms) });
  const text = await res.text();
  return { ok: res.ok, status: res.status, text };
}

const port = String(process.env.AI_PORT || "7080").trim() || "7080";
const key = String(process.env.AI_SERVICE_KEY || "").trim();
const ai = pm2Status("ai-service");
if (ai.ok) ok("pm2 ai-service", ai.extra);
else bad("pm2 ai-service", ai.extra);

if (
  existsSync(".venv/bin/python") ||
  existsSync("/home/ham/nexuscore/backend-nexuscore/.venv/bin/python")
) {
  ok("python venv");
} else {
  bad("python venv");
}

if (!key || key === "change-me") bad("AI_SERVICE_KEY terisi", "kosong atau placeholder");
else ok("AI_SERVICE_KEY terisi", `len=${key.length}`);

try {
  const health = await httpGet(`http://127.0.0.1:${port}/health`);
  if (health.ok) ok("NexusCore /health", health.text);
  else bad("NexusCore /health", String(health.status));
} catch (error) {
  bad("NexusCore /health", error.message);
}

try {
  const deps = await httpGet(`http://127.0.0.1:${port}/v1/deps`, {
    "X-AI-Service-Key": key,
  });
  if (deps.status === 401) bad("NexusCore /v1/deps", "401 key");
  else if (deps.ok) ok("NexusCore /v1/deps", deps.text);
  else bad("NexusCore /v1/deps", String(deps.status));
} catch (error) {
  bad("NexusCore /v1/deps", error.message);
}

try {
  const qUrl = String(process.env.QDRANT_URL || "http://127.0.0.1:6333").replace(/\/$/, "");
  const q = await httpGet(`${qUrl}/readyz`, {}, 5000);
  if (q.ok) ok("qdrant", q.text);
  else bad("qdrant", qUrl);
} catch (error) {
  bad("qdrant", error.message);
}

const hub = String(process.env.MIDCSI_BASE_URL || "").replace(/\/$/, "");
if (hub) {
  try {
    const res = await httpGet(hub, {}, 5000);
    if (res.ok) ok("MIDCSI_BASE_URL", hub);
    else warnLine(`MIDCSI_BASE_URL ${res.status}`);
  } catch {
    warnLine("MIDCSI_BASE_URL tidak merespons");
  }
}

console.log("");
console.log(`Cek AI: ✅ wajib gagal=${fail}  ⚠️ opsional=${warn}`);
if (fail) {
  console.log("Ada layanan wajib yang ❌. Perbaiki lalu deploy AI lagi.");
  process.exit(1);
}
console.log("✅ semua cek AI wajib lulus");
