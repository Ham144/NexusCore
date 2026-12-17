import { useEffect, useState } from "react";
import { clearChatToken, agentJson } from "../api/agentApi";
import { setAuthToken } from "../api/http";
import { isIT } from "../lib/isIT";
import { Link, navigate, useRoute } from "../lib/router.jsx";
import { useChatStore } from "../store/chatStore";
import Brand, { BRAND_NAME } from "./Brand.jsx";

const EXTRAS = [
  { to: "/daftar-ruang", label: "Daftar Ruang" },
  { to: "/knowledge-base", label: "Knowledge Base" },
  { to: "/pengaturan-agent", label: "Pengaturan agent" },
  { to: "/penggunaan-ai", label: "Penggunaan AI" },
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
  const [railCollapsed, setRailCollapsed] = useState(() => {
    try {
      return localStorage.getItem("csi-bot-rail-collapsed") === "1";
    } catch {
      return false;
    }
  });
  const compactRail = railCollapsed && !narrow;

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
    try {
      localStorage.setItem("csi-bot-rail-collapsed", railCollapsed ? "1" : "0");
    } catch {
      /* ignore quota / private mode */
    }
  }, [railCollapsed]);

  const toggleRail = () => setRailCollapsed((open) => !open);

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
    <div
      className={cx(
        "grid h-dvh grid-cols-1 overflow-hidden transition-[grid-template-columns] duration-200",
        compactRail ? "sm:grid-cols-[4.5rem_minmax(0,1fr)]" : "sm:grid-cols-[240px_minmax(0,1fr)]",
      )}
    >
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
          "flex h-dvh min-h-0 flex-col border-r border-leaf/15 bg-paper/95 py-3",
          compactRail ? "px-2" : "px-3",
          "max-sm:fixed max-sm:inset-y-0 max-sm:left-0 max-sm:z-40 max-sm:w-[min(20rem,86vw)] max-sm:shadow-xl max-sm:transition-transform",
          navOpen ? "max-sm:translate-x-0" : "max-sm:-translate-x-full",
        )}
      >
        <div className={cx("mb-3 flex items-center", compactRail ? "flex-col gap-2" : "gap-1")}>
          <button
            type="button"
            className={cx(
              "flex min-h-10 min-w-0 items-center rounded-lg border-0 bg-transparent text-left",
              compactRail ? "justify-center px-0" : "flex-1 gap-2.5 px-1.5",
            )}
            onClick={startNew}
            aria-label="Percakapan baru"
          >
            <Brand compact={compactRail} />
          </button>
          <button
            type="button"
            className="hidden h-9 w-9 shrink-0 place-items-center rounded-[0.7rem] border border-leaf/15 bg-[#fbfcff] text-ink sm:grid"
            aria-label={compactRail ? "Lebarkan menu" : "Kecilkan menu"}
            aria-expanded={!compactRail}
            aria-controls="app-rail"
            title={compactRail ? "Lebarkan menu" : "Kecilkan menu"}
            onClick={toggleRail}
          >
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
              <path
                d={compactRail ? "M6 3.5 10.5 8 6 12.5" : "M10 3.5 5.5 8 10 12.5"}
                fill="none"
                stroke="currentColor"
                strokeWidth="1.7"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>
        <button
          type="button"
          className={cx(
            "mb-3 flex w-full items-center rounded-[0.85rem] border border-leaf/30 bg-[#fbfcff] font-semibold text-leaf-deep",
            compactRail ? "justify-center px-0 py-2.5" : "gap-2 px-3 py-2.5 text-left",
          )}
          onClick={startNew}
          aria-label="Percakapan baru"
          title="Percakapan baru"
        >
          <span
            aria-hidden="true"
            className="grid h-[1.35rem] w-[1.35rem] place-items-center rounded-full bg-leaf text-sm leading-none text-paper"
          >
            +
          </span>
          {compactRail ? null : "Percakapan baru"}
        </button>
        <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-0.5 overflow-x-hidden overflow-y-auto pr-0.5 [scrollbar-width:thin]">
          {compactRail ? null : (
            <p className="mb-1 px-2 text-[0.72rem] font-semibold tracking-wide text-ink-soft uppercase">
              Riwayat
            </p>
          )}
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
                  "block w-full min-w-0 shrink-0 truncate rounded-[0.65rem] border-0 py-2 text-[0.86rem] font-medium",
                  compactRail ? "px-0 text-center" : "px-2.5 text-left",
                  active
                    ? "bg-leaf/15 font-semibold text-leaf-deep"
                    : "bg-transparent text-ink hover:bg-leaf/10",
                )}
                onClick={() => openExisting(String(session.sessionId))}
              >
                {compactRail ? title.slice(0, 1).toUpperCase() : title}
              </button>
            );
          })}
          {user && !sessions.length && !compactRail ? (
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
                className={cx(
                  "absolute bottom-[calc(100%+0.4rem)] z-50 overflow-hidden rounded-2xl border border-leaf/15 bg-white p-1.5 shadow-xl",
                  compactRail ? "left-0 w-56" : "right-0 left-0",
                )}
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
              "w-full rounded-[0.65rem] border-0 bg-transparent py-2 text-[0.86rem] font-medium text-ink-soft hover:bg-leaf/10 hover:text-ink",
              compactRail ? "px-0 text-center" : "px-2.5 text-left",
              extrasOpen && "bg-leaf/10 text-ink",
              isExtra(path) && "text-ink",
            )}
            onClick={() => setExtrasOpen((open) => !open)}
            title="Lainnya"
          >
            {compactRail ? "···" : "Lainnya"}
          </button>
          {user ? (
            <div
              className={cx(
                "flex shrink-0 items-center pt-1 text-[0.8rem] text-ink-soft",
                compactRail ? "justify-center" : "justify-between gap-2 px-1.5",
              )}
            >
              {compactRail ? null : (
                <div className="min-w-0 truncate">
                  {user.username || user.name || "User"}
                  {user.description ? ` · ${user.description}` : ""}
                </div>
              )}
              <button
                className="shrink-0 rounded-lg border border-leaf/20 px-2.5 py-1 text-xs text-ink-soft hover:bg-leaf/10"
                type="button"
                title="Keluar"
                onClick={() => {
                  clearChatToken();
                  setAuthToken(null);
                  onLogout();
                }}
              >
                {compactRail ? "↗" : "Keluar"}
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
        <header
          className={cx(
            "items-center gap-2 border-b border-leaf/15 bg-paper/95 px-3 py-2",
            compactRail ? "flex" : "hidden max-sm:flex",
          )}
        >
          <button
            type="button"
            className="grid h-10 w-10 place-items-center rounded-[0.7rem] border border-leaf/15 bg-[#fbfcff] text-ink"
            aria-label={narrow ? "Buka menu" : compactRail ? "Lebarkan menu" : "Kecilkan menu"}
            aria-expanded={narrow ? navOpen : !compactRail}
            aria-controls="app-rail"
            onClick={() => (narrow ? setNavOpen(true) : toggleRail())}
          >
            <span className="relative block h-0.5 w-4 rounded-full bg-current before:absolute before:top-[-5px] before:left-0 before:block before:h-0.5 before:w-4 before:rounded-full before:bg-current after:absolute after:top-[5px] after:left-0 after:block after:h-0.5 after:w-4 after:rounded-full after:bg-current" />
          </button>
          <strong className="min-w-0 flex-1 truncate font-sans text-[0.95rem] font-bold">{BRAND_NAME}</strong>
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
