import { useEffect, useState } from "react";
import { http } from "../api/http";
import { isIT } from "../lib/isIT";
import { useAuthStore } from "../store/authStore";

const PRESETS = [
  {
    id: "inherit",
    label: "Ikuti .env",
    baseUrl: "",
    models: [],
    hint: "Chat memakai LLM_* di .env.",
  },
  {
    id: "openrouter",
    label: "OpenRouter",
    baseUrl: "https://openrouter.ai/api/v1",
    models: ["deepseek/deepseek-v3.2", "openai/gpt-4.1-mini", "qwen/qwen3-32b", "qwen/qwen-plus"],
    hint: "Pakai id vendor/nama. Key Alibaba tidak berlaku di sini.",
  },
  {
    id: "alibaba",
    label: "Alibaba (Tiongkok)",
    baseUrl: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    models: ["qwen-plus", "qwen-turbo", "qwen-max", "qwen-flash", "qwen3-max"],
    hint: "Model Qwen. Slug OpenRouter tidak dikenali.",
  },
  {
    id: "alibaba-intl",
    label: "Alibaba (Internasional)",
    baseUrl: "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
    models: ["qwen-plus", "qwen-turbo", "qwen-max", "qwen-flash", "qwen3-max"],
    hint: "Untuk API key region internasional.",
  },
  {
    id: "custom",
    label: "Endpoint lain",
    baseUrl: "",
    models: [],
    hint: "POST /chat/completions dengan tool calling.",
  },
];

function presetById(id) {
  return PRESETS.find((item) => item.id === id) || PRESETS[0];
}

function providerFromUrl(url) {
  const value = String(url || "");
  if (value.includes("dashscope-intl.aliyuncs.com")) return "alibaba-intl";
  if (value.includes("dashscope.aliyuncs.com")) return "alibaba";
  if (value.includes("openrouter.ai")) return "openrouter";
  if (!value) return "inherit";
  return "custom";
}

