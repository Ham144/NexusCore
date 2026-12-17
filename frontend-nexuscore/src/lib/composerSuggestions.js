export const COMPOSER_SUGGESTIONS = [
  {
    text: "Saya mau tahu frekuensi usage aplikasi",
    appId: "n8n-penggunaan-app",
    app: "Rekap penggunaan aplikasi",
    need: "form",
    keys: ["frekuensi", "usage", "rekap", "pemakaian", "penggunaan"],
  },
  {
    text: "Siapa yang memakai s-bit bulan ini",
    appId: "n8n-penggunaan-app",
    app: "Rekap penggunaan aplikasi",
    need: "form",
    keys: ["siapa memakai", "s-bit", "rekap"],
  },
  {
    text: "Siapa yang memakai claim service bulan ini",
    appId: "n8n-penggunaan-app",
    app: "Rekap penggunaan aplikasi",
    need: "form",
    keys: ["siapa memakai", "claim", "rekap"],
  },
  {
    text: "Kirim faktur pajak CSI",
    appId: "n8n-email-formater",
    app: "TaxSync faktur pajak",
    need: "form",
    keys: ["faktur", "pajak", "taxsync", "csi"],
  },
  {
    text: "Kirim faktur pajak RIL",
    appId: "n8n-email-formater",
    app: "TaxSync faktur pajak",
    need: "form",
    keys: ["faktur", "pajak", "taxsync", "ril"],
  },
  {
    text: "Lihat riwayat kirim faktur pajak CSI",
    appId: "n8n-email-formater",
    app: "TaxSync faktur pajak",
    need: "form",
    keys: ["riwayat", "faktur", "pajak", "taxsync"],
  },
  {
    text: "Tampilkan daftar claim terbaru",
    appId: "claim-service",
    app: "claim service",
    need: "api",
    keys: ["claim", "daftar", "terbaru"],
  },
  {
    text: "Berapa claim per status saat ini",
    appId: "claim-service",
    app: "claim service",
    need: "api",
    keys: ["claim", "status", "ringkasan"],
  },
  {
    text: "Cari produk kipas angin yang murah dan berkualitas",
    appId: "midcsi",
    app: "MIDCSI SOAP dan NAV",
    need: "api",
    keys: ["produk", "kipas", "harga"],
  },
  {
    text: "Stok kipas angin di gudang",
    appId: "midcsi",
    app: "MIDCSI SOAP dan NAV",
    need: "api",
    keys: ["stok", "gudang"],
  },
  {
    text: "Piutang customer",
    appId: "midcsi",
    app: "MIDCSI SOAP dan NAV",
    need: "api",
    keys: ["piutang", "customer"],
  },
  {
    text: "Customer dengan piutang terbesar",
    appId: "midcsi",
    app: "MIDCSI SOAP dan NAV",
    need: "api",
    keys: ["piutang terbesar"],
  },
  {
    text: "Cek status sales order terbaru",
    appId: "midcsi",
    app: "MIDCSI SOAP dan NAV",
    need: "api",
    keys: ["sales order", "status so", "order"],
  },
  {
    text: "Siapkan draf sales order baru",
    appId: "midcsi",
    app: "MIDCSI SOAP dan NAV",
    need: "api",
    keys: ["draf", "sales order", "buat so"],
  },
  {
    text: "Aplikasi apa yang membuat sales order baru",
    appId: "s-bit",
    app: "s-bit",
    need: "local",
    localId: "recommend_apps",
    keys: ["sales order", "pembuat so", "s-bit"],
  },
  {
    text: "Cara membuat purchase order di NAV",
    appId: "instruksi-kerja-nav",
    app: "Instruksi Kerja NAV",
    need: "local",
    localId: "search_knowledge",
    keys: ["purchase order", "nav", "tutorial", "instruksi kerja"],
  },
  {
    text: "Cara membuat transfer order di NAV",
    appId: "instruksi-kerja-nav",
    app: "Instruksi Kerja NAV",
    need: "local",
    localId: "search_knowledge",
    keys: ["transfer order", "nav", "tutorial", "instruksi kerja"],
  },
];

function localStatus(links, id) {
  const row = (links?.local || []).find((item) => item?.id === id);
  return String(row?.status || "");
}

function itemFor(links, appId) {
  return (links?.items || []).find((item) => item?.id === appId) || null;
}

function suggestionReady(row, links) {
  if (!links) return false;
  if (row.need === "local") return localStatus(links, row.localId) === "live";
  const item = itemFor(links, row.appId);
  if (!item) return false;
  if (row.need === "form") return item.form === "live";
  if (row.need === "api") return item.api === "live";
  return Boolean(item.live);
}

export function suggestionsFor(apps, query, links) {
  const titles = new Map(
    (apps || [])
      .map((app) => [String(app?.id || "").trim(), String(app?.title || "").trim()])
      .filter(([id, title]) => id && title),
  );
  const needle = String(query || "").trim().toLowerCase();
  return COMPOSER_SUGGESTIONS.filter((row) => suggestionReady(row, links)).map((row) => ({
    ...row,
    app: (() => {
      const live = titles.get(row.appId);
      if (live && live.toLowerCase() !== row.appId.toLowerCase()) return live;
      return row.app;
    })(),
  })).filter((row) => {
    if (!needle) return true;
    const hay = `${row.text} ${row.app} ${row.appId} ${(row.keys || []).join(" ")}`.toLowerCase();
    return needle.split(/\s+/).every((part) => hay.includes(part));
  });
}
