import { useEffect } from "react";
import Shell from "./components/Shell";
import { navigate, useRoute } from "./lib/router.jsx";
import DaftarRuangPage from "./pages/DaftarRuangPage";
import KnowledgeBasePage from "./pages/KnowledgeBasePage";
import LoginPage from "./pages/LoginPage";
import PlaygroundPage from "./pages/PlaygroundPage";
import PengaturanAgentPage from "./pages/PengaturanAgentPage";
import MasukanChatPage from "./pages/MasukanChatPage";
import PenggunaanAiPage from "./pages/PenggunaanAiPage";
import { authApi } from "./api/authApi";
import { useAuthStore } from "./store/authStore";

function RequireAuth({ user, children }) {
  if (user) return children;

  return (
    <div className="panel">
      <h2>Perlu masuk CSI BOT</h2>
      <p style={{ color: "var(--ink-soft)" }}>
        Halaman ini butuh sesi staf di CSI WORK. Login LDAP dulu.
      </p>
      <button className="btn" onClick={() => navigate("/login")}>
        Ke halaman login
      </button>
    </div>
  );
}

function RouteView({ path, user }) {
  if (path.startsWith("/knowledge-base") || path.startsWith("/docs") || path.startsWith("/technical")) {
    return (
      <RequireAuth user={user}>
        <KnowledgeBasePage />
      </RequireAuth>
    );
  }
  if (path.startsWith("/login")) return <LoginPage />;
  if (path.startsWith("/daftar-ruang") || path.startsWith("/apps")) {
    return (
      <RequireAuth user={user}>
        <DaftarRuangPage />
      </RequireAuth>
    );
  }
  if (path.startsWith("/pengaturan-agent") || path.startsWith("/agent/config")) {
    return (
      <RequireAuth user={user}>
        <PengaturanAgentPage />
      </RequireAuth>
    );
  }
  if (path.startsWith("/masukan-chat")) {
    return (
      <RequireAuth user={user}>
        <MasukanChatPage />
      </RequireAuth>
    );
  }
  if (path.startsWith("/penggunaan-ai")) {
    return (
      <RequireAuth user={user}>
        <PenggunaanAiPage />
      </RequireAuth>
    );
  }
  if (
    path.startsWith("/integrasi") ||
    path.startsWith("/keys") ||
    path.startsWith("/konfigurasi-soap") ||
    path.startsWith("/config")
  ) {
    return (
      <div className="panel">
        <h2>Pindah ke konsol MIDCSI</h2>
        <p className="text-ink-soft">Daftar key, Integrasi/API, dan Konfigurasi SOAP tidak di CSI BOT.</p>
      </div>
    );
  }
  return <PlaygroundPage />;
}

export default function App() {
  const { path } = useRoute();
  const user = useAuthStore((s) => s.user);
  const setSession = useAuthStore((s) => s.setSession);
  const clearSession = useAuthStore((s) => s.clearSession);

  useEffect(() => {
    if (path.startsWith("/login")) return undefined;
    if (!useAuthStore.getState().user && !localStorage.getItem("hub_token")) return undefined;
    let cancel = false;
    authApi
      .me()
      .then((data) => {
        if (cancel || !data?.userInfo) return;
        const current = useAuthStore.getState().user;
        if (current?._id && String(current._id) === String(data.userInfo._id)) return;
        setSession(data.userInfo, localStorage.getItem("hub_token") || undefined);
      })
      .catch(() => {});
    return () => {
      cancel = true;
    };
  }, [path, setSession]);

  if (path.startsWith("/login")) {
    return <RouteView path={path} user={user} />;
  }

  const chat = path === "/" || path === "/agent" || path.startsWith("/playground");

  return (
    <Shell user={user} onLogout={clearSession} chat={chat}>
      <RouteView path={path} user={user} />
    </Shell>
  );
}
