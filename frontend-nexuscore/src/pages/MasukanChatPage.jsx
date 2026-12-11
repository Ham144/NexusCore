import { useEffect, useState } from "react";
import { http } from "../api/http";
import { isIT } from "../lib/isIT";
import { useAuthStore } from "../store/authStore";

function stamp(value) {
  if (!value) return "";
  try {
    return new Date(value).toLocaleString("id-ID");
  } catch {
    return String(value);
  }
}

export default function MasukanChatPage() {
  const user = useAuthStore((state) => state.user);
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState("open");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = async (next = status) => {
    setLoading(true);
    setError("");
    try {
      const data = await http(`/api/v1/agent/admin/feedback?status=${encodeURIComponent(next)}`);
      setRows(data.data || []);
    } catch (err) {
      setError(err.message || "Gagal memuat masukan");
      setRows([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isIT(user)) load("open");
  }, [user]);

  if (!isIT(user)) {
    return (
      <div className="panel">
        <h1 className="font-display text-2xl">Masukan chat</h1>
        <p className="text-ink-soft">Hanya IT yang melihat antrian jawaban yang ditolak staf.</p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="font-display text-2xl text-ink">Masukan chat</h1>
      <p className="mt-1 text-sm text-ink-soft">
        Jawaban yang staf tandai tidak membantu. Dipakai untuk koreksi knowledge dan ranking aplikasi.
      </p>
      <div className="mt-4 flex gap-2">
        {[
          ["open", "Belum ditinjau"],
          ["reviewed", "Sudah ditinjau"],
          ["all", "Semua"],
        ].map(([id, label]) => (
          <button
            key={id}
            type="button"
            className={`rounded-full border px-3 py-1 text-sm ${
              status === id ? "border-leaf bg-leaf/10 text-leaf-deep" : "border-leaf/20 text-ink-soft"
            }`}
            onClick={() => {
              setStatus(id);
              load(id);
            }}
          >
            {label}
          </button>
        ))}
      </div>
      {error ? <p className="mt-3 text-sm text-accent">{error}</p> : null}
      {loading ? <p className="mt-4 text-sm text-ink-soft">Memuat…</p> : null}
      <div className="mt-4 space-y-3">
        {rows.map((row) => (
          <article key={row._id} className="rounded-2xl border border-leaf/15 bg-white p-4">
            <p className="text-xs text-ink-soft">
              {row.username || "staf"} · {stamp(row.createdAt)}
            </p>
            <p className="mt-2 text-sm font-semibold text-ink">{row.question}</p>
            <p className="mt-2 whitespace-pre-wrap text-sm text-ink-soft">{row.reply}</p>
            {row.note ? <p className="mt-2 text-sm text-accent">Catatan: {row.note}</p> : null}
            {(row.sources || []).length ? (
              <p className="mt-2 text-xs text-ink-soft">
                Sumber:{" "}
                {row.sources
                  .map((item) => [item.name, item.appId].filter(Boolean).join(" · "))
                  .join(", ")}
              </p>
            ) : null}
            {row.status === "open" ? (
              <button
                type="button"
                className="mt-3 rounded-lg border border-leaf/20 px-3 py-1.5 text-sm"
                onClick={async () => {
                  await http(`/api/v1/agent/admin/feedback/${row._id}`, {
                    method: "PATCH",
                    body: { status: "reviewed" },
                  });
                  load(status);
                }}
              >
                Tandai ditinjau
              </button>
            ) : null}
          </article>
        ))}
        {!loading && !rows.length ? <p className="text-sm text-ink-soft">Belum ada masukan.</p> : null}
      </div>
    </div>
  );
}
