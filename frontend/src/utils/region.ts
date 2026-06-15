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

function normalizeRegionCode(code: string) {
  const trimmed = code.trim();
  if (!/^\d+$/.test(trimmed) || regionNameMap.has(trimmed)) {
    return trimmed;
  }
  if (trimmed.length === 6 && trimmed.endsWith("0000")) {
    return trimmed.slice(0, 2);
  }
  if (trimmed.length === 6 && trimmed.endsWith("00")) {
    return trimmed.slice(0, 4);
  }
  return trimmed;
}

/**
 * 统一把接口、旧数据或表单里的地区值整理成地区码路径。
 */
export function normalizeRegionCodes(value?: unknown): RegionCodePath | undefined {
  if (value === null || typeof value === "undefined") {
    return undefined;
  }

  if (Array.isArray(value)) {
    const codes = value
      .map((item) => normalizeRegionCode(String(item)))
      .filter(Boolean);
    return codes.length ? codes : undefined;
  }

  if (typeof value === "string") {
    const trimmed = value.trim();
    if (!trimmed) {
      return undefined;
    }
    if (trimmed.startsWith("[")) {
      try {
        const parsed = JSON.parse(trimmed);
        if (Array.isArray(parsed)) {
          return normalizeRegionCodes(parsed);
        }
      } catch {
        return [trimmed];
      }
    }
    return [trimmed];
  }

  if (typeof value === "object") {
    const record = value as Record<string, unknown>;
    if (Array.isArray(record.codes)) {
      return normalizeRegionCodes(record.codes);
    }
    if (Array.isArray(record.value)) {
      return normalizeRegionCodes(record.value);
    }
  }

  return [String(value)];
}

/**
 * 将地区码路径格式化为前端可展示的中文地区名称。
 */
export function formatRegion(value?: unknown): string {
  const codes = normalizeRegionCodes(value);
  if (!codes?.length) {
    return "-";
  }
  return codes.map((code) => regionNameMap.get(code) ?? code).join(" ");
}

/**
 * 将地区码路径格式化为中文地区名称数组。
 */
export function formatRegionParts(value?: unknown): string[] {
  const codes = normalizeRegionCodes(value);
  if (!codes?.length) {
    return [];
  }
  const names = codes.map((code) => regionNameMap.get(code) ?? code);
  if (names.length >= 2 && names[1] === "市辖区") {
    names[1] = names[0];
  }
  return names;
}
