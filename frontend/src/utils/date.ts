/**
 * Format one datetime string with unified zh-CN display rules.
 */
export function formatDateTime(value?: string | null) {
  if (!value) {
    return "-";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value.replace("T", " ").replace("Z", "");
  }
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(parsed);
}

/**
 * Format one datetime string as yyyy-mm-dd HH:mm:ss.
 */
export function formatDateTimeSecond(value?: string | null, emptyText = "-") {
  if (!value) {
    return emptyText;
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    const normalized = value.replace("T", " ").replace("Z", "");
    return normalized.length >= 19 ? normalized.slice(0, 19) : normalized;
  }
  const pad = (item: number) => String(item).padStart(2, "0");
  return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())} ${pad(parsed.getHours())}:${pad(parsed.getMinutes())}:${pad(parsed.getSeconds())}`;
}

/**
 * Format one date or datetime string as yyyy/mm/dd with unified zh-CN rules.
 */
export function formatDate(value?: string | null) {
  if (!value) {
    return "-";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value.replace("T", " ").replace("Z", "").slice(0, 10);
  }
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(parsed);
}

/**
 * Format one date or datetime string as HH:mm with unified zh-CN rules.
 */
export function formatTime(value?: string | null) {
  if (!value) {
    return "-";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    const normalized = value.replace("T", " ").replace("Z", "");
    return normalized.length >= 16 ? normalized.slice(11, 16) : normalized;
  }
  return new Intl.DateTimeFormat("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(parsed);
}

/**
 * Format one date or datetime string as yyyy-mm-dd for fixed print templates.
 */
export function formatPrintDate(value?: string | null) {
  if (!value) {
    return "";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value.replace("T", " ").replace("Z", "").slice(0, 10);
  }
  const pad = (item: number) => String(item).padStart(2, "0");
  return `${parsed.getFullYear()}-${pad(parsed.getMonth() + 1)}-${pad(parsed.getDate())}`;
}

/**
 * Format one date or datetime string as HH:mm for fixed print templates.
 */
export function formatPrintTime(value?: string | null) {
  if (!value) {
    return "";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    const normalized = value.replace("T", " ").replace("Z", "");
    return normalized.length >= 16 ? normalized.slice(11, 16) : normalized;
  }
  const pad = (item: number) => String(item).padStart(2, "0");
  return `${pad(parsed.getHours())}:${pad(parsed.getMinutes())}`;
}

/**
 * Format one datetime string as yyyy-mm-dd HH:mm for fixed print templates.
 */
export function formatPrintDateTimeMinute(value?: string | null) {
  if (!value) {
    return "";
  }
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    const normalized = value.replace("T", " ").replace("Z", "");
    return `${normalized.slice(0, 10)}${normalized.length >= 16 ? ` ${normalized.slice(11, 16)}` : ""}`;
  }
  return `${formatPrintDate(value)} ${formatPrintTime(value)}`;
}
