import { useEffect, useMemo, useRef, useState } from "react";
import { hubApi } from "../api/hubApi";
import { uploadImage } from "../api/uploadApi";
import { formatDocDate, renderBlogContent } from "../lib/renderBlogContent.jsx";
import {
  clipboardHasImages,
  clipboardToMarkdown,
  filesToImageMarkdown,
} from "../lib/pasteRich.js";
import {
  IMPORT_ACCEPT,
  KNOWLEDGE_RULES,
  MAX_KNOWLEDGE_CONTENT_CHARS,
  formatTagLabel,
  isBlockedSpreadsheet,
  isKnowledgeImportFile,
  validateImportFile,
  validateKnowledgeDraft,
} from "../lib/knowledgeRules.js";
import { isIT } from "../lib/isIT";
import { navigate, useRoute } from "../lib/router.jsx";
import { useAuthStore } from "../store/authStore";

const isImportFile = isKnowledgeImportFile;

function isImageFile(file) {
  return (
    String(file?.type || "").startsWith("image/") ||
    /\.(png|jpe?g|gif|webp|bmp)$/i.test(file?.name || "")
  );
}

function draftFromPastedText(text) {
  const trimmed = String(text || "").replace(/\u0000/g, "").trim();
  if (!trimmed) return null;
  const first = trimmed
    .split("\n")
    .map((row) => row.replace(/^#+\s*/, "").trim())
    .find(Boolean);
  const title = (first || "Catatan tempel").slice(0, 140);
  const line = trimmed
    .split("\n")
    .map((row) => row.replace(/^#+\s*/, "").trim())
    .find((row) => row && row !== title);
  const summary = !line
    ? ""
    : line.length <= 180
      ? line
      : `${line.slice(0, 180).trim()}…`;
  return { title, summary, content: trimmed };
}

const emptyDraft = (docType = "howto") => ({
  title: "",
  summary: "",
  content: "",
  coverImage: "",
  tags: [],
  appId: null,
  appTitle: null,
  appUrl: null,
  docType: "howto",
  visibility: "internal",
});

export default function KnowledgeBasePage({
  heading = "Knowledge Base",
  description = "Lapisan RAG untuk copilot: SOP, catatan teknis, dan tabel kecil yang di-embed. Data lake adalah gudang mentah terpisah — jangan taruh arsip besar di sini.",
}) {
  const user = useAuthStore((s) => s.user);
  const canEdit = isIT(user);
  const { search } = useRoute();
  const appFromQuery = useMemo(
    () => new URLSearchParams(search).get("app") || "",
    [search],
  );
  const docFromQuery = useMemo(
    () => new URLSearchParams(search).get("doc") || "",
    [search],
  );
  const [apps, setApps] = useState([]);
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [okMsg, setOkMsg] = useState("");
  const [q, setQ] = useState("");
  const [tagFilter, setTagFilter] = useState(appFromQuery || "all");
  const [mode, setMode] = useState("list"); // list | view | edit
  const [activeId, setActiveId] = useState(null);
  const [draft, setDraft] = useState(emptyDraft);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [fromImport, setFromImport] = useState(false);
  const [pasteText, setPasteText] = useState("");
  const [showCover, setShowCover] = useState(false);
  const [roomTitle, setRoomTitle] = useState("");
  const [creatingRoom, setCreatingRoom] = useState(false);
  const contentRef = useRef(null);
  const coverInputRef = useRef(null);
  const inlineInputRef = useRef(null);
  const fileInputRef = useRef(null);
  const contentLen = String(draft.content || "").length;

  const tagLabel = (tag) => formatTagLabel(tag, apps);

  useEffect(() => {
    if (appFromQuery) setTagFilter(appFromQuery);
  }, [appFromQuery]);

  useEffect(() => {
    if (!docFromQuery || !docs.length) return;
    const hit = docs.find((doc) => doc._id === docFromQuery || doc.slug === docFromQuery);
    if (!hit) return;
    setActiveId(hit._id);
    setMode("view");
  }, [docFromQuery, docs]);

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [docsRes, appsRes] = await Promise.all([
        hubApi.listDocs({}),
        hubApi.listApps(),
      ]);
      setDocs(docsRes?.data || []);
      setApps(appsRes?.data || []);
    } catch (err) {
      setError(err.message || "Gagal memuat artikel");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const filtered = useMemo(() => {
    const term = q.trim().toLowerCase();
    return docs.filter((doc) => {
      if (tagFilter !== "all" && doc.appId !== tagFilter) return false;
      if (!term) return true;
      return `${doc.title} ${doc.summary} ${doc.content} ${(doc.tags || []).join(" ")}`
        .toLowerCase()
        .includes(term);
    });
  }, [docs, q, tagFilter]);
  
  const active = docs.find((d) => d._id ===  activeId);

  const requireIT = () => {
    if (canEdit) return true;
    if (!user) {
      setError("Login LDAP diperlukan. Hanya IT yang boleh menulis / mengedit.");
    } else {
      setError("Hanya user dengan description IT yang boleh menulis / mengedit.");
    }
    return false;
  };

  const openView = (id) => {
    if (mode === "edit" && activeId && activeId !== id) {
      if (!window.confirm("Tutup editor? Perubahan yang belum disimpan hilang.")) return;
    }
    setFromImport(false);
    setActiveId(id);
    setMode("view");
    setOkMsg("");
  };

  const appPreset = () => {
    const filterId = tagFilter !== "all" ? tagFilter : null;
    const preset = filterId ? apps.find((p) => p.id === filterId) : null;
    const appId = preset?.id || filterId || null;
    return {
      tags: appId ? [appId] : [],
      appId,
      appTitle: preset?.title || null,
      appUrl: preset?.url || null,
    };
  };

  const openEdit = (doc) => {
    if (!requireIT()) return;
    setDraft({
      title: doc.title || "",
      summary: doc.summary || "",
      content: doc.content || "",
      coverImage: doc.coverImage || "",
      tags: doc.appId ? [doc.appId] : [],
      appId: doc.appId || null,
      appTitle: doc.appTitle || null,
      appUrl: doc.appUrl || null,
      docType: "howto",
      visibility: doc.visibility === "public" ? "public" : "internal",
    });
    setFromImport(false);
    setActiveId(doc._id);
    setMode("edit");
  };

  const setAppCategory = (tag) => {
    const app = apps.find((p) => p.id === tag);
    setDraft((prev) => ({
      ...prev,
      tags: app ? [app.id] : [],
      appId: app?.id || null,
      appTitle: app?.title || null,
      appUrl: app?.url || null,
    }));
  };

  const insertAtCursor = (snippet) => {
    const el = contentRef.current;
    if (!el) {
      setDraft((d) => ({ ...d, content: `${d.content}\n${snippet}\n` }));
      return;
    }
    const start = el.selectionStart ?? draft.content.length;
    const end = el.selectionEnd ?? start;
    const next =
      draft.content.slice(0, start) + snippet + draft.content.slice(end);
    setDraft((d) => ({ ...d, content: next }));
    requestAnimationFrame(() => {
      el.focus();
      const pos = start + snippet.length;
      el.setSelectionRange(pos, pos);
    });
  };

  const handleUpload = async (file, { asCover = false } = {}) => {
    if (!requireIT()) return;
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const url = await uploadImage(file);
      if (asCover) {
        setDraft((d) => ({ ...d, coverImage: url }));
      } else {
        const alt = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ");
        insertAtCursor(`\n![${alt}](${url})\n`);
      }
      setOkMsg("Gambar terunggah");
    } catch (err) {
      setError(err.message || "Upload gagal");
    } finally {
      setUploading(false);
    }
  };

  const openImportedDraft = (data, { extra = "", sourceLabel = "berkas" } = {}) => {
    const preset = appPreset();
    const matches = (docs || []).filter((doc) => {
      const title = String(doc.title || "")
        .trim()
        .toLowerCase();
      const incoming = String(data.title || "")
        .trim()
        .toLowerCase();
      return title && incoming && title === incoming;
    });
    const replaceId = matches.length === 1 ? matches[0]._id : null;
    setDraft({
      ...emptyDraft(),
      tags: preset.appId ? [preset.appId] : [],
      appId: preset.appId,
      appTitle: preset.appTitle,
      appUrl: preset.appUrl,
      title: data.title || "",
      summary: data.summary || "",
      content: data.content || "",
      visibility: "internal",
    });
    setActiveId(replaceId || null);
    setFromImport(true);
    setShowCover(false);
    setRoomTitle("");
    setMode("edit");
    const images = Number(data.imageCount) || 0;
    const warn = Array.isArray(data.warnings) ? data.warnings.filter(Boolean) : [];
    const replaceNote = replaceId
      ? ` Judul sama dengan knowledge yang ada — Simpan akan mengganti dokumen lama.`
      : matches.length > 1
        ? ` Ada beberapa knowledge berjudul sama — pilih yang benar di daftar atau ganti judul.`
        : "";
    const roomNote = preset.appId
      ? ` Ruang dari filter: ${preset.appTitle || preset.appId}.`
      : " Pilih ruang sendiri sebelum simpan. AI tidak menentukan ruang.";
    const notes = [
      `Draf siap${images ? ` dengan ${images} gambar` : ""} dari ${sourceLabel}.${roomNote}${replaceNote}${extra}`,
      ...warn,
    ];
    setError("");
    setOkMsg(notes.join(" "));
  };

  const importDocumentFile = async (file, { extra = "" } = {}) => {
    if (!requireIT()) return;
    if (!file) return;
    const blocked = validateImportFile(file);
    if (blocked) {
      setError(blocked);
      return;
    }
    setImporting(true);
    setError("");
    setOkMsg("");
    try {
      const res = await hubApi.importDocument(file);
      openImportedDraft(
        { ...(res?.data || {}), fileName: file.name },
        { extra, sourceLabel: "berkas" },
      );
    } catch (err) {
      setError(err.message || "Berkas gagal dibaca");
    } finally {
      setImporting(false);
    }
  };

  const applyPastedText = (raw, { imageCount = 0 } = {}) => {
    if (!requireIT()) return;
    const data = draftFromPastedText(raw);
    if (!data) {
      setError("Tempel teks dulu");
      return;
    }
    if (data.content.length > MAX_KNOWLEDGE_CONTENT_CHARS) {
      setError(
        `Teks terlalu panjang (${data.content.length.toLocaleString("id-ID")} karakter). Batas ${MAX_KNOWLEDGE_CONTENT_CHARS.toLocaleString("id-ID")} — pecah topik, jangan dump massal.`,
      );
      return;
    }
    setError("");
    setPasteText("");
    openImportedDraft({ ...data, imageCount }, { sourceLabel: "teks" });
  };

  const applyPastedClipboard = async (clipboardData) => {
    if (!requireIT()) return;
    setImporting(true);
    setError("");
    setOkMsg("");
    try {
      const { markdown, imageCount } = await clipboardToMarkdown(clipboardData, {
        upload: uploadImage,
      });
      applyPastedText(markdown, { imageCount });
    } catch (err) {
      setError(err.message || "Tempel gagal dibaca");
    } finally {
      setImporting(false);
    }
  };

  const applyDroppedImages = async (files) => {
    if (!requireIT()) return;
    setImporting(true);
    setError("");
    setOkMsg("");
    try {
      const { markdown, imageCount } = await filesToImageMarkdown(files, {
        upload: uploadImage,
      });
      applyPastedText(markdown, { imageCount });
    } catch (err) {
      setError(err.message || "Gambar gagal diunggah");
    } finally {
      setImporting(false);
    }
  };

  const save = async (e) => {
    e.preventDefault();
    if (!requireIT()) return;
    const clientError = validateKnowledgeDraft(draft);
    if (clientError) {
      setOkMsg("");
      setError(clientError);
      requestAnimationFrame(() => {
        document.getElementById("knowledge-save-feedback")?.scrollIntoView({
          behavior: "smooth",
          block: "nearest",
        });
      });
      return;
    }
    const roomName = draft.appTitle || draft.appId;
    if (
      !window.confirm(
        `Simpan ke ruang “${roomName}”? Salah ruang membuat AI mencari di dinding yang salah.`,
      )
    ) {
      return;
    }
    setSaving(true);
    setError("");
    setOkMsg("");
    try {
      const body = {
        docType: draft.docType === "technical" ? "technical" : "howto",
        title: draft.title.trim(),
        summary: draft.summary.trim(),
        content: draft.content,
        coverImage: draft.coverImage || null,
        tags: draft.tags,
        appId: draft.appId,
        appTitle: draft.appTitle,
        appUrl: draft.appUrl,
        visibility: draft.visibility === "public" ? "public" : "internal",
      };
      let saved;
      let warnings = [];
      let replaced = false;
      if (activeId) {
        const res = await hubApi.updateDoc(activeId, body);
        saved = res.data;
        warnings = res.warnings || [];
        replaced = true;
      } else {
        const res = await hubApi.createDoc(body);
        saved = res.data;
        warnings = res.warnings || [];
        replaced = Boolean(res.replaced);
      }
      if (!saved?._id) {
        throw new Error("Simpan berhasil tanpa id dokumen — coba muat ulang halaman");
      }
      await load();
      setActiveId(saved._id);
      setFromImport(false);
      setMode("view");
      setOkMsg(
        warnings.length
          ? `Tersimpan. Catatan: ${warnings.join(" ")}`
          : replaced
            ? "Knowledge lama dengan judul sama diganti dan diindeks ulang"
            : "Knowledge tersimpan dan diindeks untuk AI",
      );
    } catch (err) {
      setOkMsg("");
      setError(err.message || "Gagal menyimpan");
      requestAnimationFrame(() => {
        document.getElementById("knowledge-save-feedback")?.scrollIntoView({
          behavior: "smooth",
          block: "nearest",
        });
      });
    } finally {
      setSaving(false);
    }
  };

  const remove = async () => {
    if (!requireIT() || !activeId) return;
    if (!window.confirm("Hapus knowledge ini?")) return;
    try {
      await hubApi.deleteDoc(activeId);
      setMode("list");
      setActiveId(null);
      await load();
      setOkMsg("Knowledge dihapus");
    } catch (err) {
      setError(err.message || "Gagal menghapus");
    }
  };

  const docsHref = ({ app = tagFilter, doc } = {}) => {
    const params = new URLSearchParams();
    if (app && app !== "all") params.set("app", app);
    if (doc && doc !== "all") params.set("doc", doc);
    const qs = params.toString();
    return qs ? `/knowledge-base?${qs}` : "/knowledge-base";
  };

  const clearAppFilter = () => {
    setTagFilter("all");
    navigate(docsHref({ app: "all" }));
  };

  const applyTagFilter = (id) => {
    setTagFilter(id);
    navigate(docsHref({ app: id }));
  };

  const createRoom = async () => {
    const title = roomTitle.trim();
    if (!title) {
      setError("Nama ruang wajib");
      return;
    }
    setCreatingRoom(true);
    setError("");
    try {
      const res = await hubApi.createApp({
        title,
        kind: "room",
        description: "Ruang knowledge",
      });
      const room = res?.data;
      if (!room?.id) throw new Error("Ruang tersimpan tanpa id");
      setApps((prev) => [...prev.filter((item) => item.id !== room.id), room]);
      setDraft((prev) => ({
        ...prev,
        tags: [room.id],
        appId: room.id,
        appTitle: room.title,
        appUrl: room.url || null,
      }));
      setRoomTitle("");
      setOkMsg(`Ruang “${room.title}” dibuat. Dipakai untuk knowledge ini.`);
    } catch (err) {
      setError(err.message || "Gagal membuat ruang");
    } finally {
      setCreatingRoom(false);
    }
  };

  return (
    <div className="blog-docs knowledge-page">
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl">{heading}</h1>
          <p className="mt-1 max-w-2xl text-ink-soft">{description}</p>
        </div>
        {mode !== "list" && (
          <button
            className="hub-btn-ghost lg:hidden"
            type="button"
            onClick={() => {
              setFromImport(false);
              setMode("list");
            }}
          >
            ← Daftar knowledge
          </button>
        )}
      </header>

      <aside className="knowledge-rules" aria-label="Aturan knowledge">
        <strong>Aturan korpus</strong>
        <ul>
          {KNOWLEDGE_RULES.map((rule) => (
            <li key={rule}>{rule}</li>
          ))}
        </ul>
      </aside>

      {error && <div className="alert error">{error}</div>}
      {okMsg && <div className="alert ok">{okMsg}</div>}

      {mode === "list" && canEdit && (
        <div
          className={`pdf-drop${dragOver ? " over" : ""}`}
          tabIndex={0}
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            const files = [...(e.dataTransfer.files || [])];
            const blocked = files.find(isBlockedSpreadsheet);
            if (blocked) {
              setError(validateImportFile(blocked));
              return;
            }
            const file = files.find(isImportFile);
            if (file) {
              importDocumentFile(file, {
                extra: files.length > 1 ? " Satu berkas sekali jatuh." : "",
              });
              return;
            }
            const images = files.filter(isImageFile);
            if (images.length) {
              applyDroppedImages(images);
              return;
            }
            setError("Format: CSV (tabel), PDF/DOC (narasi), TXT — bukan XLSX");
          }}
          onPaste={(e) => {
            const files = [...(e.clipboardData?.files || [])];
            const blocked = files.find(isBlockedSpreadsheet);
            if (blocked) {
              e.preventDefault();
              setError(validateImportFile(blocked));
              return;
            }
            const file = files.find(isImportFile);
            if (file) {
              e.preventDefault();
              importDocumentFile(file);
              return;
            }
            if (clipboardHasImages(e.clipboardData)) {
              e.preventDefault();
              applyPastedClipboard(e.clipboardData);
              return;
            }
            const text = e.clipboardData?.getData("text") || "";
            if (text.trim().length > 20) {
              e.preventDefault();
              applyPastedText(text);
            }
          }}
        >
          <strong>Impor: CSV · TXT · PDF/DOC (narasi)</strong>
          <p>
            Satu topik per berkas. Tabel harus CSV. XLSX tidak support untuk spreadsheet knowledge. Pilih ruang sendiri di editor sebelum
            simpan.
          </p>
          <button
            className="btn secondary"
            type="button"
            disabled={importing}
            onClick={() => fileInputRef.current?.click()}
          >
            {importing ? "Membaca berkas…" : "Pilih berkas"}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept={IMPORT_ACCEPT}
            hidden
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              importDocumentFile(file);
            }}
          />
          <div className="paste-box">
            <label htmlFor="docs-paste">Tempel teks / markdown (bukan dump massal)</label>
            <textarea
              id="docs-paste"
              rows={4}
              value={pasteText}
              onChange={(e) => setPasteText(e.target.value)}
              placeholder="SOP singkat atau markdown table. Max 80.000 karakter setelah simpan."
            />
            <button
              className="btn secondary"
              type="button"
              disabled={importing || !pasteText.trim()}
              onClick={() => applyPastedText(pasteText)}
            >
              Buat draf dari teks
            </button>
          </div>
        </div>
      )}

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(16rem,22rem)_minmax(0,1fr)]">
        <div
          className={`min-w-0 lg:sticky lg:top-0 lg:max-h-[calc(100dvh-7rem)] lg:overflow-y-auto ${
            mode === "list" ? "" : "hidden lg:block"
          }`}
        >
          <div className="blog-filters">
            <div className="field" style={{ marginBottom: 0, flex: 1 }}>
              <label>Cari</label>
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="judul, ringkasan, tag…"
              />
            </div>
          </div>

          <p className="blog-hint" style={{ margin: "0.65rem 0 0.3rem" }}>
            Ruang
          </p>
          <div className="tag-row">
            <button
              type="button"
              className={`chip-btn${tagFilter === "all" ? " active" : ""}`}
              onClick={clearAppFilter}
            >
              Semua ruang
            </button>
            {apps.map((app) => (
              <button
                key={app.id}
                type="button"
                className={`chip-btn${tagFilter === app.id ? " active" : ""}`}
                onClick={() => applyTagFilter(app.id)}
              >
                {app.title}
              </button>
            ))}
          </div>

          {loading ? (
            <div className="panel">Memuat…</div>
          ) : filtered.length === 0 ? (
            <div className="panel">
              Belum ada knowledge
              {tagFilter !== "all" ? ` untuk “${tagLabel(tagFilter)}”` : ""}.
              {canEdit ? " Impor CSV/TXT atau tempel teks di atas." : ""}
            </div>
          ) : (
            <div className="blog-list">
              {filtered.map((doc) => (
                <button
                  key={doc._id}
                  type="button"
                  className={`blog-row${doc._id === activeId ? " ring-2 ring-inset ring-leaf/40" : ""}`}
                  onClick={() => openView(doc._id)}
                >
                  <span className="blog-row-main">
                    <strong>{doc.title}</strong>
                    {doc.summary ? <span>{doc.summary}</span> : null}
                  </span>
                  <span className="blog-row-meta">
                    <span className="chip">{doc.appTitle || tagLabel(doc.appId) || "Belum ada ruang"}</span>
                    <time>{formatDocDate(doc.updatedAt || doc.createdAt)}</time>
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
        <div className={`min-w-0 ${mode === "list" ? "hidden lg:block" : ""}`}>
          {mode === "edit" ? null : active ? (
        <article className="panel blog-article">
          {active.coverImage && (
            <img
              className="blog-cover"
              src={active.coverImage}
              alt=""
            />
          )}
          <div className="meta" style={{ marginBottom: "0.75rem" }}>
            <span className="chip">{active.appTitle || tagLabel(active.appId) || "Belum ada ruang"}</span>
            <span className="chip">
              {active.visibility === "public" ? "Publik" : "Internal"}
            </span>
            <time className="blog-date">
              {formatDocDate(active.updatedAt || active.createdAt)}
            </time>
          </div>
          <h2 className="blog-title">{active.title}</h2>
          {active.summary && <p className="blog-lead">{active.summary}</p>}
          {active.appUrl && (
            <p className="blog-app-link">
              Aplikasi:{" "}
              <a href={active.appUrl} target="_blank" rel="noreferrer">
                {active.appTitle || active.appUrl}
              </a>
            </p>
          )}
          <div className="prose blog-prose">
            {renderBlogContent(active.content)}
          </div>
          <div className="actions" style={{ marginTop: "1.5rem" }}>
            {canEdit && (
              <>
                <button
                  className="btn"
                  type="button"
                  onClick={() => openEdit(active)}
                >
                  Edit
                </button>
                <button className="btn danger" type="button" onClick={remove}>
                  Hapus
                </button>
              </>
            )}
          </div>
        </article>
          ) : (
            <div className="panel text-sm text-ink-soft">Pilih knowledge di daftar untuk dibaca di sini.</div>
          )}

      {mode === "edit" && canEdit && (
        <form className="panel blog-editor" onSubmit={save}>
          <div className="field">
            <label>Judul</label>
            <input
              value={draft.title}
              onChange={(e) =>
                setDraft((d) => ({ ...d, title: e.target.value }))
              }
              placeholder="Judul knowledge"
              required
            />
          </div>
          <div className="field">
            <label>Ringkasan</label>
            <input
              value={draft.summary}
              onChange={(e) =>
                setDraft((d) => ({ ...d, summary: e.target.value }))
              }
              placeholder="Satu kalimat untuk daftar & retrieve"
            />
          </div>

          <div className="field">
            <label>Ruang (pilih satu)</label>
            <div className="knowledge-room-warn" role="note">
              <strong>Hati-hati, jangan salah pilih ruang.</strong>
              Ruang adalah dinding pencarian. Dokumen di ruang yang salah tidak ketemu saat staf bertanya di ruang yang benar, dan bisa menjawab soal divisi lain.
              {draft.appTitle ? ` Sekarang: ${draft.appTitle}.` : " Belum ada ruang terpilih."}
            </div>
            <div className="tag-row">
              {apps.map((app) => (
                <button
                  key={app.id}
                  type="button"
                  className={`chip-btn${draft.appId === app.id ? " active" : ""}`}
                  onClick={() => setAppCategory(app.id)}
                >
                  {app.title}
                </button>
              ))}
            </div>
            <div className="knowledge-custom-tag" style={{ marginTop: "0.6rem" }}>
              <input
                value={roomTitle}
                onChange={(e) => setRoomTitle(e.target.value)}
                placeholder="Nama ruang baru, mis. Gudang"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    createRoom();
                  }
                }}
              />
              <button
                type="button"
                className="btn secondary"
                onClick={createRoom}
                disabled={creatingRoom || !roomTitle.trim()}
              >
                {creatingRoom ? "Membuat…" : "Buat ruang"}
              </button>
            </div>
            <p className="blog-hint">
              Buat ruang baru hanya jika belum ada. AI tidak memilihkan ruang.
            </p>
          </div>

          <div className="field">
            <label>Visibility</label>
            <select
              value={draft.visibility === "public" ? "public" : "internal"}
              onChange={(e) =>
                setDraft((d) => ({ ...d, visibility: e.target.value }))
              }
            >
              <option value="public">Publik, boleh dipakai pengunjung</option>
              <option value="internal">Internal saja</option>
            </select>
            {fromImport && (
              <p className="blog-hint">
                Draf impor. Cek ruang sekali lagi, lalu simpan agar ter-embed.
              </p>
            )}
          </div>

          <div className="field">
            <button
              type="button"
              className="btn ghost"
              onClick={() => setShowCover((v) => !v)}
            >
              {showCover ? "Sembunyikan cover" : "Cover opsional"}
            </button>
            {showCover ? (
              <div className="blog-cover-edit" style={{ marginTop: "0.5rem" }}>
                {draft.coverImage ? (
                  <img src={draft.coverImage} alt="" />
                ) : (
                  <div className="blog-card-cover placeholder short" />
                )}
                <div className="actions">
                  <button
                    type="button"
                    className="btn secondary"
                    disabled={uploading}
                    onClick={() => coverInputRef.current?.click()}
                  >
                    {uploading ? "Mengunggah…" : "Upload cover"}
                  </button>
                  {draft.coverImage && (
                    <button
                      type="button"
                      className="btn ghost"
                      onClick={() => setDraft((d) => ({ ...d, coverImage: "" }))}
                    >
                      Hapus cover
                    </button>
                  )}
                </div>
                <input
                  ref={coverInputRef}
                  type="file"
                  accept="image/*"
                  hidden
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    handleUpload(file, { asCover: true });
                  }}
                />
              </div>
            ) : null}
          </div>

          <div className="field">
            <label>
              Konten (markdown){" "}
              <span className="blog-hint">
                {contentLen.toLocaleString("id-ID")} /{" "}
                {MAX_KNOWLEDGE_CONTENT_CHARS.toLocaleString("id-ID")}
              </span>
            </label>
            <div className="blog-toolbar">
              <button
                type="button"
                className="btn secondary"
                disabled={uploading}
                onClick={() => inlineInputRef.current?.click()}
              >
                Sisipkan gambar
              </button>
              <button
                type="button"
                className="btn secondary"
                onClick={() => insertAtCursor("\n## Subjudul\n")}
              >
                Heading
              </button>
              <button
                type="button"
                className="btn secondary"
                onClick={() => insertAtCursor("\n- poin\n")}
              >
                List
              </button>
              <span className="blog-hint">
                Gambar: <code>![alt](url)</code> · heading <code>##</code> ·
                list <code>-</code>
              </span>
              <input
                ref={inlineInputRef}
                type="file"
                accept="image/*"
                hidden
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  handleUpload(file, { asCover: false });
                }}
              />
            </div>
            <textarea
              ref={contentRef}
              rows={16}
              value={draft.content}
              onChange={(e) =>
                setDraft((d) => ({ ...d, content: e.target.value }))
              }
              placeholder={"# Cara pakai\n\nTulis langkah di sini…\n\n![screenshot](url)\n"}
              required
              onPaste={(e) => {
                if (!clipboardHasImages(e.clipboardData)) return;
                e.preventDefault();
                const data = e.clipboardData;
                (async () => {
                  setUploading(true);
                  setError("");
                  try {
                    const { markdown, imageCount } = await clipboardToMarkdown(data, {
                      upload: uploadImage,
                    });
                    const snippet = markdown.startsWith("\n") ? markdown : `\n${markdown}\n`;
                    const el = contentRef.current;
                    setDraft((d) => {
                      const start = el?.selectionStart ?? d.content.length;
                      const end = el?.selectionEnd ?? start;
                      const next = d.content.slice(0, start) + snippet + d.content.slice(end);
                      requestAnimationFrame(() => {
                        if (!el) return;
                        el.focus();
                        const pos = start + snippet.length;
                        el.setSelectionRange(pos, pos);
                      });
                      return { ...d, content: next };
                    });
                    if (imageCount) setOkMsg(`${imageCount} gambar ikut tertempel.`);
                  } catch (err) {
                    setError(err.message || "Gambar gagal diunggah");
                  } finally {
                    setUploading(false);
                  }
                })();
              }}
            />
          </div>

          {draft.content.trim() && (
            <div className="blog-preview panel">
              <h3>Preview</h3>
              <div className="prose blog-prose">
                {renderBlogContent(draft.content)}
              </div>
            </div>
          )}

          <div id="knowledge-save-feedback">
            {error ? <div className="alert error">{error}</div> : null}
            {okMsg && mode === "edit" ? <div className="alert ok">{okMsg}</div> : null}
          </div>

          <div className="actions">
            <button className="btn" type="submit" disabled={saving}>
              {saving ? "Menyimpan…" : "Simpan"}
            </button>
            <button
              className="btn secondary"
              type="button"
              onClick={() => setMode(activeId ? "view" : "list")}
            >
              Batal
            </button>
          </div>
        </form>
      )}
        </div>
      </div>
    </div>
  );
}
