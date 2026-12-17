import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { agentJson, chatToken, clearChatToken } from "../api/agentApi";
import { API_BASE, http } from "../api/http";
import { staffApi } from "../api/staffApi";
import { SalesOrderDraft } from "../components/SalesOrderDraft.jsx";
import { TaxSyncForm } from "../components/TaxSyncForm.jsx";
import { RecapReady, UsageRecapForm } from "../components/UsageRecapForm.jsx";
import { renderReply } from "../lib/renderReply.jsx";
import { navigate } from "../lib/router.jsx";
import { suggestionsFor } from "../lib/composerSuggestions";
import { sourceApp, sourceLine } from "../lib/toolSources";
import { useChatStore } from "../store/chatStore";
import { useAuthStore } from "../store/authStore";

const TOOL_LABEL = {
  search_products: "Mencari produk",
  product_detail: "Membuka detail produk",
  stock_by_location: "Membaca stok per lokasi",
  customer_lookup: "Mencari customer",
  overdue_lookup: "Membaca piutang",
  sales_orders: "Membaca sales order",
  recommend_apps: "Mencari aplikasi internal",
  midcsi_data_query: "Membaca salinan data MIDCSI",
  list_locations: "Membuka daftar lokasi",
  search_knowledge: "Membaca panduan internal",
  propose_sales_order: "Menyiapkan draf sales order",
  request_human: "Minta bantuan manusia",
  petty_cash_warehouses: "Membaca gudang kas kecil",
  petty_cash_logs: "Membaca jurnal kas kecil",
  petty_cash_analytics: "Membaca ringkasan kas kecil",
  petty_cash_categories: "Membaca kategori kas kecil",
  petty_cash_budget: "Membaca budget kas kecil",
  sbit_visits: "Membaca kunjungan s-bit",
  sbit_so_requests: "Membaca put order s-bit",
  sbit_customer_lookup: "Mencari customer s-bit",
  eform_my_tasks: "Membaca tugas e-form",
  eform_instance_lookup: "Mencari pengajuan e-form",
  eform_templates: "Membaca template e-form",
  antrian_bookings: "Membaca booking antrian",
  antrian_docks: "Membaca dock gudang",
  antrian_warehouses: "Membaca gudang antrian",
  invoice_csi_overview: "Membaca ringkasan invoice CSI",
  invoice_csi_history: "Membaca history invoice CSI",
  invoice_csi_documents: "Membaca dokumen invoice CSI",
  invoice_csi_to_list: "Membaca transfer order CSI",
  invoice_csi_do_list: "Membaca delivery order CSI",
  invoice_csi_po_history: "Membaca PO history CSI",
  invoice_ril_overview: "Membaca ringkasan invoice RIL",
  invoice_ril_history: "Membaca history invoice RIL",
  invoice_ril_documents: "Membaca dokumen invoice RIL",
  invoice_ril_to_list: "Membaca transfer order RIL",
  invoice_ril_do_list: "Membaca delivery order RIL",
  invoice_ril_po_history: "Membaca PO history RIL",
  opname_sessions: "Membaca sesi stok opname",
  opname_selisih: "Membaca selisih stok opname",
  opname_sku_status: "Membaca status SKU opname",
  service_returns: "Membaca return service log",
  service_overview: "Membaca overview service log",
  service_customers: "Mencari customer service log",
  claim_list: "Membaca daftar claim",
  claim_status_summary: "Membaca ringkasan status claim",
};

function sourceAppId(row) {
  return String(row?.appId || "").trim();
}

function listTools(rows) {
  const out = [];
  for (const row of rows || []) {
    const name = String(row.name || "").trim();
    if (!name || name === "prepare") continue;
    const appId = sourceAppId(row);
    const scope = String(row.scope || "");
    const slugs = Array.isArray(row.slugs) ? row.slugs.filter(Boolean) : [];
    const key = `${appId}::${scope}::${name}`;
    const current = out.find((item) => `${item.appId}::${item.scope}::${item.name}` === key);
    if (current) {
      if (slugs.length) current.slugs = [...new Set([...(current.slugs || []), ...slugs])];
      continue;
    }
    out.push({ appId, name, scope, slugs });
  }
  return out;
}

