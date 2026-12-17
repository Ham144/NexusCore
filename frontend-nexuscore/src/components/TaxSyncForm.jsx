import { useEffect, useMemo, useState } from "react";
import { http } from "../api/http";
import { downloadStaffFile } from "../lib/downloadStaffFile";

const PAGE = 8;

export function TaxSyncForm({ action, disabled }) {
  const [company, setCompany] = useState(action?.company === "RIL" ? "RIL" : "CSI");
  const [history, setHistory] = useState([]);
  const [customers, setCustomers] = useState([]);
  const [search, setSearch] = useState("");
  const [files, setFiles] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const failedUrls = useMemo(
    () => history.filter((row) => row.emailSent === false && row.url).map((row) => row.url),
    [history],
  );

  const load = async (org = company, q = search) => {
    setError("");
    try {
      const [hist, cust] = await Promise.all([
        http(`/api/v1/app-forms/taxsync/history?company=${org}&skip=0&limit=${PAGE}`),
        http(`/api/v1/app-forms/taxsync/customers?company=${org}&searchKey=${encodeURIComponent(q)}&skip=0&limit=${PAGE}`),
      ]);
      setHistory(hist?.data || []);
      setCustomers(cust?.data || []);
    } catch (err) {
      setError(err.message || "TaxSync tidak tersedia");
    }
  };

  useEffect(() => {
    load(company, search);
  }, [company]);

  const upload = async (event) => {
    event.preventDefault();
    if (busy || disabled || !files.length) return;
    setBusy(true);
    setError("");
    setNote("");
    try {
      const body = new FormData();
      body.append("company", company);
      body.append("blastId", crypto.randomUUID());
      for (const file of files) body.append("files", file);
      const result = await http("/api/v1/app-forms/taxsync/upload", { method: "POST", body });
      const rows = result?.data || [];
      const sent = rows.filter((row) => row.emailSent).length;
      setNote(`${sent} dari ${rows.length} PDF terkirim.`);
      setFiles([]);
      await load(company, search);
    } catch (err) {
      setError(err.message || "Unggah faktur tidak tersedia");
    } finally {
      setBusy(false);
    }
  };

  const downloadFailed = async () => {
    if (busy || disabled || !failedUrls.length) return;
    setBusy(true);
    setError("");
    try {
      const result = await downloadStaffFile("/api/v1/app-forms/taxsync/failed-zip", {
        body: { company, urls: failedUrls },
        fallbackName: "gagal-terkirim.zip",
      });
      if (result.json?.empty) setNote(result.json.message || "Tidak ada PDF gagal");
      else setNote("ZIP gagal terkirim terunduh");
    } catch (err) {
      setError(err.message || "ZIP gagal terkirim tidak tersedia");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="mt-3 space-y-3 rounded-2xl border border-leaf/15 bg-white px-4 py-3 shadow-sm" onSubmit={upload}>
      <div>
        <p className="m-0 text-sm font-semibold text-ink">{action?.title || "TaxSync faktur pajak"}</p>
        <p className="mt-1 text-xs text-ink-soft">CSI dan RIL terpisah. Email baru terkirim setelah Anda menekan Kirim faktur.</p>
      </div>
      <div className="flex gap-2">
        {["CSI", "RIL"].map((org) => (
          <button
            key={org}
            type="button"
            className={`rounded-lg px-3 py-1.5 text-sm ${company === org ? "bg-leaf text-paper" : "border border-leaf/20 text-ink"}`}
            disabled={disabled || busy}
            onClick={() => setCompany(org)}
          >
            {org}
          </button>
        ))}
      </div>
      <label className="block text-xs font-medium text-ink-soft">
        PDF faktur
        <input
          type="file"
          accept="application/pdf,.pdf"
          multiple
          className="mt-1 block w-full text-sm"
          disabled={disabled || busy}
          onChange={(event) => setFiles(Array.from(event.target.files || []))}
        />
      </label>
      {files.length ? <p className="m-0 text-xs text-ink-soft">{files.length} PDF siap dikirim.</p> : null}
      <div className="flex flex-wrap gap-2">
        <button
          type="submit"
          className="rounded-lg bg-leaf px-3.5 py-2 text-sm font-medium text-paper hover:bg-leaf-deep disabled:opacity-50"
          disabled={disabled || busy || !files.length}
        >
          {busy ? "Mengirim…" : "Kirim faktur"}
        </button>
        <button
          type="button"
          className="rounded-lg border border-leaf/20 px-3.5 py-2 text-sm text-ink disabled:opacity-50"
          disabled={disabled || busy || !failedUrls.length}
          onClick={downloadFailed}
        >
          Unduh ZIP gagal
        </button>
      </div>
      <div>
        <p className="mb-1 text-xs font-medium text-ink-soft">Riwayat terbaru</p>
        {history.length ? (
          <ul className="m-0 list-none space-y-1 p-0 text-sm text-ink">
            {history.map((row, index) => (
              <li key={`${row.fileName}-${index}`}>
                {row.fileName} · {row.emailSent ? "terkirim" : "gagal"}
              </li>
            ))}
          </ul>
        ) : (
          <p className="m-0 text-sm text-ink-soft">Belum ada riwayat.</p>
        )}
      </div>
      <div>
        <label className="block text-xs font-medium text-ink-soft">
          Cari customer faktur
          <input
            className="mt-1 w-full rounded-lg border border-leaf/20 px-2 py-1.5 text-sm text-ink"
            value={search}
            disabled={disabled || busy}
            onChange={(event) => setSearch(event.target.value)}
            onBlur={() => load(company, search)}
          />
        </label>
        {customers.length ? (
          <ul className="mt-2 list-none space-y-1 p-0 text-sm text-ink">
            {customers.map((row, index) => (
              <li key={`${row.key_email}-${index}`}>
                {row.title || row.key_email} · {row.alamat_email || "tanpa email"}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-ink-soft">Customer tidak ditemukan.</p>
        )}
      </div>
      {error ? <p className="m-0 text-sm text-accent">{error}</p> : null}
      {note ? <p className="m-0 text-sm text-emerald-700">{note}</p> : null}
    </form>
  );
}
