import assert from "node:assert/strict";
import test from "node:test";
import { suggestionsFor } from "./composerSuggestions.js";

const liveLinks = {
  local: [
    { id: "recommend_apps", status: "live" },
    { id: "search_knowledge", status: "live" },
  ],
  items: [
    { id: "n8n-penggunaan-app", form: "live", api: null, live: true },
    { id: "n8n-email-formater", form: "live", api: null, live: true },
    { id: "claim-service", form: null, api: "live", live: true },
    { id: "midcsi", form: null, api: "live", live: true },
    { id: "s-bit", form: null, api: "catalog", live: false },
    { id: "instruksi-kerja-nav", form: null, api: null, live: false },
    { id: "invoice-csi", form: null, api: "catalog", live: false },
    { id: "petty-cash", form: null, api: "down", live: false },
    { id: "e-form", form: null, api: "catalog", live: false },
  ],
};

test("tanpa status koneksi, saran kosong", () => {
  assert.equal(suggestionsFor([], "").length, 0);
});

test("saran kosong hanya fitur yang terhubung", () => {
  const rows = suggestionsFor([], "", liveLinks);
  assert.ok(rows.length >= 10);
  assert.equal(rows[0].appId, "n8n-penggunaan-app");
  assert.match(rows[0].text, /frekuensi usage/i);
  assert.ok(rows.some((row) => row.appId === "claim-service"));
  assert.ok(rows.some((row) => /faktur pajak CSI/i.test(row.text)));
  assert.ok(rows.some((row) => /sales order/i.test(row.text)));
  assert.ok(rows.every((row) => row.appId !== "invoice-csi"));
  assert.ok(rows.every((row) => row.appId !== "petty-cash"));
  assert.ok(rows.every((row) => row.appId !== "e-form"));
});

test("ketikan frekuensi mengarah ke rekap penggunaan aplikasi", () => {
  const rows = suggestionsFor(
    [{ id: "n8n-penggunaan-app", title: "Rekap penggunaan aplikasi" }],
    "frekuensi usage",
    liveLinks,
  );
  assert.equal(rows.length, 1);
  assert.equal(rows[0].app, "Rekap penggunaan aplikasi");
});

test("judul katalog yang hanya id tetap pakai nama aplikasi cadangan", () => {
  const rows = suggestionsFor([{ id: "midcsi", title: "midcsi" }], "piutang customer", liveLinks);
  assert.equal(rows[0].app, "MIDCSI SOAP dan NAV");
});

test("form atau API Down menyembunyikan saran aplikasi itu", () => {
  const down = {
    ...liveLinks,
    items: liveLinks.items.map((item) =>
      item.id === "claim-service" || item.id === "n8n-email-formater"
        ? { ...item, api: item.api ? "down" : item.api, form: item.form ? "down" : item.form, live: false }
        : item,
    ),
  };
  const rows = suggestionsFor([], "", down);
  assert.ok(rows.every((row) => row.appId !== "claim-service"));
  assert.ok(rows.every((row) => row.appId !== "n8n-email-formater"));
  assert.ok(rows.some((row) => row.appId === "midcsi"));
});
