import { useState } from "react";
import { authApi } from "../api/authApi";
import { setAuthToken } from "../api/http";
import { navigate } from "../lib/router.jsx";
import { useAuthStore } from "../store/authStore";

const ORG_ID = "nexus";

export default function LoginPage() {
  const setSession = useAuthStore((s) => s.setSession);
  const [form, setForm] = useState({ username: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const onSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await authApi.loginLdap({
        username: form.username,
        password: form.password,
        selectedOrg: ORG_ID,
      });
      const user = res?.data || res?.user || null;
      const token = res?.access_token || null;
      setAuthToken(token);
      setSession(user, token);
      navigate("/");
    } catch (err) {
      setError(err.message || "Login gagal.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-brand">
          <img src="/favicon.svg" alt="" width="40" height="40" />
          <div>
            <strong>NexusCore</strong>
            <span>Copilot staf · LDAP</span>
          </div>
        </div>

        <header className="page-head" style={{ marginBottom: "1.25rem" }}>
          <h1>Masuk</h1>
          <p>Copilot staf: chat, Knowledge, pengaturan model. Masuk dengan LDAP.</p>
        </header>

        {error && <div className="alert error">{error}</div>}

        <form className="panel login-form" onSubmit={onSubmit}>
          <div className="field">
            <label>Username</label>
            <input
              autoFocus
              autoComplete="username"
              value={form.username}
              onChange={(e) => setForm((s) => ({ ...s, username: e.target.value }))}
              required
            />
          </div>
          <div className="field">
            <label>Password</label>
            <input
              type="password"
              autoComplete="current-password"
              value={form.password}
              onChange={(e) => setForm((s) => ({ ...s, password: e.target.value }))}
              required
            />
          </div>
          <div className="actions">
            <button className="btn" type="submit" disabled={loading} style={{ width: "100%" }}>
              {loading ? "Masuk…" : "Masuk"}
            </button>
            <button
              type="button"
              className="btn secondary"
              style={{ width: "100%" }}
              onClick={() => navigate("/")}
            >
              Batal
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
