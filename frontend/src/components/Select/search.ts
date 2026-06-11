import { Children, isValidElement, type ReactNode } from "react";
import type {
  BaseOptionType,
  DefaultOptionType,
} from "@rc-component/select/lib/Select";
import { pinyin } from "pinyin-pro";

type SearchOption = (BaseOptionType | DefaultOptionType) & {
  label?: ReactNode;
  value?: unknown;
  options?: SearchOption[];
  searchText?: string;
};

const SEARCH_NORMALIZE_PATTERN = /[^\p{Script=Han}\p{Letter}\p{Number}]+/gu;

/**
 * 将输入内容归一化，便于统一做中文、拼音和首字母匹配。
 */
export function normalizeSearchValue(value: string) {
  return value
    .normalize("NFKC")
    .toLowerCase()
    .replace(SEARCH_NORMALIZE_PATTERN, "");
}

/**
 * 尽量从 ReactNode 中提取可用于搜索的纯文本。
 */
export function extractNodeText(node: ReactNode): string {
  if (typeof node === "string" || typeof node === "number") {
    return String(node);
  }

  if (Array.isArray(node)) {
    return node.map((item) => extractNodeText(item)).join(" ");
  }

  if (isValidElement(node)) {
    const elementProps =
      typeof node.props === "object" && node.props !== null
        ? (node.props as { children?: ReactNode })
        : {};
    return extractNodeText(elementProps.children);
  }

  return Children.toArray(node)
    .map((item) => extractNodeText(item))
    .join(" ");
}

/**
 * 基于选项文本构建搜索索引，支持中文原文、拼音全拼和首字母匹配。
 */
export function buildSearchText(label: ReactNode, value?: unknown) {
  const rawLabel = extractNodeText(label).trim();
  const rawValue =
    typeof value === "string" || typeof value === "number"
      ? String(value)
      : "";

  const tokens = new Set<string>();

  for (const rawText of [rawLabel, rawValue]) {
    if (!rawText) continue;
    const normalizedText = normalizeSearchValue(rawText);
    if (normalizedText) {
      tokens.add(normalizedText);
    }
  }

  if (rawLabel) {
    try {
      const fullPinyin = pinyin(rawLabel, {
        toneType: "none",
        type: "array",
        nonZh: "consecutive",
        v: true,
      }).join("");
      const firstLetters = pinyin(rawLabel, {
        toneType: "none",
        pattern: "first",
        type: "array",
        nonZh: "consecutive",
        v: true,
      }).join("");

      for (const rawText of [fullPinyin, firstLetters]) {
        const normalizedText = normalizeSearchValue(rawText);
        if (normalizedText) {
          tokens.add(normalizedText);
        }
      }
    } catch {
      // 拼音转换异常时退化为原文匹配，避免影响基本选择功能。
    }
  }

  return Array.from(tokens).join(" ");
}

/**
 * 递归为 Select 的 options 附加搜索索引。
 */
export function buildSearchableOptions(options?: SearchOption[]) {
  if (!options?.length) return options;

  return options.map((option) => {
    if (Array.isArray(option.options) && option.options.length > 0) {
      return {
        ...option,
        options: buildSearchableOptions(option.options),
      };
    }

    if (typeof option.searchText === "string" && option.searchText.trim()) {
      return option;
    }

    return {
      ...option,
      searchText: buildSearchText(option.label, option.value),
    };
  });
}
