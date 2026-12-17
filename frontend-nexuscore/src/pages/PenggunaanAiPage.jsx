import { useEffect, useMemo, useState } from "react";
import { staffApi } from "../api/staffApi";

const RANGES = [
  ["24h", "24 jam"],
  ["7d", "7 hari"],
  ["30d", "30 hari"],
];

function num(value) {
  return new Intl.NumberFormat("id-ID").format(Number(value || 0));
}

function deltaLabel(delta) {
  if (!delta) return "Belum ada pembanding";
  if (delta.direction === "up") {
    return delta.pct == null ? `Naik ${num(delta.change)}` : `Naik ${delta.pct}%`;
  }
  if (delta.direction === "down") {
    return delta.pct == null ? `Turun ${Math.abs(delta.change)}` : `Turun ${Math.abs(delta.pct)}%`;
  }
  return "Sama dengan periode sebelumnya";
}

function deltaClass(delta) {
  if (delta?.direction === "up") return "text-leaf-deep";
  if (delta?.direction === "down") return "text-accent";
  return "text-ink-soft";
}

function Bars({ rows, field, label }) {
  const max = Math.max(1, ...rows.map((row) => Number(row[field] || 0)));
  return (
    <div className="mt-3">
      <p className="mb-2 text-xs font-semibold tracking-wide text-ink-soft uppercase">{label}</p>
      <div className="flex h-40 items-end gap-1">
        {rows.map((row) => {
          const value = Number(row[field] || 0);
          const height = Math.max(value ? 8 : 2, Math.round((value / max) * 100));
          return (
            <div key={`${field}-${row.t || row.hour}`} className="flex min-w-0 flex-1 flex-col items-center gap-1">
              <div
                title={`${row.t || `${String(row.hour).padStart(2, "0")}:00`}: ${num(value)}`}
                className="w-full rounded-t bg-leaf/80"
                style={{ height: `${height}%` }}
              />
              <span className="w-full truncate text-center text-[0.62rem] text-ink-soft">
                {row.t ? String(row.t).slice(grainSlice(row.t)) : String(row.hour).padStart(2, "0")}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function grainSlice(stamp) {
  return String(stamp).includes(" ") ? 11 : 8;
}

function Kpi({ title, value, delta, hint }) {
  return (
    <article className="rounded-2xl border border-leaf/15 bg-white p-4">
      <p className="text-xs font-semibold tracking-wide text-ink-soft uppercase">{title}</p>
      <p className="mt-2 font-display text-3xl text-ink">{value}</p>
      {delta ? <p className={`mt-1 text-sm ${deltaClass(delta)}`}>{deltaLabel(delta)}</p> : null}
      {hint ? <p className="mt-1 text-xs text-ink-soft">{hint}</p> : null}
    </article>
  );
}

export default function PenggunaanAiPage() {
  const [range, setRange] = useState("7d");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancel = false;
    setLoading(true);
    setError("");
    staffApi
      .usageDashboard(range)
      .then((payload) => {
        if (!cancel) setData(payload.data || null);
      })
      .catch((err) => {
        if (!cancel) {
          setData(null);
          setError(err.message || "Gagal memuat penggunaan AI");
        }
      })
      .finally(() => {
        if (!cancel) setLoading(false);
      });
    return () => {
      cancel = true;
    };
  }, [range]);

  const series = data?.series || [];
  const hours = data?.hours || [];
  const peak = data?.peak;
  const scopeHint = data?.scope === "all" ? "Semua staf" : "Hanya pemakaian kamu";
  const empty = !loading && data && data.totals?.turns === 0 && data.totals?.knowledgeSearches === 0;

  const peakLabel = useMemo(() => {
    if (!peak) return "";
    return `${peak.t} · ${num(peak.turns)} giliran`;
  }, [peak]);

  return (
    <div className="mx-auto max-w-5xl">
      <h1 className="font-display text-2xl text-ink">Penggunaan AI</h1>
      <p className="mt-1 text-sm text-ink-soft">
        Naik-turun pemakaian CSI BOT dan seberapa sering model dipanggil. {scopeHint}. Waktu Asia/Jakarta.
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        {RANGES.map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={`rounded-full border px-3 py-1 text-sm ${
              range === id ? "border-leaf bg-leaf/10 text-leaf-deep" : "border-leaf/20 text-ink-soft"
            }`}
            onClick={() => setRange(id)}
          >
            {label}
          </button>
        ))}
      </div>
      {error ? <p className="mt-3 text-sm text-accent">{error}</p> : null}
      {loading ? <p className="mt-4 text-sm text-ink-soft">Memuat…</p> : null}
      {empty ? (
        <p className="mt-4 rounded-2xl border border-leaf/15 bg-white p-4 text-sm text-ink-soft">
          Belum ada panggilan AI di rentang ini. Chat staf dan pencarian Knowledge akan muncul di sini.
        </p>
      ) : null}
      {data && !loading ? (
        <>
          <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Kpi title="Giliran chat" value={num(data.totals.turns)} delta={data.deltas.turns} />
            <Kpi title="Token" value={num(data.totals.tokens)} delta={data.deltas.tokens} hint="Input + output model chat" />
            <Kpi
              title="Frekuensi"
              value={`${data.frequency.turnsPerDay} / hari`}
              hint={`${data.frequency.turnsPerHour} giliran per jam · ${data.frequency.tokensPerTurn} token per giliran`}
            />
            <Kpi
              title="Panggilan tool"
              value={num(data.totals.toolCalls)}
              delta={data.deltas.toolCalls}
              hint={`${num(data.totals.knowledgeSearches)} pencarian Knowledge`}
            />
          </div>
          <section className="mt-5 rounded-2xl border border-leaf/15 bg-white p-4">
            <h2 className="text-base font-semibold text-ink">Tren pemakaian</h2>
            <p className="mt-1 text-sm text-ink-soft">
              {peakLabel ? `Puncak: ${peakLabel}.` : "Belum ada puncak."} Periode sebelumnya: {num(data.previous.turns)} giliran,{" "}
              {num(data.previous.tokens)} token.
            </p>
            <Bars rows={series} field="turns" label="Giliran" />
            <Bars rows={series} field="tokens" label="Token" />
          </section>
          <section className="mt-5 rounded-2xl border border-leaf/15 bg-white p-4">
            <h2 className="text-base font-semibold text-ink">Frekuensi per jam</h2>
            <p className="mt-1 text-sm text-ink-soft">Jumlah giliran chat di tiap jam, dijumlahkan untuk rentang yang dipilih.</p>
            <Bars rows={hours} field="turns" label="Giliran per jam" />
          </section>
          <div className="mt-5 grid gap-3 lg:grid-cols-2">
            <section className="rounded-2xl border border-leaf/15 bg-white p-4">
              <h2 className="text-base font-semibold text-ink">Model</h2>
              <ul className="mt-3 space-y-2 text-sm">
                {(data.models || []).map((row) => (
                  <li key={row.name} className="flex justify-between gap-3">
                    <span>{row.name}</span>
                    <span className="text-ink-soft">
                      {num(row.turns)} giliran · {num(row.tokens)} token
                    </span>
                  </li>
                ))}
                {!data.models?.length ? <li className="text-ink-soft">Belum ada model tercatat.</li> : null}
              </ul>
            </section>
            <section className="rounded-2xl border border-leaf/15 bg-white p-4">
              <h2 className="text-base font-semibold text-ink">Tool</h2>
              <ul className="mt-3 space-y-2 text-sm">
                {(data.tools || []).map((row) => (
                  <li key={row.name} className="flex justify-between gap-3">
                    <span>{row.name}</span>
                    <span className="text-ink-soft">{num(row.calls)} panggilan</span>
                  </li>
                ))}
                {!data.tools?.length ? <li className="text-ink-soft">Belum ada tool tercatat.</li> : null}
              </ul>
            </section>
          </div>
          {data.scope === "all" ? (
            <section className="mt-5 rounded-2xl border border-leaf/15 bg-white p-4">
              <h2 className="text-base font-semibold text-ink">Staf</h2>
              <ul className="mt-3 space-y-2 text-sm">
                {(data.staff || []).map((row) => (
                  <li key={row.username} className="flex justify-between gap-3">
                    <span>{row.username}</span>
                    <span className="text-ink-soft">
                      {num(row.turns)} giliran · {num(row.tokens)} token · {num(row.toolCalls)} tool
                    </span>
                  </li>
                ))}
                {!data.staff?.length ? <li className="text-ink-soft">Belum ada staf tercatat.</li> : null}
              </ul>
            </section>
          ) : null}
          {data.historyNote ? <p className="mt-4 text-xs text-ink-soft">{data.historyNote}</p> : null}
        </>
      ) : null}
    </div>
  );
}
