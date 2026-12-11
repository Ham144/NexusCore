import { useEffect, useMemo, useRef, useState } from "react";
import { agentJson, chatToken, clearChatToken } from "../api/agentApi";
import { API_BASE, http } from "../api/http";
import { hubApi } from "../api/hubApi";
import { SalesOrderDraft } from "../components/SalesOrderDraft.jsx";
import { renderReply } from "../lib/renderReply.jsx";
import { navigate } from "../lib/router.jsx";
import { sourceApp, sourceLine } from "../lib/toolSources";
import { useChatStore } from "../store/chatStore";
import { useAuthStore } from "../store/authStore";

const PROMPTS = [
  "Cari produk kipas angin yang murah berkwalitas",
  "Piutang customer",
  "apa aplikasi pembuat SO",
  "Customer dengan piutang terbesar",
  "tolong cek invoice ini",
  "mau mencatat barang masuk dari invoice RIL, pakai aplikasi apa",
  "cara buat promo di app csi super pos",
  "cara menggunakan stok opname gimana",
];

const TOOL_LABEL = {
  search_products: "Mencari produk",
  product_detail: "Membuka detail produk",
  stock_by_location: "Membaca stok per lokasi",
  customer_lookup: "Mencari customer",
  overdue_lookup: "Membaca piutang",
  sales_orders: "Membaca sales order",
  hub_apps: "Mencari aplikasi dan panduan",
  hub_data_query: "Membaca data Hub",
  list_locations: "Membuka daftar lokasi",
  search_knowledge: "Membaca panduan internal",
  propose_sales_order: "Menyiapkan draf sales order",
  request_human: "Minta bantuan manusia",
  petty_cash_warehouses: "Membaca gudang kas kecil",
  petty_cash_logs: "Membaca jurnal kas kecil",
  petty_cash_analytics: "Membaca ringkasan kas kecil",
  petty_cash_categories: "Membaca kategori kas kecil",
  petty_cash_budget: "Membaca budget kas kecil",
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
  const match = before.match(/(^|\s)@([A-Za-z0-9_-]*)$/);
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

function ToolSourcePanel({ rows, apps, live, onOpen }) {
  const [openAll, setOpenAll] = useState(false);
    const cards = listTools(rows).map((row) => {
    const knowledge = row.name === "search_knowledge";
    const app = sourceApp(apps, row.appId) || {
      id: row.appId,
      title: row.appId || "Hub",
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
  const mentionListRef = useRef(null);
  const [mention, setMention] = useState(null);
  const [mentionIndex, setMentionIndex] = useState(0);

  const mentionHits = useMemo(
    () => (mention ? filterRooms(apps, mention.query) : []),
    [apps, mention],
  );

  useEffect(() => {
    const selected = mentionListRef.current?.querySelector('[aria-selected="true"]');
    selected?.scrollIntoView({ block: "nearest" });
  }, [mentionIndex, mentionHits]);

  useEffect(() => {
    let cancel = false;
    hubApi.listApps()
      .catch(() => ({ data: [] }))
      .then((appRes) => {
        if (cancel) return;
        setApps((appRes?.data || []).filter((app) => app.active !== false));
      });
    return () => {
      cancel = true;
    };
  }, []);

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
    setInput("");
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
    const next = `${input.slice(0, at.start)}@${app.id} ${input.slice(cursor)}`;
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

  const openApp = (url) => window.open(url, "_blank", "noopener,noreferrer");

  return (
    <div className="flex h-full min-h-0 w-full min-w-0 flex-col">
      <div className={`min-h-0 flex-1 overflow-y-auto${empty ? "" : " thread live"}`}>
        {empty ? (
          <div className="mx-auto flex w-full max-w-2xl flex-col px-6 py-10">
            <p className="m-0 text-xs font-bold tracking-[0.14em] text-leaf uppercase">
              Copilot internal
            </p>
            <h1 className="mt-2 font-display text-3xl leading-tight text-ink">{greet(name)}</h1>
            <p className="mt-2 text-sm text-ink-soft">
              Stok per lokasi, harga Web, customer toko, piutang, dan order terakhir.
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {PROMPTS.slice(0, 6).map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  className="rounded-full border border-leaf/15 bg-white px-3 py-1.5 text-left text-sm text-ink hover:border-leaf/40"
                  onClick={() => sendText(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>
            {apps.length > 0 && (
              <div className="mt-8">
                <div className="mb-2 flex items-baseline justify-between gap-3">
                  <h2 className="m-0 font-sans text-xs font-bold tracking-wide text-ink-soft uppercase">
                    Aplikasi
                  </h2>
                  <button type="button" className="text-sm text-leaf-deep underline" onClick={() => navigate("/daftar-ruang")}>
                    Daftar Ruang
                  </button>
                </div>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {apps.filter((app) => app.kind !== "room" && app.url).map((app) => (
                    <button
                      key={app.id}
                      type="button"
                      className="flex min-w-0 items-center gap-3 rounded-xl border border-leaf/15 bg-white px-3 py-2 text-left hover:border-leaf/35"
                      onClick={() => openApp(app.url)}
                    >
                      <AppGlyph app={app} />
                      <span className="min-w-0">
                        <strong className="block truncate text-sm font-semibold">{app.title}</strong>
                        <span className="block truncate text-xs text-ink-soft">{app.description || ""}</span>
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="w-full px-4 py-6 sm:px-6 lg:px-10 xl:px-14">
          <div className="grid w-full max-w-5xl grid-cols-1 items-start gap-8 lg:grid-cols-[minmax(0,1fr)_18rem]">
            <div className="min-w-0 space-y-5">
              {messages.map((item, index) => {
                if (item.role === "assistant" && !item.pending && !presentReply(item.content) && !item.action) return null;
                const priorUser = [...messages.slice(0, index)].reverse().find((row) => row.role === "user");
                if (item.role === "user") {
                  return (
                    <div key={`${item.role}-${index}`} className="flex justify-end">
                      <div className="max-w-[min(100%,28rem)] rounded-2xl bg-leaf/10 px-3.5 py-2 text-sm text-ink">
                        {item.content}
                      </div>
                    </div>
                  );
                }
                return (
                  <div key={`${item.role}-${index}`} className="min-w-0">
                    <div className="mb-2 flex items-center justify-end gap-1">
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
            <aside className="hidden lg:block">
              <div className="sticky top-4">
                <ToolSourcePanel rows={sourceRows} apps={apps} live={busy} onOpen={openApp} />
              </div>
            </aside>
          </div>
          </div>
        )}
      </div>
      <div className={`relative z-20 shrink-0 border-t border-leaf/10 bg-paper/90 py-3${empty ? " px-4" : " px-4 sm:px-6 lg:px-10 xl:px-14"}`}>
        {error ? (
          <div className={`mb-2 rounded-lg border border-accent/30 bg-white px-3 py-2 text-sm text-accent${empty ? " mx-auto max-w-2xl" : " max-w-5xl"}`}>
            {error}
          </div>
        ) : null}
        {user ? (
          <div
            className={
              empty
                ? ""
                : "grid w-full max-w-5xl grid-cols-1 gap-8 lg:grid-cols-[minmax(0,1fr)_18rem]"
            }
          >
          <form
            className={`flex w-full flex-col gap-2 rounded-2xl border border-leaf/20 bg-white px-4 py-3 shadow-md${empty ? " mx-auto max-w-2xl" : ""}`}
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
            {canSelectModel ? (
              <label className="flex flex-wrap items-center gap-2 text-xs text-ink-soft">
                <span>Mode</span>
                <select
                  className="rounded-md border border-leaf/20 bg-white px-2 py-1 text-sm text-ink"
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
              </label>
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
                        <span className="text-xs text-ink-soft">@{app.id}</span>
                      </button>
                    </li>
                  ))
                ) : (
                  <li className="px-3 py-2 text-sm text-ink-soft">Tidak ada ruang yang cocok</li>
                )}
              </ul>
            ) : null}
            <div className="flex min-w-0 items-end gap-2">
              <textarea
                ref={box}
                rows={1}
                value={input}
                placeholder="Tanya stok, harga, piutang. Ketik @ untuk pilih ruang"
                className="max-h-40 min-h-11 flex-1 resize-none border-0 bg-transparent py-2 text-sm text-ink outline-none"
                onChange={(event) => {
                  const text = event.target.value;
                  setInput(text);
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
                  className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-accent text-white"
                  type="button"
                  onClick={() => abortRef.current?.abort()}
                  aria-label="Berhenti"
                >
                  <span className="block h-3 w-3 rounded-sm bg-white" />
                </button>
              ) : (
                <button
                  className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-leaf text-white disabled:opacity-40"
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
          </form>
          {empty ? null : <div className="hidden lg:block" aria-hidden="true" />}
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
