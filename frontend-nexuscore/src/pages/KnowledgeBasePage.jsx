import { useEffect, useMemo, useRef, useState } from "react";
import { staffApi } from "../api/staffApi";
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
  MAX_KNOWLEDGE_BATCH_FILES,
  MAX_KNOWLEDGE_CONTENT_CHARS,
  formatTagLabel,
  isBlockedSpreadsheet,
  isKnowledgeImportFile,
  validateImportFile,
  validateKnowledgeBatch,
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

const emptyDraft = () => ({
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
  sourceKind: "",
  pageImages: [],
  sourceFile: "",
});

function titleMatches(docs, title) {
  const incoming = String(title || "")
    .trim()
    .toLowerCase();
  if (!incoming) return [];
  return (docs || []).filter((doc) => {
    const current = String(doc.title || "")
      .trim()
      .toLowerCase();
    return current && current === incoming;
  });
}

function replaceNoteFor(matches, replaceId) {
  if (replaceId) return "Judul sama dengan knowledge yang ada. Simpan akan mengganti dokumen lama.";
  if (matches.length > 1) return "Ada beberapa knowledge berjudul sama. Ganti judul jika ini dokumen baru.";
  return "";
}

function queueItemFromDraft(data, docs, fileName = "") {
  const matches = titleMatches(docs, data.title);
  const replaceId = matches.length === 1 ? matches[0]._id : null;
  return {
    key: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
    fileName: fileName || data.fileName || "",
    title: data.title || "",
    summary: data.summary || "",
    content: data.content || "",
    coverImage: data.coverImage || "",
    visibility: "internal",
    sourceKind: data.sourceKind || "",
    pageImages: Array.isArray(data.pageImages) ? data.pageImages : [],
    sourceFile: data.sourceFile || "",
    imageCount: Number(data.imageCount) || (Array.isArray(data.pageImages) ? data.pageImages.length : 0),
    replaceId,
    replaceNote: replaceNoteFor(matches, replaceId),
    error: "",
  };
}

function draftKind(item) {
  if (item?.sourceKind === "pdf-tutorial") return "PDF tutorial";
  return "Teks";
}

function saveBody(item, room) {
  return {
    docType: "howto",
    title: String(item.title || "").trim(),
    summary: String(item.summary || "").trim(),
    content: item.content,
    coverImage: item.coverImage || null,
    tags: room.appId ? [room.appId] : [],
    appId: room.appId,
    appTitle: room.appTitle,
    appUrl: room.appUrl,
    visibility: item.visibility === "public" ? "public" : "internal",
    sourceKind: item.sourceKind || "",
    pageImages: Array.isArray(item.pageImages) ? item.pageImages : [],
    sourceFile: item.sourceFile || "",
  };
}

function RoomPicker({
  apps,
  appId,
  appTitle,
  roomTitle,
  setRoomTitle,
  creatingRoom,
  onPick,
  onCreate,
  note,
}) {
  const [showNew, setShowNew] = useState(false);
  const createNewRoom = async () => {
    const created = await onCreate();
    if (created) setShowNew(false);
  };
  return (
    <div className="field knowledge-room-pick">
      <label htmlFor="knowledge-room-pick">Ruang</label>
      <select
        id="knowledge-room-pick"
        value={appId || ""}
        onChange={(e) => {
          onPick(e.target.value);
          if (e.target.value) {
            setShowNew(false);
            setRoomTitle("");
          }
        }}
      >
        <option value="">Pilih satu ruang</option>
        {apps.map((app) => (
          <option key={app.id} value={app.id}>
            {app.title}
          </option>
        ))}
      </select>
      <div className="knowledge-room-warn" role="note">
        <strong>{appTitle ? `Akan disimpan ke ${appTitle}.` : "Belum ada ruang terpilih."}</strong>
        Pilih ruang yang sudah ada dari daftar. Mengetik nama ruang baru belum memilih ruang.
        {note ? ` ${note}` : ""}
      </div>
      {showNew ? (
        <div className="knowledge-custom-tag">
          <input
            value={roomTitle}
            onChange={(e) => setRoomTitle(e.target.value)}
            placeholder="Nama ruang baru, mis. Gudang"
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                createNewRoom();
              }
            }}
          />
          <button
            type="button"
            className="btn secondary"
            onClick={createNewRoom}
            disabled={creatingRoom || !roomTitle.trim()}
          >
            {creatingRoom ? "Membuat…" : "Buat"}
          </button>
          <button
            type="button"
            className="btn ghost"
            onClick={() => {
              setShowNew(false);
              setRoomTitle("");
            }}
          >
            Batal
          </button>
        </div>
      ) : (
        <button
          type="button"
          className="btn ghost"
          onClick={() => setShowNew(true)}
        >
          Buat ruang baru
        </button>
      )}
      <p className="blog-hint">Buat ruang baru hanya jika belum ada. AI tidak memilihkan ruang.</p>
    </div>
  );
}