function presentReply(text) {
  return String(text || "")
    .replace(/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z/g, "")
    .replace(/Data ini diperbarui pada\s*\.?\s*/gi, "")
    .replace(/Silakan hubungi lokasi yang sesuai untuk informasi lebih lanjut\.?\s*/gi, "")
    .replace(/\blokasi walk-in\b/gi, "lokasi")
    .replace(/[ \t]{2,}/g, " ")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

function plainPreview(text) {
  return presentReply(text)
    .replace(/\*\*([^*\n]+)\*\*/g, "$1")
    .replace(/\s+/g, " ")
    .slice(0, 90);
}

function compactRoom(value) {
  return String(value || "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "");
}

function mentionAt(text, cursor) {
  const before = String(text || "").slice(0, Math.max(0, cursor));
  const match = before.match(/(^|\s)\/([A-Za-z0-9_-]*)$/);
  if (!match) return null;
  return { start: match.index + match[1].length, query: match[2] };
}

function filterRooms(apps, query) {
  const needle = compactRoom(query);
  const rows = (apps || []).filter((app) => app.active !== false && app.id);
  if (!needle) return rows;
  return rows.filter((app) => compactRoom(app.id).includes(needle) || compactRoom(app.title).includes(needle));
}

function greet(name) {
  const hour = new Date().getHours();
  const hello =
    hour < 11 ? "Selamat pagi" : hour < 15 ? "Selamat siang" : hour < 18 ? "Selamat sore" : "Selamat malam";
  return name ? `${hello}, ${name}` : hello;
}

function statusLabel(status) {
  if (status === "live") return "Terhubung";
  if (status === "down") return "Down";
  if (status === "catalog") return "Katalog";
  return "";
}

function mentionIdFromMessage(message, rooms) {
  const ids = [...String(message || "").matchAll(/(?:^|\s)\/([A-Za-z0-9_-]+)/g)].map((row) => row[1]);
  const active = new Set((rooms || []).filter((room) => room.active !== false && room.id).map((room) => room.id));
  return ids.find((id) => active.has(id)) || "";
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

function allCapabilitiesLive(item) {
  const values = capabilityStatuses(item);
  return values.length > 0 && values.every((status) => status === "live");
}

function cardTone(item) {
  const values = capabilityStatuses(item);
  if (values.includes("down")) return "border-red-300 bg-red-50";
  if (allCapabilitiesLive(item)) return "border-emerald-300 bg-emerald-50/70";
  return "border-slate-300 bg-slate-50";
}

function ToolSourcePanel({ rows, apps, live, onOpen }) {
  const [openAll, setOpenAll] = useState(false);
    const cards = listTools(rows).map((row) => {
    const knowledge = row.name === "search_knowledge";
    const app = sourceApp(apps, row.appId) || {
      id: row.appId,
      title: row.appId || "CSI BOT",
      url: "",
      iconUrl: null,
    };
    const source = sourceLine(row, apps);
    const params = new URLSearchParams();
    if (row.appId) params.set("app", row.appId);
    if ((row.slugs || []).length === 1) params.set("doc", row.slugs[0]);
    const qs = params.toString();
    const url = knowledge
      ? qs
        ? `/knowledge-base?${qs}`
        : "/knowledge-base"
      : app.url;
    return {
      key: `${row.appId}-${row.scope || ""}-${row.name}`,
      tool: TOOL_LABEL[row.name] || row.name,
      source,
      url,
      iconUrl: knowledge ? null : app.iconUrl,
    };
  });
  if (live && !cards.length) {
    return (
      <div className="rounded-2xl border border-leaf/15 bg-white px-3 py-3 text-sm text-ink-soft shadow-sm">
        <p className="mb-2 text-[0.7rem] font-semibold tracking-wide text-ink-soft uppercase">Tool & sumber</p>
        <span className="tool-spin mr-2 inline-block align-middle" />
        Menjalankan tool
      </div>
    );
  }
  if (!cards.length) return null;
  const shown = openAll ? cards : cards.slice(0, 4);
  return (
    <div className="overflow-hidden rounded-2xl border border-leaf/15 bg-white shadow-sm" aria-label="Tool dan sumber">
      <p className="border-b border-leaf/10 px-3 py-2 text-[0.7rem] font-semibold tracking-wide text-ink-soft uppercase">
        Tool & sumber
      </p>
      {shown.map((card) => (
        <a
          key={card.key}
          href={card.url || undefined}
          target={card.url && !card.url.startsWith("/") ? "_blank" : undefined}
          rel={card.url && !card.url.startsWith("/") ? "noopener noreferrer" : undefined}
          className="flex w-full items-start gap-3 border-b border-leaf/10 px-3 py-3 text-left last:border-0 hover:bg-paper/80"
          onClick={(event) => {
            if (!card.url) {
              event.preventDefault();
              return;
            }
            if (card.url.startsWith("/") && !event.metaKey && !event.ctrlKey && !event.shiftKey) {
              event.preventDefault();
              navigate(card.url);
            }
          }}
        >
          <div className="min-w-0 flex-1">
            <p className="flex items-center gap-1.5 text-xs text-ink-soft">
              {card.iconUrl ? (
                <img className="h-3.5 w-3.5 rounded-full object-cover" src={card.iconUrl} alt="" />
              ) : null}
              <span className="truncate">Sumber · {card.source}</span>
            </p>
            <p className="mt-1 text-sm font-semibold leading-snug text-ink">{card.tool}</p>
          </div>
          {card.iconUrl ? (
            <img className="h-12 w-12 shrink-0 rounded-xl object-cover" src={card.iconUrl} alt="" />
          ) : (
            <span className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-paper font-display text-lg text-leaf-deep">
              {String(card.source || "?").slice(0, 1).toUpperCase()}
            </span>
          )}
        </a>
      ))}
      {cards.length > 4 ? (
        <button
          type="button"
          className="w-full py-2.5 text-center text-sm font-medium text-ink-soft hover:bg-paper"
          onClick={() => setOpenAll((value) => !value)}
        >
          {openAll ? "Sembunyikan" : "Tampilkan semua"}
        </button>
      ) : null}
    </div>
  );
}

function DislikeBlock({ question, reply, sources, sessionId }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [fail, setFail] = useState("");
  if (!question || !reply || sent) {
    return sent ? <span className="text-xs text-ink-soft">Masukan terkirim</span> : null;
  }
  return (
    <div className="relative">
      <button
        type="button"
        className="rounded-lg px-2 py-1 text-xs text-ink-soft hover:bg-leaf/10"
        aria-label="Jawaban kurang tepat"
        onClick={() => setOpen((value) => !value)}
      >
        Jawaban Salah Klik Ini
      </button>
      {open ? (
        <div className="absolute right-0 z-10 mt-1 w-64 rounded-xl border border-leaf/20 bg-white p-2 shadow-lg">
          <textarea
            rows={3}
            value={note}
            placeholder="Catatan opsional"
            className="w-full resize-none rounded-lg border border-leaf/20 px-2 py-1 text-sm text-ink"
            onChange={(event) => setNote(event.target.value)}
          />
          {fail ? <p className="mt-1 text-xs text-accent">{fail}</p> : null}
          <div className="mt-2 flex justify-end gap-2">
            <button type="button" className="text-xs text-ink-soft" onClick={() => setOpen(false)}>
              Batal
            </button>
            <button
              type="button"
              className="rounded-lg bg-accent px-2 py-1 text-xs text-white disabled:opacity-40"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await http("/api/v1/agent/feedback", {
                    method: "POST",
                    body: { question, reply, note, sources, sessionId },
                  });
                  setSent(true);
                  setOpen(false);
                } catch (err) {
                  setFail(err.message || "Gagal mengirim masukan");
                  setBusy(false);
                }
              }}
            >
              Kirim
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function AppGlyph({ app }) {
  const letter = (app.title || "?").slice(0, 1).toUpperCase();
  const box = "h-9 w-9 shrink-0 rounded-xl border border-leaf/15 bg-white object-cover";
  if (app.iconUrl) {
    return <img className={box} src={app.iconUrl} alt="" />;
  }
  return (
    <span className={`${box} grid place-items-center font-display text-sm text-leaf-deep`}>{letter}</span>
  );
}

export default function PlaygroundPage() {
  const user = useAuthStore((state) => state.user);
  const activeId = useChatStore((state) => state.activeId);
  const nonce = useChatStore((state) => state.nonce);
  const [apps, setApps] = useState([]);
  const [links, setLinks] = useState({ system: {}, local: [], items: [] });
  const [messages, setMessages] = useState([]);
  const [sessionId, setSessionId] = useState("");
  const [input, setInput] = useState("");
  const [toolsUsed, setToolsUsed] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pinned, setPinned] = useState("");
  const [modelMode, setModelMode] = useState("pas");
  const [modelModes, setModelModes] = useState([]);
  const [canSelectModel, setCanSelectModel] = useState(false);
  const abortRef = useRef(null);
  const ignoreNext = useRef(false);
  const turnRef = useRef(0);
  const box = useRef(null);
  const threadRef = useRef(null);
  const mentionListRef = useRef(null);
  const stickBottom = useRef(true);
  const holdScroll = useRef(false);
  const [mention, setMention] = useState(null);
  const [mentionIndex, setMentionIndex] = useState(0);
  const [hintsOpen, setHintsOpen] = useState(true);
  const [jumpLatest, setJumpLatest] = useState(false);

  const mentionHits = useMemo(
    () => (mention ? filterRooms(apps, mention.query) : []),
    [apps, mention],
  );
  const composerHints = useMemo(() => suggestionsFor(apps, input, links), [apps, input, links]);
  const composing = Boolean(input.trim());
  const showComposerHints = !busy && !mention && composerHints.length > 0 && hintsOpen && !composing;
  const showHintToggle = !busy && !mention && composerHints.length > 0 && !composing;

  const nearBottom = (el) => el.scrollHeight - el.scrollTop - el.clientHeight <= 56;

  const followThread = () => {
    const el = threadRef.current;
    if (!el || holdScroll.current || !stickBottom.current) return;
    el.scrollTop = el.scrollHeight;
    setJumpLatest(false);
  };

  const syncStick = () => {
    const el = threadRef.current;
    if (!el) return;
    const atBottom = nearBottom(el);
    stickBottom.current = atBottom;
    setJumpLatest(!atBottom && messages.length > 0);
  };

  useEffect(() => {
    const selected = mentionListRef.current?.querySelector('[aria-selected="true"]');
    selected?.scrollIntoView({ block: "nearest" });
  }, [mentionIndex, mentionHits]);

  useLayoutEffect(() => {
    followThread();
  }, [messages, toolsUsed, busy, sessionId]);

  useEffect(() => {
    const release = () => {
      if (!holdScroll.current) return;
      holdScroll.current = false;
      const el = threadRef.current;
      if (!el) return;
      const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight <= 56;
      stickBottom.current = atBottom;
      setJumpLatest(!atBottom && el.scrollHeight > el.clientHeight + 8);
      if (atBottom) el.scrollTop = el.scrollHeight;
    };
    window.addEventListener("pointerup", release);
    window.addEventListener("pointercancel", release);
    window.addEventListener("touchend", release);
    return () => {
      window.removeEventListener("pointerup", release);
      window.removeEventListener("pointercancel", release);
      window.removeEventListener("touchend", release);
    };
  }, []);

  useEffect(() => {
    const el = threadRef.current;
    if (!el || messages.length === 0) return undefined;
    const ro = new ResizeObserver(() => followThread());
    ro.observe(el);
    const inner = el.firstElementChild;
    if (inner) ro.observe(inner);
    return () => ro.disconnect();
  }, [messages.length, sessionId]);

  useEffect(() => {
    let cancel = false;
    if (!user) {
      setApps([]);
      setLinks({ system: {}, local: [], items: [] });
      return undefined;
    }
    Promise.all([
      staffApi.listApps().catch(() => ({ data: [] })),
      staffApi.listLinks().catch(() => ({ data: { system: {}, local: [], items: [] } })),
    ]).then(([appRes, linkRes]) => {
      if (cancel) return;
      setApps((appRes?.data || []).filter((app) => app.active !== false));
      setLinks(linkRes?.data || { system: {}, local: [], items: [] });
    });
    return () => {
      cancel = true;
    };
  }, [user]);

  useEffect(() => {
    if (!user) {
      setModelModes([]);
      setCanSelectModel(false);
      setModelMode("pas");
      return undefined;
    }
    let cancel = false;
    agentJson("/api/v1/agent/model-modes")
      .then((data) => {
        if (cancel) return;
        const modes = (data.modes || []).filter((mode) => mode.available !== false);
        setModelModes(modes);
        setCanSelectModel(Boolean(data.canSelect) && modes.length > 1);
        setModelMode((current) => (modes.some((mode) => mode.id === current) ? current : "pas"));
      })
      .catch(() => {
        if (cancel) return;
        setModelModes([]);
        setCanSelectModel(false);
        setModelMode("pas");
      });
    return () => {
      cancel = true;
    };
  }, [user]);

  useEffect(() => {
    if (ignoreNext.current) {
      ignoreNext.current = false;
      return undefined;
    }
    abortRef.current?.abort();
    turnRef.current += 1;
    setBusy(false);
    setInput("");
    setHintsOpen(!activeId);
    stickBottom.current = true;
    holdScroll.current = false;
    setJumpLatest(false);
    if (box.current) box.current.style.height = "auto";
    if (!activeId) {
      setMessages([]);
      setSessionId("");
      setToolsUsed([]);
      setPinned("");
      setError("");
      return undefined;
    }
    let cancel = false;
    agentJson(`/api/v1/agent/sessions/${activeId}`)
      .then((data) => {
        if (cancel) return;
        setSessionId(String(data.sessionId || activeId));
        setMessages(data.messages || []);
        setModelMode(data.modelMode === "kuat" || data.modelMode === "precise" ? "kuat" : data.modelMode === "hemat" ? "hemat" : "pas");
        setToolsUsed([]);
        setError("");
      })
      .catch((err) => {
        if (!cancel) setError(err.message || "Percakapan tidak bisa dibuka");
      });
    return () => {
      cancel = true;
    };
  }, [activeId, nonce]);

  const sendText = async (raw) => {
    const message = String(raw || "").trim();
    if (!message || busy) return;
    if (!user) {
      navigate("/login");
      return;
    }
    setError("");
    setBusy(true);
    setHintsOpen(false);
    setInput("");
    stickBottom.current = true;
    holdScroll.current = false;
    setJumpLatest(false);
    setToolsUsed([]);
    if (box.current) box.current.style.height = "auto";
    setMessages((rows) => [
      ...rows,
      { role: "user", content: message },
      { role: "assistant", content: "", pending: true },
    ]);
    const turn = ++turnRef.current;
    const controller = new AbortController();
    abortRef.current = controller;
    try {
      let token = await chatToken();
      let response = await fetch(`${API_BASE}/api/v1/agent/chat`, {
        method: "POST",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          message,
          context: pinned || undefined,
          sessionId: sessionId || undefined,
          modelMode,
          stream: true,
          knowledgeAppId: mentionIdFromMessage(message, apps) || undefined,
        }),
      });
      if (response.status === 401) {
        clearChatToken();
        token = await chatToken();
        response = await fetch(`${API_BASE}/api/v1/agent/chat`, {
          method: "POST",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            message,
            context: pinned || undefined,
            sessionId: sessionId || undefined,
            modelMode,
            stream: true,
            knowledgeAppId: mentionIdFromMessage(message, apps) || undefined,
          }),
        });
      }
      if (!response.ok || !response.body) {
        const failed = await response.json().catch(() => ({}));
        throw new Error(failed.message || `HTTP ${response.status}`);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let draft = "";
      const toolTrace = [];
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split("\n\n");
        buffer = parts.pop() || "";
        if (turn !== turnRef.current) return;
        for (const part of parts) {
          const eventName = part.match(/^event: (.+)$/m)?.[1];
          const dataLine = part.match(/^data: (.+)$/m)?.[1];
          if (!dataLine) continue;
          const data = JSON.parse(dataLine);
          if (eventName === "tool") {
            toolTrace.push({
              name: data.name,
              appId: data.appId || "",
              scope: data.scope || "",
              slugs: Array.isArray(data.slugs) ? data.slugs : [],
            });
            setToolsUsed(toolTrace.filter((row) => row.name));
          }
          if (eventName === "token") {
            draft += data.text || "";
            const snapshot = draft;
            setMessages((rows) => {
              const next = [...rows];
              const last = next[next.length - 1];
              if (last?.role === "assistant" && last.pending) {
                next[next.length - 1] = { role: "assistant", content: snapshot, pending: true };
              } else {
                next.push({ role: "assistant", content: snapshot, pending: true });
              }
              return next;
            });
          }
          if (eventName === "done") {
            const id = String(data.sessionId || "");
            setSessionId(id);
            if (id && useChatStore.getState().activeId !== id) {
              ignoreNext.current = true;
              useChatStore.getState().openSession(id);
            }
            useChatStore.getState().touchList();
            setMessages((rows) => {
              const next = [...rows];
              const last = next[next.length - 1];
              const action = data.action || null;
              const sources = listTools(toolTrace);
              if (last?.role === "assistant") {
                next[next.length - 1] = {
                  role: "assistant",
                  content: data.reply || last.content,
                  action,
                  sources,
                };
              } else if (data.reply || action) {
                next.push({ role: "assistant", content: data.reply || "", action, sources });
              }
              return next;
            });
          }
          if (eventName === "error") throw new Error(data.message || "Agent gagal");
        }
      }
      if (turn !== turnRef.current) return;
      let dangling = false;
      setMessages((rows) => {
        const next = [...rows];
        const last = next[next.length - 1];
        if (last?.role === "assistant" && last.pending) {
          const text = String(last.content || "").trim();
          if (text) next[next.length - 1] = { role: "assistant", content: last.content, sources: listTools(toolTrace) };
          else {
            next.pop();
            dangling = true;
          }
        }
        return next;
      });
      if (dangling) setError("Jawaban terputus");
    } catch (err) {
      if (turn !== turnRef.current) return;
      setMessages((rows) => {
        const next = [...rows];
        const last = next[next.length - 1];
        if (last?.role === "assistant" && last.pending) {
          const text = String(last.content || "").trim();
          if (text) next[next.length - 1] = { role: "assistant", content: last.content };
          else next.pop();
        }
        return next;
      });
      if (err?.name !== "AbortError") setError(err.message || "Gagal mengirim pesan");
    } finally {
      if (turn === turnRef.current) {
        abortRef.current = null;
        setBusy(false);
      }
    }
  };

  const onSubmit = (event) => {
    event.preventDefault();
    if (mentionHits.length) return;
    sendText(input);
  };

  const refreshMention = (text, cursor) => {
    const next = mentionAt(text, cursor);
    setMention(next);
    setMentionIndex(0);
  };

  const pickRoom = (app) => {
    if (!app?.id) return;
    const cursor = box.current?.selectionStart ?? input.length;
    const at = mention || mentionAt(input, cursor);
    if (!at) return;
    const next = `${input.slice(0, at.start)}/${app.id} ${input.slice(cursor)}`;
    setInput(next);
    setMention(null);
    setMentionIndex(0);
    requestAnimationFrame(() => {
      const pos = at.start + String(app.id).length + 2;
      const el = box.current;
      if (!el) return;
      el.focus();
      el.setSelectionRange(pos, pos);
      el.style.height = "auto";
      el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
    });
  };

  const empty = messages.length === 0;
  const name = user?.name || user?.username || "";
  const lastAssistant = messages.findLast((row) => row.role === "assistant");
  const sourceRows = busy ? toolsUsed : lastAssistant?.sources || [];
  const showSources = busy || listTools(sourceRows).length > 0;
  const chatFrame = showSources
    ? "mx-auto flex w-full max-w-5xl gap-8"
    : "mx-auto w-full max-w-3xl";

  const openApp = (url) => window.open(url, "_blank", "noopener,noreferrer");

  return (
    <div className="flex h-full min-h-0 w-full min-w-0 flex-col">
      <div
        ref={threadRef}
        className={`relative min-h-0 flex-1 overflow-y-auto${empty ? "" : " thread live"}`}
        onScroll={syncStick}
        onWheel={(event) => {
          if (event.deltaY < 0) {
            stickBottom.current = false;
            setJumpLatest(messages.length > 0);
          }
        }}
        onPointerDown={() => {
          holdScroll.current = true;
        }}
        onTouchStart={() => {
          holdScroll.current = true;
        }}
        onKeyDown={(event) => {
          if (event.key === "ArrowUp" || event.key === "PageUp" || event.key === "Home") {
            stickBottom.current = false;
            setJumpLatest(messages.length > 0);
          }
        }}
      >
        {empty ? (
          <div className="mx-auto flex w-full max-w-3xl flex-col px-6 py-10">
            <p className="m-0 text-xs font-bold tracking-[0.14em] text-leaf uppercase">
              CSI BOT · CSI WORK
            </p>
            <h1 className="mt-2 font-display text-3xl leading-tight text-ink">{greet(name)}</h1>
            <p className="mt-2 text-sm text-ink-soft">
              Tanya aplikasi internal, Knowledge, lalu data baca dari tool yang aktif. Saran pertanyaan ada di kotak bawah, lengkap dengan aplikasi yang kena.
            </p>
            {(links.items || []).length > 0 && (
              <div className="mt-8">
                <div className="mb-2 flex items-baseline justify-between gap-3">
                  <h2 className="m-0 font-sans text-xs font-bold tracking-wide text-ink-soft uppercase">
                    Supported tools
                  </h2>
                  <button type="button" className="text-sm text-leaf-deep underline" onClick={() => navigate("/daftar-ruang")}>
                    Daftar Ruang
                  </button>
                </div>
                <div className="mb-3 flex flex-wrap gap-1.5">
                  <LinkChip tag="Qdrant" status={links.system?.qdrant} />
                  <LinkChip tag="LLM" status={links.system?.llm} />
                  {(links.local || []).map((row) => (
                    <LinkChip key={row.id} tag={`${row.tag || "Lokal"} · ${row.title}`} status={row.status} />
                  ))}
                </div>
                <p className="mb-3 text-xs text-ink-soft">
                  Qdrant dan LLM adalah inti CSI BOT. Kartu di bawah mengecek layanan aplikasi itu sendiri.
                </p>
                {downAppTitles(links.items).length ? (
                  <p className="mb-3 text-xs font-medium text-red-800">
                    Down: {downAppTitles(links.items).join(", ")}
                  </p>
                ) : (
                  <p className="mb-3 text-xs text-emerald-800">Layanan aplikasi yang dicek sedang terhubung.</p>
                )}
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {(links.items || []).map((item) => {
                    const openKnowledge = () => navigate(`/knowledge-base?app=${encodeURIComponent(item.id)}`);
                    const insertMention = () => {
                      setInput((current) => (current.trim() ? `${current.trim()} /${item.id} ` : `/${item.id} `));
                      requestAnimationFrame(() => box.current?.focus());
                    };
                    return (
                      <div
                        key={item.id}
                        className={`flex min-w-0 flex-col gap-2 rounded-xl border-2 px-3 py-2 ${cardTone(item)}`}
                      >
                        <div className="flex min-w-0 items-center gap-3">
                          <AppGlyph app={item} />
                          <span className="min-w-0">
                            <strong className="block truncate text-sm font-semibold text-ink">{item.title}</strong>
                            <span className="block truncate text-xs text-ink-soft">{item.description || item.id}</span>
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          {(item.tags || []).includes("RAG") ? (
                            <button type="button" onClick={openKnowledge}>
                              <LinkChip tag="Knowledge" />
                            </button>
                          ) : null}
                          {(item.tags || []).includes("API") ? <LinkChip tag="API" status={item.api} /> : null}
                          {(item.tags || []).includes("Form") ? <LinkChip tag="Form" status={item.form} /> : null}
                          {(item.tags || []).includes("Lokal") ? <LinkChip tag="Lokal" status={item.api || item.form} /> : null}
                          <span className="ml-auto flex gap-2">
                            {(item.tags || []).includes("RAG") ? (
                              <button type="button" className="text-[0.7rem] text-leaf-deep underline" onClick={insertMention}>
                                /{item.id}
                              </button>
                            ) : null}
                            {item.url ? (
                              <button
                                type="button"
                                className="text-[0.7rem] font-medium text-ink-soft hover:text-ink"
                                onClick={() => openApp(item.url)}
                              >
                                Buka
                              </button>
                            ) : null}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="w-full px-4 py-6 sm:px-6">
          <div className={`${chatFrame} items-start`}>
            <div className="min-w-0 flex-1 space-y-5">
              {messages.map((item, index) => {
                if (item.role === "assistant" && !item.pending && !presentReply(item.content) && !item.action) return null;
                const priorUser = [...messages.slice(0, index)].reverse().find((row) => row.role === "user");
                if (item.role === "user") {
                  return (
                    <div key={`${item.role}-${index}`} className="flex justify-end">
                      <div className="max-w-[min(100%,32rem)] rounded-2xl bg-leaf/10 px-3.5 py-2 text-sm text-ink">
                        {item.content}
                      </div>
                    </div>
                  );
                }
                return (
                  <div key={`${item.role}-${index}`} className="min-w-0">
                    <div className="mb-1 flex items-center gap-1">
                      {!item.pending ? (
                        <DislikeBlock
                          question={String(priorUser?.content || "")}
                          reply={presentReply(item.content)}
                          sources={item.sources || []}
                          sessionId={sessionId}
                        />
                      ) : null}
                      <button
                        type="button"
                        className={`pin-side${pinned && presentReply(item.content) === pinned ? " on" : ""}`}
                        aria-pressed={Boolean(pinned && presentReply(item.content) === pinned)}
                        title="Tandai sebagai konteks"
                        onClick={() => {
                          const text = presentReply(item.content);
                          setPinned((current) => (current === text ? "" : text));
                        }}
                      >
                        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
                          <path
                            d="M6.2 1.8h3.6l.4 3.2 2.2 1.3v1.4H9.2L8.6 14 7.4 8.7H3.6V7.3l2.2-1.3.4-4.2Z"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.3"
                            strokeLinejoin="round"
                          />
                        </svg>
                      </button>
                    </div>
                    {item.pending && !String(item.content || "").trim() ? (
                      <span className="thinking" aria-label="Menyusun jawaban">
                        <span />
                        <span />
                        <span />
                      </span>
                    ) : (
                      <>
                        {item.action?.kind === "sales_order_draft"
                          ? null
                          : presentReply(item.content)
                            ? renderReply(presentReply(item.content))
                            : null}
                        {item.action?.kind === "sales_order_draft" ? (
                          <SalesOrderDraft
                            action={item.action}
                            disabled={busy}
                            onOutcome={(result) => {
                              if (result?.ok) return;
                              setMessages((rows) => [
                                ...rows,
                                {
                                  role: "assistant",
                                  content: result.message || "Sales order tidak terkirim. Hubungi tim terkait.",
                                },
                              ]);
                            }}
                          />
                        ) : null}
                        {item.action?.kind === "usage_recap_form" ? (
                          <UsageRecapForm
                            action={item.action}
                            disabled={busy}
                            sessionId={sessionId}
                            onOutcome={(result) => {
                              setMessages((rows) => [
                                ...rows,
                                {
                                  role: "assistant",
                                  content: result?.message || (result?.ok ? "Rekap penggunaan aplikasi sudah siap." : "Rekap penggunaan aplikasi gagal disiapkan."),
                                  action: result?.ok ? result.action : undefined,
                                },
                              ]);
                            }}
                          />
                        ) : null}
                        {item.action?.kind === "usage_recap_ready" ? <RecapReady action={item.action} /> : null}
                        {item.action?.kind === "taxsync_form" ? (
                          <TaxSyncForm action={item.action} disabled={busy} />
                        ) : null}
                      </>
                    )}
                    {item.pending && String(item.content || "").trim() ? <span className="caret" /> : null}
                    <div className="mt-4 lg:hidden">
                      <ToolSourcePanel rows={item.pending ? toolsUsed : item.sources} apps={apps} live={item.pending} onOpen={openApp} />
                    </div>
                  </div>
                );
              })}
            </div>
            {showSources ? (
              <aside className="hidden w-72 shrink-0 lg:block">
                <div className="sticky top-4">
                  <ToolSourcePanel rows={sourceRows} apps={apps} live={busy} onOpen={openApp} />
                </div>
              </aside>
            ) : null}
          </div>
          </div>
        )}
        {jumpLatest ? (
          <button
            type="button"
            className="thread-jump"
            onClick={() => {
              stickBottom.current = true;
              holdScroll.current = false;
              followThread();
            }}
          >
            Pesan terbaru
          </button>
        ) : null}
      </div>
      <div className="composer-dock relative z-20 shrink-0 px-4 py-3 sm:px-6">
        {error ? (
          <div className={`mb-2 rounded-lg border border-accent/30 bg-white px-3 py-2 text-sm text-accent ${empty ? "mx-auto max-w-3xl" : chatFrame}`}>
            {error}
          </div>
        ) : null}
        {user ? (
          <div className={empty ? "mx-auto w-full max-w-3xl" : chatFrame}>
          <form
            className="composer-shell flex min-w-0 flex-1 flex-col gap-3"
            onSubmit={onSubmit}
          >
            {pinned ? (
              <div className="flex items-center justify-between gap-2 rounded-lg bg-paper px-2 py-1 text-xs text-ink-soft">
                <span className="truncate">{plainPreview(pinned)}</span>
                <button type="button" className="px-1" onClick={() => setPinned("")} aria-label="Lepas tanda">
                  ×
                </button>
              </div>
            ) : null}
            {showHintToggle ? (
              <button
                type="button"
                className="composer-hint-toggle"
                aria-expanded={hintsOpen}
                onClick={() => setHintsOpen((open) => !open)}
              >
                <span>Saran pertanyaan</span>
                <span>{hintsOpen ? "Tutup" : `${composerHints.length} saran · lengkap dengan aplikasi`}</span>
              </button>
            ) : null}
            {showComposerHints ? (
              <div className="composer-hints">
                <div className="mb-2 flex items-baseline justify-between gap-3">
                  <p className="m-0 text-[0.68rem] font-bold tracking-[0.14em] text-ink-soft uppercase">
                    {input.trim() ? "Aplikasi yang kena" : "Saran pertanyaan"}
                  </p>
                  <p className="m-0 text-[0.68rem] text-ink-soft">
                    {composerHints.length} saran · klik untuk isi
                  </p>
                </div>
                <div className="composer-hint-row">
                  {composerHints.map((hint) => (
                    <button
                      key={`${hint.appId}-${hint.text}`}
                      type="button"
                      className="composer-hint"
                      aria-pressed={input.trim() === hint.text}
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => {
                        setInput(hint.text);
                        setHintsOpen(false);
                        requestAnimationFrame(() => {
                          const el = box.current;
                          if (!el) return;
                          el.focus();
                          el.style.height = "auto";
                          el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
                        });
                      }}
                    >
                      <span className="composer-hint-text">{hint.text}</span>
                      <span className="composer-hint-app">{hint.app}</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : null}
            {mention ? (
              <ul
                ref={mentionListRef}
                className="max-h-[min(18rem,45vh)] overflow-y-auto rounded-xl border border-leaf/20 bg-paper py-1"
                role="listbox"
                aria-label="Ruang knowledge"
              >
                {mentionHits.length ? (
                  mentionHits.map((app, index) => (
                    <li key={app.id}>
                      <button
                        type="button"
                        role="option"
                        aria-selected={index === mentionIndex}
                        className={`flex w-full flex-col px-3 py-2 text-left text-sm ${
                          index === mentionIndex ? "bg-leaf/15" : "hover:bg-white"
                        }`}
                        onMouseEnter={() => setMentionIndex(index)}
                        onMouseDown={(event) => {
                          event.preventDefault();
                          event.stopPropagation();
                          pickRoom(app);
                        }}
                      >
                        <span className="font-medium text-ink">{app.title || app.id}</span>
                        <span className="text-xs text-ink-soft">/{app.id}</span>
                      </button>
                    </li>
                  ))
                ) : (
                  <li className="px-3 py-2 text-sm text-ink-soft">Tidak ada ruang yang cocok</li>
                )}
              </ul>
            ) : null}
            <div className="composer-field">
              <textarea
                ref={box}
                rows={1}
                value={input}
                placeholder="Tanya staf: rekap, faktur, claim, stok, sales order. Ketik / untuk pilih ruang"
                className="max-h-40 min-h-12 flex-1 resize-none border-0 bg-transparent py-2 text-[0.95rem] text-ink outline-none"
                onChange={(event) => {
                  const text = event.target.value;
                  setInput(text);
                  if (text.trim()) setHintsOpen(false);
                  event.target.style.height = "auto";
                  event.target.style.height = `${Math.min(event.target.scrollHeight, 160)}px`;
                  refreshMention(text, event.target.selectionStart ?? text.length);
                }}
                onClick={(event) => refreshMention(event.target.value, event.target.selectionStart ?? 0)}
                onKeyUp={(event) => {
                  if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
                    refreshMention(event.target.value, event.target.selectionStart ?? 0);
                  }
                }}
                onKeyDown={(event) => {
                  if (mention && mentionHits.length) {
                    if (event.key === "ArrowDown") {
                      event.preventDefault();
                      setMentionIndex((current) => (current + 1) % mentionHits.length);
                      return;
                    }
                    if (event.key === "ArrowUp") {
                      event.preventDefault();
                      setMentionIndex((current) => (current - 1 + mentionHits.length) % mentionHits.length);
                      return;
                    }
                    if (event.key === "Enter" || event.key === "Tab") {
                      event.preventDefault();
                      pickRoom(mentionHits[mentionIndex] || mentionHits[0]);
                      return;
                    }
                    if (event.key === "Escape") {
                      event.preventDefault();
                      setMention(null);
                      return;
                    }
                  }
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    sendText(input);
                  }
                }}
              />
              {busy ? (
                <button
                  className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-accent text-white shadow-sm"
                  type="button"
                  onClick={() => abortRef.current?.abort()}
                  aria-label="Berhenti"
                >
                  <span className="block h-3 w-3 rounded-sm bg-white" />
                </button>
              ) : (
                <button
                  className="grid h-11 w-11 shrink-0 place-items-center rounded-full bg-leaf text-white shadow-[0_8px_18px_rgba(44,57,142,0.28)] disabled:opacity-40"
                  type="submit"
                  disabled={!input.trim()}
                  aria-label="Kirim"
                >
                  <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
                    <path
                      d="M8 12.8V3.2M4 7.1 8 3.2l4 3.9"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="1.7"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    />
                  </svg>
                </button>
              )}
            </div>
            {canSelectModel ? (
              <label className="flex flex-wrap items-center justify-between gap-2 px-1 text-xs text-ink-soft">
                <span className="hidden sm:inline">Enter kirim · Shift+Enter baris baru</span>
                <span className="ml-auto flex items-center gap-2">
                <span>Mode</span>
                <select
                  className="rounded-full border border-leaf/15 bg-white/80 px-2.5 py-1 text-sm text-ink"
                  value={modelMode}
                  disabled={busy}
                  title={modelModes.find((mode) => mode.id === modelMode)?.description || ""}
                  onChange={(event) => setModelMode(event.target.value)}
                >
                  {modelModes.map((mode) => (
                    <option
                      key={mode.id}
                      value={mode.id}
                      disabled={mode.available === false}
                      title={mode.description}
                    >
                      {mode.model ? `${mode.label} · ${mode.model}` : mode.label}
                    </option>
                  ))}
                </select>
                </span>
              </label>
            ) : null}
          </form>
          {!empty && showSources ? <div className="hidden w-72 shrink-0 lg:block" aria-hidden="true" /> : null}
          </div>
        ) : (
          <button
            className="mx-auto block rounded-xl bg-leaf px-4 py-2.5 text-sm font-medium text-paper"
            type="button"
            onClick={() => navigate("/login")}
          >
            Masuk untuk bertanya
          </button>
        )}
      </div>
    </div>
  );
}
