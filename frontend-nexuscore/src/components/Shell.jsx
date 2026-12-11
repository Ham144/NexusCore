import { useEffect, useState } from "react";
import { clearChatToken, agentJson } from "../api/agentApi";
import { setAuthToken } from "../api/http";
import { isIT } from "../lib/isIT";
import { Link, navigate, useRoute } from "../lib/router.jsx";
import { useChatStore } from "../store/chatStore";

const EXTRAS = [
  { to: "/daftar-ruang", label: "Daftar Ruang" },
  { to: "/knowledge-base", label: "Knowledge Base" },
  { to: "/pengaturan-agent", label: "Pengaturan agent" },
];

const PATH_ALIAS = {
  "/docs": "/knowledge-base",
  "/technical": "/knowledge-base",
  "/apps": "/daftar-ruang",
  "/agent/config": "/pengaturan-agent",
};

function menuPath(path) {
  for (const [from, to] of Object.entries(PATH_ALIAS)) {
    if (path === from || path.startsWith(`${from}/`)) return to;
  }
  return path;
}

function isExtra(path) {
  const current = menuPath(path);
  if (current === "/masukan-chat" || current.startsWith("/masukan-chat/")) return true;
  return EXTRAS.some((item) => current === item.to || current.startsWith(`${item.to}/`));
}

function cx(...parts) {
  return parts.filter(Boolean).join(" ");
}

