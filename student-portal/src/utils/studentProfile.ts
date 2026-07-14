import { formatRegion } from "@/utils/region";

export function maskPhoneNumber(phone?: string | null) {
  const value = String(phone || "").trim();
  if (value.length < 7) return value;
  return `${value.slice(0, 3)}****${value.slice(-4)}`;
}

export function displayGenderText(gender?: string | null) {
  if (gender === "1" || gender === "男") return "男";
  if (gender === "2" || gender === "女") return "女";
  return "未设置";
}

export function displayRegionText(region?: unknown) {
  return formatRegion(region) || "未设置";
}

export function displayEmailText(email?: string | null) {
  const value = String(email || "").trim();
  return value ? value : "未绑定";
}