export default function PengaturanAgentPage() {
  const user = useAuthStore((s) => s.user);
  const canEdit = isIT(user);
  const [provider, setProvider] = useState("inherit");
  const [baseUrl, setBaseUrl] = useState("");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [hasApiKey, setHasApiKey] = useState(false);
  const [clearApiKey, setClearApiKey] = useState(false);
  const [live, setLive] = useState(null);
  const [error, setError] = useState("");
  const [ok, setOk] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [deps, setDeps] = useState(null);
  const [depsError, setDepsError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await http("/api/v1/agent/admin/tenant");
      const data = res?.data || {};
      const nextUrl = data.llm?.baseUrl || "";
      const nextModel = data.llm?.model || "";
      setBaseUrl(nextUrl);
      setModel(nextModel);
      setApiKey("");
      setHasApiKey(Boolean(data.llm?.hasApiKey));
      setClearApiKey(false);
      setProvider(!nextUrl && !nextModel ? "inherit" : providerFromUrl(nextUrl));
      setLive(data.effectiveModes?.pas || data.effective || null);
      try {
        const depsRes = await http("/api/v1/agent/admin/deps");
        setDeps(depsRes?.data || null);
        setDepsError("");
      } catch (depsErr) {
        setDeps(null);
        setDepsError(depsErr.message || "Status tool tidak terbaca");
      }
    } catch (err) {
      setError(err.message || "Gagal memuat pengaturan agent");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (canEdit) load();
    else setLoading(false);
  }, [canEdit]);

  const applyProvider = (id) => {
    const preset = presetById(id);
    setProvider(id);
    if (id === "inherit") {
      setBaseUrl("");
      setModel("");
      return;
    }
    if (id !== "custom") setBaseUrl(preset.baseUrl);
    if (preset.models.length && !preset.models.includes(model)) setModel(preset.models[0]);
  };

  const save = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    setOk("");
    const llm = { baseUrl: baseUrl.trim(), model: model.trim() };
    if (clearApiKey) llm.apiKey = "";
    else if (apiKey.trim()) llm.apiKey = apiKey.trim();
    try {
      await http("/api/v1/agent/admin/tenant", { method: "PUT", body: { llm } });
      setOk("Model tersimpan. Chat berikutnya memakai nilai ini.");
      await load();
    } catch (err) {
      setError(err.message || "Gagal menyimpan");
    } finally {
      setSaving(false);
    }
  };

  if (!canEdit) {
    return (
      <div className="mx-auto max-w-3xl px-1">
        <h1 className="text-xl font-semibold tracking-tight">Pengaturan agent</h1>
        <p className="mt-1 text-sm text-ink-soft">Hanya IT yang boleh mengubah model copilot.</p>
      </div>
    );
  }

  const preset = presetById(provider);

  return (
    <div className="mx-auto max-w-3xl px-1 pb-16">
      <header className="mb-6">
        <h1 className="text-xl font-semibold tracking-tight">Pengaturan agent</h1>
        <p className="mt-1 text-sm text-ink-soft">
          Model copilot staf. Kosong berarti ikut .env. Daftar key CSIOPEN_ dan SOAP ada di konsol
          developer MIDCSI, bukan di CSI BOT.
        </p>
      </header>

      {error && <p className="mb-3 text-sm text-accent">{error}</p>}
      {ok && <p className="mb-3 text-sm text-leaf-deep">{ok}</p>}

      {loading ? (
        <p className="text-sm text-ink-soft">Memuat…</p>
      ) : (
        <form onSubmit={save} className="grid max-w-xl gap-4">
          <p className="rounded-xl border border-leaf/15 bg-white px-3 py-2.5 text-sm">
            {live?.ok === false ? (
              <span className="text-accent">{live.message || "Model belum siap"}</span>
            ) : (
              <>
                Dipakai sekarang: <span className="font-medium">{live?.model || "—"}</span>
                <span className="text-ink-soft"> · {live?.hasApiKey ? "key ada" : "tanpa key"}</span>
              </>
            )}
          </p>

          <label className="grid gap-1 text-sm">
            Penyedia
            <select className="hub-input" value={provider} onChange={(event) => applyProvider(event.target.value)}>
              {PRESETS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
            <span className="text-xs text-ink-soft">{preset.hint}</span>
          </label>

          {provider !== "inherit" && (
            <>
              <label className="grid gap-1 text-sm">
                Base URL
                <input
                  className="hub-input"
                  value={baseUrl}
                  onChange={(event) => {
                    const next = event.target.value;
                    setBaseUrl(next);
                    if (provider !== "custom") setProvider(providerFromUrl(next));
                  }}
                  spellCheck={false}
                />
              </label>
              <label className="grid gap-1 text-sm">
                Model
                {preset.models.length ? (
                  <select className="hub-input" value={preset.models.includes(model) ? model : ""} onChange={(event) => setModel(event.target.value)}>
                    {!preset.models.includes(model) && <option value={model}>{model || "Pilih model"}</option>}
                    {preset.models.map((item) => (
                      <option key={item} value={item}>
                        {item}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input className="hub-input" value={model} onChange={(event) => setModel(event.target.value)} placeholder="qwen-plus" />
                )}
              </label>
            </>
          )}

          <label className="grid gap-1 text-sm">
            {hasApiKey ? "API key (tersimpan)" : "API key"}
            <input
              className="hub-input"
              type="password"
              value={apiKey}
              autoComplete="off"
              disabled={clearApiKey}
              placeholder={hasApiKey ? "Kosongkan untuk mempertahankan" : "Kosong = LLM_API_KEY"}
              onChange={(event) => {
                setApiKey(event.target.value);
                setClearApiKey(false);
              }}
            />
            {hasApiKey && (
              <span className="flex items-center gap-2 text-ink-soft">
                <input
                  className="h-4 w-4"
                  type="checkbox"
                  checked={clearApiKey}
                  onChange={(event) => {
                    setClearApiKey(event.target.checked);
                    if (event.target.checked) setApiKey("");
                  }}
                />
                Hapus key, pakai .env
              </span>
            )}
          </label>

          <div className="flex gap-2">
            <button className="hub-btn" type="submit" disabled={saving}>
              {saving ? "Menyimpan" : "Simpan"}
            </button>
          </div>
        </form>
      )}

      <section className="mt-10">
        <h2 className="text-base font-semibold tracking-tight">Status tool</h2>
        <p className="mt-1 text-sm text-ink-soft">
          Probe tool HTTP aplikasi terdaftar + Qdrant dari CSI BOT. Bukan daftar key CSIOPEN_. Cache ~30 detik.
        </p>
        {depsError && <p className="mt-2 text-sm text-accent">{depsError}</p>}
        {deps && (
          <div className="mt-3 overflow-x-auto rounded-xl border border-leaf/15 bg-white text-sm">
            <table className="min-w-full text-left">
              <thead>
                <tr className="border-b border-leaf/10 text-ink-soft">
                  <th className="px-3 py-2 font-medium">Target</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Keterangan</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-leaf/10">
                  <td className="px-3 py-2">qdrant</td>
                  <td className="px-3 py-2">{deps.qdrant?.status || "—"}</td>
                  <td className="px-3 py-2 text-ink-soft">{deps.qdrant?.detail || ""}</td>
                </tr>
                <tr className="border-b border-leaf/10">
                  <td className="px-3 py-2">llm</td>
                  <td className="px-3 py-2">{deps.llm?.status || "—"}</td>
                  <td className="px-3 py-2 text-ink-soft">{deps.llm?.detail || deps.llm?.http || ""}</td>
                </tr>
                {(deps.apps || []).map((app) => (
                  <tr key={app.id} className="border-b border-leaf/10 last:border-0">
                    <td className="px-3 py-2">{app.title || app.id}</td>
                    <td className="px-3 py-2">{app.status}</td>
                    <td className="px-3 py-2 text-ink-soft">
                      {app.enabled ? app.kind : "enabled: false"}
                      {app.http ? ` · HTTP ${app.http}` : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
