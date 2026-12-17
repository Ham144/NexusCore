import { API_BASE } from "../api/http";

function token() {
  return localStorage.getItem("hub_token") || "";
}

function filenameFrom(header, fallback) {
  const match = String(header || "").match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
  return (match?.[1] || fallback).trim() || fallback;
}

export async function downloadStaffFile(path, { method = "POST", body, fallbackName }) {
  const headers = {};
  const auth = token();
  if (auth) headers.Authorization = `Bearer ${auth}`;
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  if (!isForm && body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    credentials: "include",
    headers,
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  });
  const type = String(res.headers.get("content-type") || "");
  if (!res.ok) {
    const data = type.includes("json") ? await res.json().catch(() => ({})) : {};
    throw new Error(data.message || `HTTP ${res.status}`);
  }
  if (type.includes("application/json")) {
    return { json: await res.json() };
  }
  const blob = await res.blob();
  const name = filenameFrom(res.headers.get("content-disposition"), fallbackName || "unduhan");
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return { blob, name, size: blob.size };
}