export default function Shell({ children, user, onLogout, chat = false }) {
  const { path } = useRoute();
  const sessions = useChatStore((state) => state.sessions);
  const activeId = useChatStore((state) => state.activeId);
  const listVersion = useChatStore((state) => state.listVersion);
  const setSessions = useChatStore((state) => state.setSessions);
  const openSession = useChatStore((state) => state.openSession);
  const newChat = useChatStore((state) => state.newChat);
  const [extrasOpen, setExtrasOpen] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const [narrow, setNarrow] = useState(false);

  useEffect(() => {
    setExtrasOpen(false);
    setNavOpen(false);
  }, [path]);

  useEffect(() => {
    const query = window.matchMedia("(max-width: 639px)");
    const sync = () => setNarrow(query.matches);
    sync();
    query.addEventListener("change", sync);
    return () => query.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    if (!navOpen && !extrasOpen) return undefined;
    const onKey = (event) => {
      if (event.key !== "Escape") return;
      setNavOpen(false);
      setExtrasOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navOpen, extrasOpen]);

  useEffect(() => {
    if (!user) {
      setSessions([]);
      return undefined;
    }
    let cancel = false;
    agentJson("/api/v1/agent/sessions")
      .then((data) => {
        if (!cancel) setSessions(data.sessions || []);
      })
      .catch(() => {
        if (!cancel) setSessions([]);
      });
    return () => {
      cancel = true;
    };
  }, [user, listVersion, setSessions]);

  const startNew = () => {
    newChat();
    setNavOpen(false);
    navigate("/");
  };

  const openExisting = (sessionId) => {
    openSession(sessionId);
    setNavOpen(false);
    navigate("/");
  };

  return (
    <div className="grid h-dvh grid-cols-1 overflow-hidden sm:grid-cols-[240px_minmax(0,1fr)]">
      <button
        type="button"
        aria-label="Tutup menu"
        className={cx(
          "fixed inset-0 z-[35] hidden border-0 bg-black/40 p-0",
          navOpen && "max-sm:block",
        )}
        onClick={() => setNavOpen(false)}
      />
      <aside
        id="app-rail"
        inert={narrow && !navOpen ? true : undefined}
        className={cx(
          "flex h-dvh min-h-0 flex-col border-r border-leaf/15 bg-paper/95 px-3 py-3",
          "max-sm:fixed max-sm:inset-y-0 max-sm:left-0 max-sm:z-40 max-sm:w-[min(20rem,86vw)] max-sm:shadow-xl max-sm:transition-transform",
          navOpen ? "max-sm:translate-x-0" : "max-sm:-translate-x-full",
        )}
      >
        <button
          type="button"
          className="mb-3 flex h-10 w-full items-center gap-2.5 rounded-lg border-0 bg-transparent px-1.5 text-left"
          onClick={startNew}
        >
          <img src="/favicon.svg" alt="" className="h-9 w-9 rounded-lg" />
          <div>
            <p className="text-xs text-ink-soft">NexusCore</p>
            <p className="text-sm font-bold text-ink">Copilot staf</p>
          </div>
        </button>
        <button
          type="button"
          className="mb-3 flex w-full items-center gap-2 rounded-[0.85rem] border border-leaf/30 bg-[#fbfcff] px-3 py-2.5 text-left font-semibold text-leaf-deep"
          onClick={startNew}
        >
          <span
            aria-hidden="true"
            className="grid h-[1.35rem] w-[1.35rem] place-items-center rounded-full bg-leaf text-sm leading-none text-paper"
          >
            +
          </span>
          Percakapan baru
        </button>
        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-0.5 overflow-x-hidden overflow-y-auto pr-0.5 [scrollbar-width:thin]">
          <p className="mb-1 px-2 text-[0.72rem] font-semibold tracking-wide text-ink-soft uppercase">
            Riwayat
          </p>
          {sessions.map((session) => {
            const title = String(session.title || "").trim() || "Percakapan";
            const active = activeId === String(session.sessionId);
            return (
              <button
                key={session.sessionId}
                type="button"
                title={title}
                aria-current={active ? "page" : undefined}
                className={cx(
                  "block w-full min-w-0 shrink-0 truncate rounded-[0.65rem] border-0 px-2.5 py-2 text-left text-[0.86rem] font-medium",
                  active
                    ? "bg-leaf/15 font-semibold text-leaf-deep"
                    : "bg-transparent text-ink hover:bg-leaf/10",
                )}
                onClick={() => openExisting(String(session.sessionId))}
              >
                {title}
              </button>
            );
          })}
          {user && !sessions.length ? (
            <p className="px-2.5 text-[0.82rem] text-ink-soft">Belum ada percakapan.</p>
          ) : null}
        </div>

        <div className="relative mt-2 flex shrink-0 flex-col gap-1.5 border-t border-leaf/15 pt-2.5">
          {extrasOpen ? (
            <>
              <button
                type="button"
                aria-label="Tutup menu lainnya"
                className="fixed inset-0 z-[45] border-0 bg-black/25 p-0"
                onClick={() => setExtrasOpen(false)}
              />
              <div
                role="dialog"
                aria-label="Lainnya"
                className="absolute right-0 bottom-[calc(100%+0.4rem)] left-0 z-50 overflow-hidden rounded-2xl border border-leaf/15 bg-white p-1.5 shadow-xl"
              >
                <nav className="grid gap-0.5">
                  {[...EXTRAS, ...(isIT(user) ? [{ to: "/masukan-chat", label: "Masukan chat" }] : [])].map((item) => {
                    const current = menuPath(path);
                    const on = current === item.to || current.startsWith(`${item.to}/`);
                    return (
                      <Link
                        key={item.to}
                        to={item.to}
                        className={cx(
                          "rounded-xl px-3 py-2.5 text-[0.9rem]",
                          on ? "bg-leaf/10 font-medium text-ink" : "text-ink hover:bg-leaf/10",
                        )}
                        onClick={() => setExtrasOpen(false)}
                      >
                        {item.label}
                      </Link>
                    );
                  })}
                </nav>
              </div>
            </>
          ) : null}
          <button
            type="button"
            aria-expanded={extrasOpen}
            aria-haspopup="dialog"
            className={cx(
              "w-full rounded-[0.65rem] border-0 bg-transparent px-2.5 py-2 text-left text-[0.86rem] font-medium text-ink-soft hover:bg-leaf/10 hover:text-ink",
              extrasOpen && "bg-leaf/10 text-ink",
              isExtra(path) && "text-ink",
            )}
            onClick={() => setExtrasOpen((open) => !open)}
          >
            Lainnya
          </button>
          {user ? (
            <div className="flex shrink-0 items-center justify-between gap-2 px-1.5 pt-1 text-[0.8rem] text-ink-soft">
              <div className="min-w-0 truncate">
                {user.username || user.name || "User"}
                {user.description ? ` · ${user.description}` : ""}
              </div>
              <button
                className="shrink-0 rounded-lg border border-leaf/20 px-2.5 py-1 text-xs text-ink-soft hover:bg-leaf/10"
                type="button"
                onClick={() => {
                  clearChatToken();
                  setAuthToken(null);
                  onLogout();
                }}
              >
                Keluar
              </button>
            </div>
          ) : (
            <Link to="/login" className="btn">
              Masuk
            </Link>
          )}
        </div>
      </aside>
      <div className="flex min-h-0 min-w-0 flex-col overflow-hidden">
        <header className="hidden items-center gap-2 border-b border-leaf/15 bg-paper/95 px-3 py-2 max-sm:flex">
          <button
            type="button"
            className="grid h-10 w-10 place-items-center rounded-[0.7rem] border border-leaf/15 bg-[#fbfcff] text-ink"
            aria-label="Buka menu"
            aria-expanded={navOpen}
            aria-controls="app-rail"
            onClick={() => setNavOpen(true)}
          >
            <span className="relative block h-0.5 w-4 rounded-full bg-current before:absolute before:top-[-5px] before:left-0 before:block before:h-0.5 before:w-4 before:rounded-full before:bg-current after:absolute after:top-[5px] after:left-0 after:block after:h-0.5 after:w-4 after:rounded-full after:bg-current" />
          </button>
          <strong className="min-w-0 flex-1 truncate font-sans text-[0.95rem] font-bold">NexusCore</strong>
          <button
            type="button"
            className="grid h-10 w-10 place-items-center rounded-[0.7rem] border border-leaf/15 bg-[#fbfcff] text-xl leading-none text-ink"
            aria-label="Percakapan baru"
            onClick={startNew}
          >
            +
          </button>
        </header>
        <main
          className={
            chat
              ? "flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-linear-to-b from-[#f7f8fc] to-[#eef1f8]"
              : "min-h-0 flex-1 overflow-auto p-7"
          }
        >
          {children}
        </main>
      </div>
    </div>
  );
}
