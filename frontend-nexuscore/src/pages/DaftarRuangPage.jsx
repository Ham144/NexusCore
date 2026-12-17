import { useEffect, useMemo, useState } from "react";
import { staffApi } from "../api/staffApi";
import { isIT } from "../lib/isIT";
import { navigate } from "../lib/router.jsx";
import { useAuthStore } from "../store/authStore";

function openApp(url) {
  if (!url) return;
  window.open(url, "_blank", "noopener,noreferrer");
}

function statusLabel(status) {
  if (status === "live") return "Terhubung";
  if (status === "down") return "Down";
  if (status === "catalog") return "Katalog";
  return "";
}

function LinkChip({ tag, status }) {
  const live = status === "live";
  const down = status === "down";
  const tone = live
    ? "border-emerald-500 bg-emerald-100 text-emerald-800"
    : down
      ? "border-red-300 bg-red-100 text-red-800/80"
      : "border-slate-300 bg-slate-100 text-slate-600";
  const dot = live ? "bg-emerald-500" : down ? "bg-red-500/70" : "bg-slate-400";
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[0.68rem] font-bold tracking-wide ${tone}`}>
      <span className={`h-2 w-2 rounded-full ${dot}`} />
      {tag}
      {status ? ` · ${statusLabel(status)}` : ""}
    </span>
  );
}

function capabilityStatuses(item) {
  const out = [];
  if ((item?.tags || []).includes("API") && item.api) out.push(item.api);
  if ((item?.tags || []).includes("Form") && item.form) out.push(item.form);
  return out;
}

function downAppTitles(items) {
  return (items || [])
    .filter((item) => capabilityStatuses(item).includes("down"))
    .map((item) => item.title || item.id)
    .filter(Boolean);
}

function rowTone(link, inactive) {
  if (inactive) return "bg-slate-50 opacity-60";
  const values = capabilityStatuses(link);
  if (values.includes("down")) return "bg-red-50";
  if (values.length > 0 && values.every((status) => status === "live")) return "bg-emerald-50/80";
  return "bg-slate-50";
}

const lines = (value) =>
  (Array.isArray(value) ? value : String(value || "").split("\n"))
    .map((item) => String(item).trim())
    .filter(Boolean);

const emptyForm = () => ({
  id: "",
  title: "",
  description: "",
  url: "",
  iconUrl: "",
  keywords: "",
  limitations: "",
  authRequired: true,
  sortOrder: 0,
  active: true,
});

export default function DaftarRuangPage() {
  const user = useAuthStore((s) => s.user);
  const canEdit = isIT(user);
  const [apps, setApps] = useState([]);
  const [links, setLinks] = useState({});
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [okMsg, setOkMsg] = useState("");
  const [editor, setEditor] = useState(null); // null | 'new' | app.id
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [res, linkRes] = await Promise.all([
        staffApi.listApps({ all: canEdit }),
        staffApi.listLinks().catch(() => ({ data: { items: [] } })),
      ]);
      setApps(res?.data || []);
      const next = {};
      for (const item of linkRes?.data?.items || []) {
        if (item?.id) next[item.id] = item;
      }
      setLinks(next);
    } catch (err) {
      setError(err.message || "Gagal memuat ruang");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [canEdit]);

  const list = useMemo(() => {
    const term = q.trim().toLowerCase();
    return apps
      .filter((p) => {
        if (!canEdit && p.active === false) return false;
        if (!term) return true;
        return `${p.title} ${p.description} ${p.id} ${(p.capabilities || []).join(" ")} ${(p.keywords || []).join(" ")}`
          .toLowerCase()
          .includes(term);
      })
      .sort(
        (a, b) =>
          (a.sortOrder ?? 0) - (b.sortOrder ?? 0) ||
          a.title.localeCompare(b.title),
      );
  }, [apps, q, canEdit]);

  const openNew = () => {
    if (!canEdit) return;
    setForm(emptyForm());
    setEditor("new");
    setOkMsg("");
  };

  const openEdit = (app) => {
    if (!canEdit) return;
    setForm({
      id: app.id,
      title: app.title || "",
      description: app.description || "",
      url: app.url || "",
      iconUrl: app.iconUrl || "",
      keywords: (app.keywords || []).join("\n"),
      limitations: (app.limitations || []).join("\n"),
      authRequired: app.authRequired !== false,
      sortOrder: app.sortOrder ?? 0,
      active: app.active !== false,
    });
    setEditor(app.id);
    setOkMsg("");
  };

  const closeEditor = () => {
    setEditor(null);
    setForm(emptyForm());
  };

  const save = async (e) => {
    e.preventDefault();
    if (!canEdit) return;
    if (!form.title.trim()) {
      setError("Judul ruang wajib");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const url = form.url.trim();
      const body = {
        id: form.id.trim() || undefined,
        title: form.title.trim(),
        description: form.description.trim(),
        url,
        kind: url ? "app" : "room",
        iconUrl: form.iconUrl.trim() || null,
        keywords: lines(form.keywords),
        limitations: lines(form.limitations),
        authRequired: Boolean(form.authRequired),
        sortOrder: Number(form.sortOrder) || 0,
        active: Boolean(form.active),
      };
      if (editor === "new") {
        await staffApi.createApp(body);
      } else {
        await staffApi.updateApp(editor, body);
      }
      closeEditor();
      setOkMsg("Ruang tersimpan");
      await load();
    } catch (err) {
      setError(err.message || "Gagal menyimpan");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (app) => {
    if (!canEdit) return;
    if (!window.confirm(`Hapus ruang “${app.title}”?`)) return;
    try {
      await staffApi.deleteApp(app.id);
      setOkMsg("Ruang dihapus");
      if (editor === app.id) closeEditor();
      await load();
    } catch (err) {
      setError(err.message || "Gagal menghapus");
    }
  };

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-ink">Daftar Ruang</h1>
          <p className="text-sm text-ink-soft">Ruang Knowledge, plus aplikasi yang bisa dibuka. Login aplikasi dilakukan di situs itu.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            className="h-9 w-56 rounded-lg border border-black/10 bg-white px-3 text-sm outline-none focus:border-leaf"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Cari ruang"
            aria-label="Cari ruang"
          />
          {canEdit && (
            <button className="h-9 rounded-lg bg-leaf px-3 text-sm font-medium text-white" type="button" onClick={openNew}>
              Tambah
            </button>
          )}
        </div>
      </div>

      {error && <p className="mb-3 text-sm text-accent">{error}</p>}
      {okMsg && <p className="mb-3 text-sm text-leaf-deep">{okMsg}</p>}
      {!loading ? (
        downAppTitles(Object.values(links)).length ? (
          <p className="mb-3 text-sm font-medium text-red-800">Down: {downAppTitles(Object.values(links)).join(", ")}</p>
        ) : (
          <p className="mb-3 text-sm text-emerald-800">Layanan aplikasi yang dicek sedang terhubung.</p>
        )
      ) : null}

      {loading ? (
        <p className="text-sm text-ink-soft">Memuat…</p>
      ) : (
        <ul className="overflow-hidden rounded-xl border border-black/8 bg-white">
          {list.map((app) => {
            const letter = (app.title || "?").slice(0, 1).toUpperCase();
            const link = links[app.id];
            const inactive = app.active === false;
            return (
              <li
                key={app.id}
                className={`flex flex-wrap items-center gap-3 border-b border-black/6 px-3 py-2.5 last:border-0 ${rowTone(link, inactive)}`}
              >
                {app.iconUrl ? (
                  <img className="h-9 w-9 shrink-0 rounded-lg object-cover" src={app.iconUrl} alt="" />
                ) : (
                  <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-white text-sm font-semibold text-leaf-deep">
                    {letter}
                  </span>
                )}
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink">
                    {app.title}
                    {inactive ? <span className="ml-2 text-xs font-normal text-ink-soft">nonaktif</span> : null}
                  </p>
                  <p className="truncate text-xs text-ink-soft">{app.description || app.url}</p>
                  {link ? (
                    <div className="mt-1.5 flex flex-wrap gap-1.5">
                      {(link.tags || []).includes("RAG") ? <LinkChip tag="Knowledge" /> : null}
                      {(link.tags || []).includes("API") ? <LinkChip tag="API" status={link.api} /> : null}
                      {(link.tags || []).includes("Form") ? <LinkChip tag="Form" status={link.form} /> : null}
                    </div>
                  ) : null}
                </div>
                <button
                  type="button"
                  className="shrink-0 text-xs font-medium text-ink-soft hover:text-ink"
                  onClick={() => navigate(`/knowledge-base?app=${encodeURIComponent(app.id)}`)}
                >
                  Knowledge Base
                </button>
                {canEdit && (
                  <button type="button" className="shrink-0 text-xs text-ink-soft hover:text-ink" onClick={() => openEdit(app)}>
                    Edit
                  </button>
                )}
                {canEdit && (
                  <button type="button" className="shrink-0 text-xs text-accent" onClick={() => remove(app)}>
                    Hapus ruang
                  </button>
                )}
                {app.url ? (
                  <button
                    type="button"
                    className="shrink-0 rounded-md bg-leaf px-2.5 py-1 text-xs font-medium text-white"
                    onClick={() => openApp(app.url)}
                  >
                    Buka
                  </button>
                ) : null}
              </li>
            );
          })}
          {!list.length && <li className="px-3 py-6 text-sm text-ink-soft">Tidak ada ruang.</li>}
        </ul>
      )}

      {editor && canEdit && (
        <div className="modal-backdrop" onClick={closeEditor}>
          <div
            className="modal modal-wide"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
          >
            <h2 style={{ marginBottom: "0.35rem" }}>
              {editor === "new" ? "Tambah ruang" : "Edit ruang"}
            </h2>
            <form onSubmit={save}>
              {editor === "new" && (
                <div className="field">
                  <label>ID / slug (opsional)</label>
                  <input
                    value={form.id}
                    onChange={(e) =>
                      setForm((s) => ({ ...s, id: e.target.value }))
                    }
                    placeholder="auto dari title jika kosong"
                  />
                </div>
              )}
              <div className="field">
                <label>Title</label>
                <input
                  autoFocus
                  value={form.title}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, title: e.target.value }))
                  }
                  required
                />
              </div>
              <div className="field">
                <label>Description</label>
                <p className="field-hint">
                  Kalimat yang agent ucapkan saat merekomendasikan ruang atau aplikasi ini.
                </p>
                <textarea
                  rows={3}
                  value={form.description}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, description: e.target.value }))
                  }
                />
              </div>
              <div className="field">
                <label>URL (opsional)</label>
                <p className="field-hint">
                  Kosongkan untuk ruang Knowledge saja. Isi URL jika ruang ini juga aplikasi yang bisa dibuka.
                </p>
                <input
                  value={form.url}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, url: e.target.value }))
                  }
                  placeholder="http://..."
                />
              </div>
              <div className="field">
                <label>Kata kunci</label>
                <p className="field-hint">
                  Kata yang biasa disebut orang saat bertanya. Agent memakai ini untuk memilih aplikasi. Satu frasa per baris.
                </p>
                <textarea
                  rows={3}
                  value={form.keywords}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, keywords: e.target.value }))
                  }
                  placeholder={"pos\nkasir\nbuat sales order"}
                />
              </div>
              <div className="field">
                <label>Batasan</label>
                <p className="field-hint">
                  Hal yang aplikasi ini tidak boleh dikira bisa melakukan. Agent membaca ini supaya tidak salah arah. Kosongkan kalau tidak ada batas khusus. Satu kalimat per baris.
                </p>
                <textarea
                  rows={2}
                  value={form.limitations}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, limitations: e.target.value }))
                  }
                  placeholder={"bukan tempat membuat sales order; SO baru dibuat di s-bit\nkhusus dokumen organisasi CSI"}
                />
              </div>
              <div className="field">
                <label>Icon URL</label>
                <input
                  value={form.iconUrl}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, iconUrl: e.target.value }))
                  }
                  placeholder="https://.../icon.png"
                />
                {form.iconUrl && (
                  <img
                    className="app-icon preview"
                    src={form.iconUrl}
                    alt=""
                    style={{ marginTop: "0.5rem" }}
                  />
                )}
              </div>
              <div className="field">
                <label>Sort order</label>
                <input
                  type="number"
                  value={form.sortOrder}
                  onChange={(e) =>
                    setForm((s) => ({
                      ...s,
                      sortOrder: Number(e.target.value),
                    }))
                  }
                />
              </div>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={form.authRequired}
                  onChange={(e) =>
                    setForm((s) => ({
                      ...s,
                      authRequired: e.target.checked,
                    }))
                  }
                />
                Butuh login (tampilkan tombol Login + Sudah login)
              </label>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={form.active}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, active: e.target.checked }))
                  }
                />
                Aktif (tampil di daftar ruang)
              </label>
              <div className="actions" style={{ marginTop: "1rem" }}>
                <button className="btn" type="submit" disabled={saving}>
                  {saving ? "Menyimpan…" : "Simpan"}
                </button>
                <button
                  type="button"
                  className="btn secondary"
                  onClick={closeEditor}
                >
                  Batal
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
