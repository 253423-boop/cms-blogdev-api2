export function formatSpanishDate(isoDateStr) {
  if (!isoDateStr) return "";
  try {
    const date = new Date(isoDateStr);
    if (isNaN(date.getTime())) return String(isoDateStr);
    const months = [
      "enero", "febrero", "marzo", "abril", "mayo", "junio",
      "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"
    ];
    // Use UTC date parts to be deterministic across build timezones
    const day = date.getUTCDate();
    const month = months[date.getUTCMonth()];
    const year = date.getUTCFullYear();
    return `${day} de ${month} de ${year}`;
  } catch {
    return String(isoDateStr);
  }
}

export function getExcerptFromHtml(html, maxLength = 210) {
  if (!html) return "";
  const text = html.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim();
  if (text.length <= maxLength) return text;
  return text.slice(0, maxLength).trim() + "...";
}
