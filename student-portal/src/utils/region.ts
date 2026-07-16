import regionTree from "china-division/dist/pca-code.json";

export type RegionCodePath = string[];

type RegionNode = {
  code: string;
  name: string;
  children?: RegionNode[];
};

export type RegionOption = {
  label: string;
  value: string;
  children?: RegionOption[];
};

export type RegionPayload = {
  codes: string[];
  province: string;
  city: string;
  district: string;
  detail: string;
};

const regionNameMap = new Map<string, string>();

function buildOptions(nodes: RegionNode[]): RegionOption[] {
  return nodes.map((node) => {
    regionNameMap.set(String(node.code), node.name);
    return {
      label: node.name,
      value: String(node.code),
      children: node.children?.length ? buildOptions(node.children) : undefined,
    };
  });
}

export const regionOptions = buildOptions(regionTree as RegionNode[]);

function findByName(options: RegionOption[] | undefined, name?: unknown) {
  const text = String(name || "").trim();
  if (!text || !options?.length) return null;
  return options.find((item) => item.label === text) || null;
}

function normalizeNamedRegionCodes(record: Record<string, unknown>): RegionCodePath {
  const province = findByName(regionOptions, record.province);
  const city = findByName(province?.children, record.city);
  const district = findByName(city?.children, record.district);
  return [province?.value, city?.value, district?.value].filter((item): item is string => Boolean(item));
}

/** Normalize persisted region data into a cascader code path. */
export function normalizeRegionCodes(value?: unknown): RegionCodePath {
  if (!value) return [];
  if (Array.isArray(value)) return value.map(String).filter(Boolean);
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    if (Array.isArray(record.codes)) return normalizeRegionCodes(record.codes);
    if (Array.isArray(record.value)) return normalizeRegionCodes(record.value);
    return normalizeNamedRegionCodes(record);
  }
  return [];
}

/** Convert a code path into a Chinese region payload. */
export function buildRegionPayload(codes: RegionCodePath): RegionPayload {
  const parts = codes.map((code) => regionNameMap.get(String(code)) || "").filter(Boolean);
  return {
    codes,
    province: parts[0] || "",
    city: parts[1] || "",
    district: parts[2] || "",
    detail: parts.join(" / "),
  };
}

/** Format persisted region data for compact mobile display. */
export function formatRegion(value?: unknown): string {
  if (!value) return "";
  if (typeof value === "string") return value;
  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    const namedParts = [record.province, record.city, record.district].filter(Boolean).map(String);
    if (namedParts.length) return namedParts.join(" / ");
    if (typeof record.detail === "string") return record.detail;
    const codes = normalizeRegionCodes(record);
    if (codes.length) return buildRegionPayload(codes).detail;
  }
  return "";
}
