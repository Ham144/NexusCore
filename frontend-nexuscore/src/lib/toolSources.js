export function sourceApp(apps, id) {
  if (!id) return null;
  const hit = (apps || []).find((app) => app.id === id);
  if (hit) return hit;
  return { id, title: id, url: "", iconUrl: null };
}

export function sourceLine(row, apps = []) {
  const app = sourceApp(apps, row?.appId);
  if (row?.name === "search_knowledge") {
    if (row.scope === "exact" && !row.appId) return "Knowledge Base · lintas ruang";
    if (!row.appId) return "Knowledge Base · ruang belum dipilih";
    return `Knowledge Base · ${app?.title || row.appId}`;
  }
  return app?.title || row?.appId || "CSI BOT";
}
