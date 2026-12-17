import { useMemo, useState } from "react";
import { http } from "../api/http";
import { downloadStaffFile } from "../lib/downloadStaffFile";

export function RecapReady({ action }) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const downloadId = String(action?.downloadId || "").trim();
  const filename = action?.filename || "rekap-penggunaan.xlsx";

  const download = async () => {
    if (!downloadId || busy) return;
    setBusy(true);
    setError("");
    try {
      const result = await downloadStaffFile(`/api/v1/app-forms/recap/${downloadId}`, {
        method: "GET",
        fallbackName: filename,
      });
      setNote(result.name ? `File tersimpan: ${result.name}` : "File tersimpan");
    } catch (err) {
      setError(err.message || "File rekap tidak tersedia");
    } finally {
      setBusy(false);
    }
  };

  if (!downloadId) return null;
  return (
    <div className="mt-3 space-y-2 rounded-2xl border border-leaf/15 bg-white px-4 py-3 shadow-sm">
      <p className="m-0 text-sm text-ink">{filename}</p>
      {error ? <p className="m-0 text-sm text-accent">{error}</p> : null}
      {note ? <p className="m-0 text-sm text-emerald-700">{note}</p> : null}
      <button
        type="button"
        className="rounded-lg bg-leaf px-3.5 py-2 text-sm font-medium text-paper hover:bg-leaf-deep disabled:opacity-50"
        disabled={busy}
        onClick={download}
      >
        {busy ? "Mengunduh…" : "Unduh file"}
      </button>
    </div>
  );
}

export function UsageRecapForm({ action, disabled, sessionId, onOutcome }) {
  const apps = action?.apps || [];
  const [from, setFrom] = useState(action?.from || "");
  const [until, setUntil] = useState(action?.until || "");
  const [selected, setSelected] = useState(() => new Set(action?.selected || apps.map((row) => row.value)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState("");

  const chosen = useMemo(() => apps.filter((row) => selected.has(row.value)), [apps, selected]);

  const toggle = (value) => {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(value)) next.delete(value);
      else next.add(value);
      return next;
    });
  };

  const submit = async (event) => {
    event.preventDefault();
    if (busy || disabled) return;
    setBusy(true);
    setError("");
    setDone("");
    try {
      const result = await http("/api/v1/app-forms/recap", {
        method: "POST",
        body: {
          from,
          until,
          apps: chosen.map((row) => row.value),
          sessionId: sessionId || undefined,
        },
      });
      setDone("Hasil rekap ada di pesan berikutnya.");
      onOutcome?.({
        ok: true,
        message: result.message,
        action: result.action,
      });
    } catch (err) {
      const message = err.message || "Rekap tidak tersedia";
      setError(message);
      onOutcome?.({ ok: false, message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="mt-3 space-y-3 rounded-2xl border border-leaf/15 bg-white px-4 py-3 shadow-sm" onSubmit={submit}>
      <div>
        <p className="m-0 text-sm font-semibold text-ink">{action?.title || "Rekap penggunaan aplikasi"}</p>
        <p className="mt-1 text-xs text-ink-soft">Pilih tanggal dan aplikasi, lalu siapkan rekap. Satu aplikasi jadi satu file. Beberapa aplikasi jadi ZIP. File belum tersimpan sampai Anda menekan Unduh file di pesan asisten.</p>
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <label className="text-xs font-medium text-ink-soft">
          Dari Tanggal
          <input
            type="date"
            className="mt-1 w-full rounded-lg border border-leaf/20 px-2 py-1.5 text-sm text-ink"
            value={from}
            disabled={disabled || busy}
            required
            onChange={(event) => setFrom(event.target.value)}
          />
        </label>
        <label className="text-xs font-medium text-ink-soft">
          Hingga Tanggal
          <input
            type="date"
            className="mt-1 w-full rounded-lg border border-leaf/20 px-2 py-1.5 text-sm text-ink"
            value={until}
            disabled={disabled || busy}
            required
            onChange={(event) => setUntil(event.target.value)}
          />
        </label>
      </div>
      <fieldset className="space-y-1">
        <legend className="text-xs font-medium text-ink-soft">Aplikasi</legend>
        <div className="grid grid-cols-1 gap-1 sm:grid-cols-2">
          {apps.map((row) => (
            <label key={row.value} className="flex items-center gap-2 text-sm text-ink">
              <input
                type="checkbox"
                checked={selected.has(row.value)}
                disabled={disabled || busy}
                onChange={() => toggle(row.value)}
              />
              {row.label}
            </label>
          ))}
        </div>
      </fieldset>
      {error ? <p className="m-0 text-sm text-accent">{error}</p> : null}
      {done ? <p className="m-0 text-sm text-emerald-700">{done}</p> : null}
      <button
        type="submit"
        className="rounded-lg bg-leaf px-3.5 py-2 text-sm font-medium text-paper hover:bg-leaf-deep disabled:opacity-50"
        disabled={disabled || busy || !chosen.length}
      >
        {busy ? "Menyiapkan rekap…" : "Siapkan rekap"}
      </button>
    </form>
  );
}
