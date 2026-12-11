import { useEffect, useMemo, useState } from "react";
import { hubApi } from "../api/hubApi";
import { isIT } from "../lib/isIT";
import { navigate } from "../lib/router.jsx";
import { useAuthStore } from "../store/authStore";

function openApp(url) {
  if (!url) return;
  window.open(url, "_blank", "noopener,noreferrer");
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
      const res = await hubApi.listApps({ all: canEdit });
      setApps(res?.data || []);
    } catch (err) {
      setError(err.message || "Gagal memuat aplikasi");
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
    if (!form.title.trim() || !form.url.trim()) {
      setError("Title dan URL wajib");
      return;
    }
    setSaving(true);
    setError("");
    try {
      const body = {
        id: form.id.trim() || undefined,
        title: form.title.trim(),
        description: form.description.trim(),
        url: form.url.trim(),
        iconUrl: form.iconUrl.trim() || null,
        keywords: lines(form.keywords),
        limitations: lines(form.limitations),
        authRequired: Boolean(form.authRequired),
        sortOrder: Number(form.sortOrder) || 0,
        active: Boolean(form.active),
      };
      if (editor === "new") {
        await hubApi.createApp(body);
      } else {
        await hubApi.updateApp(editor, body);
      }
      closeEditor();
      setOkMsg("Aplikasi tersimpan");
      await load();
    } catch (err) {
      setError(err.message || "Gagal menyimpan");
    } finally {
      setSaving(false);
    }
  };

  const remove = async (app) => {
    if (!canEdit) return;
    if (!window.confirm(`Hapus aplikasi “${app.title}”?`)) return;
    try {
      await hubApi.deleteApp(app.id);
      setOkMsg("Aplikasi dihapus");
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
          <p className="text-sm text-ink-soft">Aplikasi yang bisa dibuka, plus ruang knowledge. Login aplikasi dilakukan di situs itu.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            className="h-9 w-56 rounded-lg border border-black/10 bg-white px-3 text-sm outline-none focus:border-leaf"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Cari aplikasi"
            aria-label="Cari aplikasi"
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

      {loading ? (
        <p className="text-sm text-ink-soft">Memuat…</p>
      ) : (
        <ul className="overflow-hidden rounded-xl border border-black/8 bg-white">
          {list.map((app) => {
            const letter = (app.title || "?").slice(0, 1).toUpperCase();
            return (
              <li
                key={app.id}
                className={`flex items-center gap-3 border-b border-black/6 px-3 py-2.5 last:border-0 ${app.active === false ? "opacity-50" : ""}`}
              >
                {app.iconUrl ? (
                  <img className="h-9 w-9 shrink-0 rounded-lg object-cover" src={app.iconUrl} alt="" />
                ) : (
                  <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-paper text-sm font-semibold text-leaf-deep">
                    {letter}
                  </span>
                )}
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-ink">
                    {app.title}
                    {app.active === false ? <span className="ml-2 text-xs font-normal text-ink-soft">nonaktif</span> : null}
                  </p>
                  <p className="truncate text-xs text-ink-soft">{app.description || app.url}</p>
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
                    Hapus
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
              {editor === "new" ? "Tambah aplikasi" : "Edit aplikasi"}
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
                  Kalimat yang agent ucapkan saat merekomendasikan aplikasi ini.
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
                <label>URL</label>
                <input
                  value={form.url}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, url: e.target.value }))
                  }
                  placeholder="http://..."
                  required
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
                Aktif (tampil di daftar publik)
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