export default function KnowledgeBasePage({
  heading = "Knowledge",
  description = "SOP, tutorial PDF, dan catatan yang dipakai copilot.",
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
  const [mode, setMode] = useState("list"); // list | view | edit | batch
  const [activeId, setActiveId] = useState(null);
  const [draft, setDraft] = useState(emptyDraft);
  const [batchDrafts, setBatchDrafts] = useState([]);
  const [batchRoom, setBatchRoom] = useState({ appId: null, appTitle: null, appUrl: null });
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [fromImport, setFromImport] = useState(false);
  const [pasteText, setPasteText] = useState("");
  const [showPaste, setShowPaste] = useState(false);
  const [roomTitle, setRoomTitle] = useState("");
  const [creatingRoom, setCreatingRoom] = useState(false);
  const contentRef = useRef(null);
  const inlineInputRef = useRef(null);
  const fileInputRef = useRef(null);
  const contentLen = String(draft.content || "").length;
  const busyList = mode === "list" || mode === "view";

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
    try {
      const [docsRes, appsRes] = await Promise.all([
        staffApi.listDocs({}),
        staffApi.listApps(),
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

  const active = docs.find((d) => d._id === activeId);

  const requireIT = () => {
    if (canEdit) return true;
    if (!user) {
      setError("Login LDAP diperlukan. Hanya IT yang boleh menulis / mengedit.");
    } else {
      setError("Hanya user dengan description IT yang boleh menulis / mengedit.");
    }
    return false;
  };

  const leaveUnsaved = () => {
    if (mode === "edit") {
      return window.confirm("Tutup editor? Perubahan yang belum disimpan hilang.");
    }
    if (mode === "batch" && batchDrafts.length) {
      return window.confirm("Tutup antrean batch? Draf yang belum disimpan hilang.");
    }
    return true;
  };

  const openView = (id) => {
    if ((mode === "edit" && activeId && activeId !== id) || mode === "batch") {
      if (!leaveUnsaved()) return;
    }
    setFromImport(false);
    setBatchDrafts([]);
    setActiveId(id);
    setMode("view");
    setOkMsg("");
    setError("");
  };

  const appPreset = () => {
    const filterId = tagFilter !== "all" ? tagFilter : null;
    const preset = filterId ? apps.find((p) => p.id === filterId) : null;
    return {
      appId: preset?.id || null,
      appTitle: preset?.title || null,
      appUrl: preset?.url || null,
    };
  };

  const openEdit = (doc) => {
    if (!requireIT()) return;
    if (mode === "batch" && !leaveUnsaved()) return;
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
      sourceKind: doc.sourceKind || "",
      pageImages: Array.isArray(doc.pageImages) ? doc.pageImages : [],
      sourceFile: doc.sourceFile || "",
    });
    setFromImport(false);
    setBatchDrafts([]);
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
    if (app) setError("");
  };

  const setBatchCategory = (tag) => {
    const app = apps.find((p) => p.id === tag);
    setBatchRoom({
      appId: app?.id || null,
      appTitle: app?.title || null,
      appUrl: app?.url || null,
    });
    if (app) setError("");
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

  const handleUpload = async (file) => {
    if (!requireIT()) return;
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const url = await uploadImage(file);
      const alt = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ");
      insertAtCursor(`\n![${alt}](${url})\n`);
      setOkMsg("Gambar terunggah");
    } catch (err) {
      setError(err.message || "Upload gagal");
    } finally {
      setUploading(false);
    }
  };

  const openImportedDraft = (data, { extra = "", sourceLabel = "berkas" } = {}) => {
    const preset = appPreset();
    const item = queueItemFromDraft(data, docs, data.fileName || "");
    setDraft({
      ...emptyDraft(),
      tags: preset.appId ? [preset.appId] : [],
      appId: preset.appId,
      appTitle: preset.appTitle,
      appUrl: preset.appUrl,
      title: item.title,
      summary: item.summary,
      content: item.content,
      visibility: "internal",
      sourceKind: item.sourceKind,
      pageImages: item.pageImages,
      sourceFile: item.sourceFile,
    });
    setActiveId(item.replaceId || null);
    setFromImport(true);
    setBatchDrafts([]);
    setRoomTitle("");
    setMode("edit");
    const images = item.imageCount;
    const roomNote = preset.appId
      ? ` Ruang dari filter: ${preset.appTitle || preset.appId}. Cek lagi sebelum simpan.`
      : " Pilih ruang sendiri sebelum simpan. AI tidak menentukan ruang.";
    const notes = [
      `Draf siap${images ? ` dengan ${images} gambar` : ""} dari ${sourceLabel}.${roomNote}${item.replaceNote ? ` ${item.replaceNote}` : ""}${extra}`,
    ];
    setError("");
    setOkMsg(notes.join(" "));
  };

  const openBatch = (items, failures = []) => {
    const preset = appPreset();
    setBatchDrafts(items);
    setBatchRoom(preset);
    setFromImport(true);
    setActiveId(null);
    setRoomTitle("");
    setMode("batch");
    const roomNote = preset.appId
      ? ` Ruang dari filter: ${preset.appTitle || preset.appId}. Cek lagi sebelum Simpan semua.`
      : " Pilih satu ruang untuk seluruh batch, lalu Simpan semua.";
    const failNote = failures.length ? ` ${failures.length} berkas gagal: ${failures.join("; ")}.` : "";
    setError(failures.length ? failures.join(" · ") : "");
    setOkMsg(`${items.length} draf siap.${roomNote}${failNote}`);
  };

  const importDocumentFiles = async (fileList) => {
    if (!requireIT()) return;
    const files = [...(fileList || [])];
    if (!files.length) return;
    const blocked = files.find(isBlockedSpreadsheet);
    if (blocked) {
      setError(validateImportFile(blocked));
      return;
    }
    const importable = files.filter(isImportFile);
    if (!importable.length) {
      const images = files.filter(isImageFile);
      if (images.length) {
        await applyDroppedImages(images);
        return;
      }
      setError("Format: CSV (tabel), PDF/DOC (narasi), TXT — bukan XLSX");
      return;
    }
    if (importable.length > MAX_KNOWLEDGE_BATCH_FILES) {
      setError(`Maksimal ${MAX_KNOWLEDGE_BATCH_FILES} berkas per batch.`);
      return;
    }
    setImporting(true);
    setError("");
    setOkMsg("");
    const items = [];
    const failures = [];
    try {
      for (const file of importable) {
        const blockedFile = validateImportFile(file);
        if (blockedFile) {
          failures.push(`${file.name}: ${blockedFile}`);
          continue;
        }
        try {
          const res = await staffApi.importDocument(file);
          items.push(queueItemFromDraft({ ...(res?.data || {}), fileName: file.name }, docs, file.name));
        } catch (err) {
          failures.push(`${file.name}: ${err.message || "gagal dibaca"}`);
        }
      }
    } finally {
      setImporting(false);
    }
    if (!items.length) {
      setError(failures.join(" · ") || "Berkas gagal dibaca");
      return;
    }
    if (items.length === 1) {
      openImportedDraft(items[0], {
        extra: failures.length ? ` ${failures.join("; ")}` : "",
        sourceLabel: "berkas",
      });
      return;
    }
    openBatch(items, failures);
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
    setShowPaste(false);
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
      const body = saveBody(draft, draft);
      let saved;
      let warnings = [];
      let replaced = false;
      if (activeId) {
        const res = await staffApi.updateDoc(activeId, body);
        saved = res.data;
        warnings = res.warnings || [];
        replaced = true;
      } else {
        const res = await staffApi.createDoc(body);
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

  const saveBatch = async (e) => {
    e.preventDefault();
    if (!requireIT()) return;
    const clientError = validateKnowledgeBatch(batchDrafts, batchRoom.appId);
    if (clientError) {
      setOkMsg("");
      setError(clientError);
      return;
    }
    const roomName = batchRoom.appTitle || batchRoom.appId;
    if (
      !window.confirm(
        `Simpan ${batchDrafts.length} berkas ke ruang “${roomName}”? Salah ruang membuat AI mencari di dinding yang salah.`,
      )
    ) {
      return;
    }
    setSaving(true);
    setError("");
    setOkMsg("");
    const remaining = [];
    const warnings = [];
    let savedCount = 0;
    for (const item of batchDrafts) {
      try {
        const body = saveBody(item, batchRoom);
        const res = item.replaceId
          ? await staffApi.updateDoc(item.replaceId, body)
          : await staffApi.createDoc(body);
        savedCount += 1;
        if (res?.warnings?.length) warnings.push(`${item.title}: ${res.warnings.join(" ")}`);
      } catch (err) {
        remaining.push({ ...item, error: err.message || "Gagal menyimpan" });
      }
    }
    await load();
    if (remaining.length) {
      setBatchDrafts(remaining);
      setMode("batch");
      setOkMsg(savedCount ? `${savedCount} knowledge tersimpan.` : "");
      setError(
        `${remaining.length} draf belum tersimpan. ${remaining
          .map((item) => `${item.title || item.fileName}: ${item.error}`)
          .join(" · ")}`,
      );
    } else {
      setBatchDrafts([]);
      setFromImport(false);
      setMode("list");
      setActiveId(null);
      setOkMsg(
        warnings.length
          ? `${savedCount} knowledge tersimpan di ruang “${roomName}”. Catatan: ${warnings.join(" ")}`
          : `${savedCount} knowledge tersimpan di ruang “${roomName}” dan diindeks untuk AI`,
      );
    }
    setSaving(false);
  };

  const remove = async () => {
    if (!requireIT() || !activeId) return;
    if (!window.confirm("Hapus knowledge ini?")) return;
    try {
      await staffApi.deleteDoc(activeId);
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

  const applyTagFilter = (id) => {
    const next = id || "all";
    setTagFilter(next);
    navigate(docsHref({ app: next }));
  };

  const createRoom = async () => {
    const title = roomTitle.trim();
    if (!title) {
      setError("Nama ruang wajib");
      return false;
    }
    const existing = apps.find(
      (app) => String(app.title || "").trim().toLowerCase() === title.toLowerCase(),
    );
    if (existing) {
      if (mode === "batch") setBatchCategory(existing.id);
      else setAppCategory(existing.id);
      setRoomTitle("");
      setOkMsg(`Ruang “${existing.title}” sudah ada. Dipakai untuk knowledge ini.`);
      return true;
    }
    setCreatingRoom(true);
    setError("");
    try {
      const res = await staffApi.createApp({
        title,
        kind: "room",
        description: "Ruang knowledge",
      });
      const room = res?.data;
      if (!room?.id) throw new Error("Ruang tersimpan tanpa id");
      setApps((prev) => [...prev.filter((item) => item.id !== room.id), room]);
      if (mode === "batch") {
        setBatchRoom({
          appId: room.id,
          appTitle: room.title,
          appUrl: room.url || null,
        });
      } else {
        setDraft((prev) => ({
          ...prev,
          tags: [room.id],
          appId: room.id,
          appTitle: room.title,
          appUrl: room.url || null,
        }));
      }
      setRoomTitle("");
      setOkMsg(`Ruang “${room.title}” dibuat. Dipakai untuk knowledge ini.`);
      return true;
    } catch (err) {
      setError(err.message || "Gagal membuat ruang");
      return false;
    } finally {
      setCreatingRoom(false);
    }
  };

  const cancelEditor = () => {
    setFromImport(false);
    setMode(activeId ? "view" : "list");
  };

  const cancelBatch = () => {
    setBatchDrafts([]);
    setFromImport(false);
    setMode("list");
    setOkMsg("");
    setError("");
  };

  return (
    <div className="blog-docs knowledge-page">
      <header className="knowledge-header">
        <div>
          <h1 className="font-display text-3xl">{heading}</h1>
          <p className="mt-1 max-w-2xl text-ink-soft">{description}</p>
        </div>
        {mode !== "list" && (
          <button
            className="hub-btn-ghost lg:hidden"
            type="button"
            onClick={() => {
              if (!leaveUnsaved()) return;
              setFromImport(false);
              setBatchDrafts([]);
              setMode("list");
            }}
          >
            ← Daftar knowledge
          </button>
        )}
      </header>

      <p className="knowledge-room-hint">Ruang dipilih manusia sebelum simpan. AI tidak menentukan ruang.</p>
      <details className="knowledge-rules">
        <summary>Aturan korpus</summary>
        <ul>
          {KNOWLEDGE_RULES.map((rule) => (
            <li key={rule}>{rule}</li>
          ))}
        </ul>
      </details>

      {error && mode !== "edit" && mode !== "batch" ? <div className="alert error">{error}</div> : null}
      {okMsg && mode !== "edit" && mode !== "batch" ? <div className="alert ok">{okMsg}</div> : null}

      {canEdit && (mode === "list" || mode === "view") && (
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
            importDocumentFiles(e.dataTransfer.files);
          }}
          onPaste={(e) => {
            const files = [...(e.clipboardData?.files || [])];
            if (files.length) {
              e.preventDefault();
              importDocumentFiles(files);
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
          <div className="knowledge-import-row">
            <button
              className="btn secondary"
              type="button"
              disabled={importing}
              onClick={() => fileInputRef.current?.click()}
            >
              {importing ? "Membaca berkas…" : "Pilih berkas"}
            </button>
            <button
              className="btn ghost"
              type="button"
              onClick={() => setShowPaste((v) => !v)}
            >
              {showPaste ? "Tutup teks" : "Tulis teks"}
            </button>
            <span className="blog-hint">Jatuhkan PDF, CSV, TXT, atau DOC. Boleh beberapa berkas.</span>
          </div>
          <input
            ref={fileInputRef}
            type="file"
            accept={IMPORT_ACCEPT}
            multiple
            hidden
            onChange={(e) => {
              const files = e.target.files;
              importDocumentFiles(files);
              e.target.value = "";
            }}
          />
          {showPaste ? (
            <div className="paste-box">
              <label htmlFor="docs-paste">Tempel teks / markdown</label>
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
          ) : null}
        </div>
      )}

      <div className="grid items-start gap-4 lg:grid-cols-[minmax(16rem,22rem)_minmax(0,1fr)]">
        <div
          className={`min-w-0 lg:sticky lg:top-0 lg:max-h-[calc(100dvh-7rem)] lg:overflow-y-auto ${
            busyList ? "" : "hidden lg:block"
          }`}
        >
          <div className="knowledge-filter-row">
            <div className="field">
              <label>Cari</label>
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="judul, ringkasan…"
              />
            </div>
            <div className="field">
              <label htmlFor="knowledge-room-filter">Ruang</label>
              <select
                id="knowledge-room-filter"
                value={tagFilter}
                onChange={(e) => applyTagFilter(e.target.value)}
              >
                <option value="all">Semua ruang</option>
                {apps.map((app) => (
                  <option key={app.id} value={app.id}>
                    {app.title}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {loading ? (
            <div className="panel">Memuat…</div>
          ) : filtered.length === 0 ? (
            <div className="panel">
              Belum ada knowledge
              {tagFilter !== "all" ? ` untuk “${tagLabel(tagFilter)}”` : ""}.
              {canEdit ? " Impor berkas atau tulis teks di atas." : ""}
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
        <div className={`min-w-0 ${busyList && mode === "list" ? "hidden lg:block" : ""}`}>
          {mode === "edit" || mode === "batch" ? null : active ? (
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

          {mode === "batch" && canEdit && (
            <form className="panel blog-editor knowledge-batch" onSubmit={saveBatch}>
              <h2 className="blog-title">Simpan beberapa berkas</h2>
              <p className="blog-hint">
                Satu berkas tetap satu knowledge. Pilih satu ruang untuk seluruh batch, lalu Simpan semua.
              </p>
              <ul className="knowledge-batch-list">
                {batchDrafts.map((item) => (
                  <li key={item.key}>
                    <div>
                      <strong>{item.title || item.fileName || "Tanpa judul"}</strong>
                      <p className="blog-hint">
                        {item.fileName ? `${item.fileName} · ` : ""}
                        {draftKind(item)}
                        {item.imageCount ? ` · ${item.imageCount} halaman` : ""}
                      </p>
                      {item.replaceNote ? <p className="blog-hint">{item.replaceNote}</p> : null}
                      {item.error ? <p className="alert error">{item.error}</p> : null}
                    </div>
                    <button
                      type="button"
                      className="btn ghost"
                      onClick={() =>
                        setBatchDrafts((prev) => prev.filter((row) => row.key !== item.key))
                      }
                    >
                      Buang
                    </button>
                  </li>
                ))}
              </ul>
              <RoomPicker
                apps={apps}
                appId={batchRoom.appId}
                appTitle={batchRoom.appTitle}
                roomTitle={roomTitle}
                setRoomTitle={setRoomTitle}
                creatingRoom={creatingRoom}
                onPick={setBatchCategory}
                onCreate={createRoom}
                note="Satu ruang dipakai untuk semua draf di batch ini."
              />
              <div id="knowledge-save-feedback">
                {error ? <div className="alert error">{error}</div> : null}
                {okMsg ? <div className="alert ok">{okMsg}</div> : null}
              </div>
              <div className="actions">
                <button className="btn" type="submit" disabled={saving || importing || !batchDrafts.length}>
                  {saving ? "Menyimpan…" : "Simpan semua"}
                </button>
                <button className="btn secondary" type="button" onClick={cancelBatch}>
                  Batal
                </button>
              </div>
            </form>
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

              <RoomPicker
                apps={apps}
                appId={draft.appId}
                appTitle={draft.appTitle}
                roomTitle={roomTitle}
                setRoomTitle={setRoomTitle}
                creatingRoom={creatingRoom}
                onPick={setAppCategory}
                onCreate={createRoom}
              />
              {fromImport ? (
                <p className="blog-hint">Draf impor. Cek ruang sekali lagi, lalu simpan agar ter-embed.</p>
              ) : null}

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
                  <input
                    ref={inlineInputRef}
                    type="file"
                    accept="image/*"
                    hidden
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = "";
                      handleUpload(file);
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
                  onClick={cancelEditor}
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
