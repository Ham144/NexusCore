import assert from "node:assert/strict";
import test from "node:test";
import { sourceLine } from "./toolSources.js";

const apps = [
  { id: "midcsi", title: "MIDCSI (WEB APP SAAT INI)" },
  { id: "invoice-ril", title: "invoice RIL" },
];

test("recommend_apps menampilkan aplikasi ter-rank, bukan kartu MIDCSI", () => {
  assert.equal(sourceLine({ name: "recommend_apps", appId: "invoice-ril", scope: "catalog" }, apps), "invoice RIL");
  assert.notEqual(sourceLine({ name: "recommend_apps", appId: "invoice-ril", scope: "catalog" }, apps), "MIDCSI (WEB APP SAAT INI)");
});

test("search_knowledge memakai ruang dokumen", () => {
  assert.equal(
    sourceLine({ name: "search_knowledge", appId: "invoice-ril", scope: "room" }, apps),
    "Knowledge Base · invoice RIL",
  );
});
