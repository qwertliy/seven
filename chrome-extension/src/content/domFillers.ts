import type { FillFieldResult } from "../types/chromePlugin";
import type { RegionValue } from "../types/chromePlugin";
import regionTree from "china-division/dist/pca-code.json";
import { sendRuntimeMessage } from "./runtimeMessage";

type FieldStatus = FillFieldResult["status"];
type RegionNode = { code: string; name: string; children?: RegionNode[] };

const regionNameMap = new Map<string, string>();

function collectRegionNames(nodes: RegionNode[]) {
  nodes.forEach((node) => {
    regionNameMap.set(String(node.code), node.name);
    if (node.children?.length) {
      collectRegionNames(node.children);
    }
  });
}

collectRegionNames(regionTree as RegionNode[]);

export function result(field: string, label: string, status: FieldStatus, reason?: string): FillFieldResult {
  return { field, label, status, reason };
}

function visible(element: Element) {
  const rect = element.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
}

function cleanText(value?: string | null) {
  return (value || "").replace(/\s+/g, "").trim();
}

function visibleElements<T extends Element>(selector: string) {
  return Array.from(document.querySelectorAll<T>(selector)).filter(visible);
}

function sleep(ms: number) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function clickElement(element: HTMLElement) {
  element.scrollIntoView({ block: "center", inline: "center" });
  element.focus?.();
  element.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, view: window }));
  element.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, cancelable: true, view: window }));
  element.click();
}

export function findInputByPlaceholder(placeholder: string, index = 0) {
  const nodes = Array.from(document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>(
    `input[placeholder="${placeholder}"], textarea[placeholder="${placeholder}"]`,
  )).filter(visible);
  return nodes[index] || null;
}

/** Wait for a visible Element UI input rendered by placeholder text. */
export async function waitForInputByPlaceholder(placeholder: string, index = 0, timeoutMs = 1800) {
  const startedAt = Date.now();
  while (Date.now() - startedAt <= timeoutMs) {
    const input = findInputByPlaceholder(placeholder, index);
    if (input) {
      return input;
    }
    await sleep(80);
  }
  return null;
}

function setNativeValue(element: HTMLInputElement | HTMLTextAreaElement, value: string) {
  const prototype = element instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
  descriptor?.set?.call(element, value);
}

function dispatchFieldEvents(element: HTMLInputElement | HTMLTextAreaElement) {
  element.dispatchEvent(new Event("input", { bubbles: true }));
  element.dispatchEvent(new Event("change", { bubbles: true }));
  element.dispatchEvent(new Event("blur", { bubbles: true }));
}

function syncElementUiComponentValue(element: HTMLElement, value: string) {
  let synced = false;
  let current: HTMLElement | null = element;
  while (current) {
    const vue = (current as { __vue__?: { $emit?: (event: string, value: string) => void } }).__vue__;
    if (vue?.$emit) {
      vue.$emit("input", value);
      vue.$emit("change", value);
      synced = true;
    }
    current = current.parentElement;
  }
  return synced;
}

async function syncElementUiDateValueInPage(placeholder: string, index: number, value: string) {
  const mainWorldResult = await sendRuntimeMessage<{ ok?: boolean }>({
    type: "SYNC_ELEMENT_UI_DATE",
    payload: { placeholder, index, value },
  });
  return Boolean(mainWorldResult?.ok);
}

export function fillTextByPlaceholder(field: string, label: string, placeholder: string, value?: string | number | null, index = 0) {
  const element = findInputByPlaceholder(placeholder, index);
  if (!value && value !== 0) {
    return result(field, label, "SKIPPED", "系统资料为空");
  }
  if (!element) {
    return result(field, label, "FAILED", "未找到页面字段");
  }
  if (element.disabled || element.readOnly) {
    return result(field, label, "SKIPPED", "页面字段不可编辑");
  }
  setNativeValue(element, String(value));
  dispatchFieldEvents(element);
  return result(field, label, "SUCCESS");
}

function visibleDatePickerPanel() {
  return visibleElements<HTMLElement>(".el-picker-panel.el-date-picker").at(-1) || null;
}

function readDatePickerHeader(panel: HTMLElement) {
  const labels = Array.from(panel.querySelectorAll<HTMLElement>(".el-date-picker__header-label")).map((item) => cleanText(item.textContent));
  const year = Number(labels[0]?.replace(/\D/g, ""));
  const month = Number(labels[1]?.replace(/\D/g, ""));
  return { year, month };
}

async function alignDatePickerMonth(panel: HTMLElement, year: number, month: number) {
  for (let i = 0; i < 180; i += 1) {
    const current = readDatePickerHeader(panel);
    if (current.year === year && current.month === month) {
      return true;
    }
    const currentIndex = current.year * 12 + current.month;
    const targetIndex = year * 12 + month;
    const selector = targetIndex > currentIndex
      ? ".el-date-picker__next-btn.el-icon-arrow-right"
      : ".el-date-picker__prev-btn.el-icon-arrow-left";
    const button = panel.querySelector<HTMLElement>(selector);
    if (!button) {
      return false;
    }
    clickElement(button);
    await sleep(60);
  }
  return false;
}

export async function fillDatePickerByPlaceholder(field: string, label: string, placeholder: string, value?: string | null) {
  if (!value) {
    return result(field, label, "SKIPPED", "系统资料为空");
  }
  const dateText = value.slice(0, 10);
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateText);
  if (!match) {
    return result(field, label, "FAILED", `日期格式不正确：${value}`);
  }
  const element = findInputByPlaceholder(placeholder);
  if (!element) {
    return result(field, label, "FAILED", "未找到页面字段");
  }
  if (element.disabled) {
    return result(field, label, "SKIPPED", "页面字段不可编辑");
  }
  setNativeValue(element, dateText);
  const pageSynced = await syncElementUiDateValueInPage(placeholder, 0, dateText);
  const componentSynced = syncElementUiComponentValue(element, dateText);
  dispatchFieldEvents(element);
  await sleep(120);
  if (pageSynced || componentSynced || element.value === dateText) {
    return result(field, label, "SUCCESS");
  }
  clickElement(element);
  await sleep(180);
  const panel = visibleDatePickerPanel();
  if (!panel) {
    return result(field, label, "FAILED", "未打开日期选择面板");
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const aligned = await alignDatePickerMonth(panel, year, month);
  if (!aligned) {
    return result(field, label, `FAILED`, `无法切换到日期：${dateText}`);
  }
  const cells = Array.from(panel.querySelectorAll<HTMLElement>(".el-date-table td"))
    .filter(visible)
    .filter((item) => !item.classList.contains("prev-month") && !item.classList.contains("next-month") && !item.classList.contains("disabled"));
  const target = cells.find((item) => cleanText(item.textContent) === String(day));
  if (!target) {
    return result(field, label, "FAILED", `未找到可选日期：${dateText}`);
  }
  clickElement(target);
  await sleep(120);
  return result(field, label, "SUCCESS");
}

export function clickRadioByText(field: string, label: string, value?: string | null) {
  if (!value) {
    return result(field, label, "SKIPPED", "系统资料为空");
  }
  const radios = Array.from(document.querySelectorAll<HTMLElement>("label.el-radio")).filter(visible);
  const target = radios.find((item) => item.textContent?.replace(/\s+/g, "").includes(value.replace(/\s+/g, "")));
  if (!target) {
    return result(field, label, "FAILED", `未找到选项：${value}`);
  }
  clickElement(target);
  return result(field, label, "SUCCESS");
}

export async function selectElementUiOption(field: string, label: string, placeholder: string, value?: string | null, index = 0) {
  if (!value) {
    return result(field, label, "SKIPPED", "系统资料为空");
  }
  const input = await waitForInputByPlaceholder(placeholder, index);
  if (!input) {
    return result(field, label, "FAILED", "未找到页面字段");
  }
  if (input.disabled) {
    return result(field, label, "SKIPPED", "页面字段不可编辑");
  }
  clickElement(input);
  await sleep(160);
  let target: HTMLElement | undefined;
  const startedAt = Date.now();
  while (Date.now() - startedAt <= 2200) {
    const options = visibleElements<HTMLElement>(".el-select-dropdown__item, .el-cascader-node, .el-picker-panel [role='button']");
    target = options.find((item) => cleanText(item.textContent) === cleanText(value));
    if (target) {
      break;
    }
    await sleep(100);
  }
  if (!target) {
    return result(field, label, "FAILED", `未找到选项：${value}`);
  }
  clickElement(target);
  await sleep(260);
  return result(field, label, "SUCCESS");
}

function isRegionCode(value: string) {
  return /^\d{2,12}$/.test(value);
}

const DIRECT_MUNICIPALITIES = new Set(["北京市", "天津市", "上海市", "重庆市"]);

function regionPath(value?: RegionValue) {
  if (!value) {
    return [];
  }
  let { province, city, district } = value as { province?: string; city?: string; district?: string };
  // 直辖市的 city 字段存的是行政区划分类（如"县"、"市辖区"），页面级联第二级实为省名重复
  if (province && DIRECT_MUNICIPALITIES.has(province.trim()) && city && city.trim() !== province.trim()) {
    city = province;
  }
  const names = [province, city, district].map((item) => String(item || "").trim()).filter(Boolean);
  if (names.length && !names.every(isRegionCode)) {
    return names;
  }
  const codes = Array.isArray(value.codes) && value.codes.length ? value.codes : names;
  return codes.map((code) => regionNameMap.get(String(code)) || String(code)).filter(Boolean);
}

function visibleCascaderDropdown() {
  return visibleElements<HTMLElement>(".el-cascader__dropdown").at(-1) || null;
}

function cascaderColumns(dropdown: HTMLElement) {
  return Array.from(dropdown.querySelectorAll<HTMLElement>(".el-cascader-menu")).filter(visible);
}

function cascaderNodesInColumn(dropdown: HTMLElement, columnIndex: number) {
  const column = cascaderColumns(dropdown)[columnIndex];
  if (!column) {
    return [];
  }
  return Array.from(column.querySelectorAll<HTMLElement>(".el-cascader-node"))
    .filter(visible)
    .filter((item) => !item.classList.contains("is-disabled"));
}

function cascaderNodeText(node: HTMLElement) {
  return cleanText(node.querySelector(".el-cascader-node__label")?.textContent || node.textContent);
}

function cascaderNodeLoading(node: HTMLElement) {
  return Boolean(node.querySelector(".el-icon-loading, .is-loading"));
}

async function waitForCascaderDropdown(timeoutMs = 2200) {
  const startedAt = Date.now();
  while (Date.now() - startedAt <= timeoutMs) {
    const dropdown = visibleCascaderDropdown();
    if (dropdown) {
      return dropdown;
    }
    await sleep(80);
  }
  return null;
}

async function waitForCascaderNode(dropdown: HTMLElement, columnIndex: number, text: string, timeoutMs = 5200) {
  const startedAt = Date.now();
  while (Date.now() - startedAt <= timeoutMs) {
    const nodes = cascaderNodesInColumn(dropdown, columnIndex);
    const target = nodes.find((item) => cascaderNodeText(item) === cleanText(text));
    if (target && !cascaderNodeLoading(target)) {
      return target;
    }
    await sleep(120);
  }
  return null;
}

async function waitForCascaderColumnReady(dropdown: HTMLElement, columnIndex: number, timeoutMs = 5200) {
  const startedAt = Date.now();
  while (Date.now() - startedAt <= timeoutMs) {
    const nodes = cascaderNodesInColumn(dropdown, columnIndex);
    const hasReadyNode = nodes.some((node) => !cascaderNodeLoading(node));
    if (hasReadyNode) {
      return true;
    }
    await sleep(120);
  }
  return false;
}

export async function selectCascaderByPlaceholder(field: string, label: string, placeholder: string, value?: RegionValue, index = 0) {
  const path = regionPath(value);
  if (!path.length) {
    return result(field, label, "SKIPPED", "系统资料为空");
  }
  const input = findInputByPlaceholder(placeholder, index);
  if (!input) {
    return result(field, label, "FAILED", "未找到页面字段");
  }
  if (input.disabled) {
    return result(field, label, "SKIPPED", "页面字段不可编辑");
  }
  clickElement(input);
  const dropdown = await waitForCascaderDropdown();
  if (!dropdown) {
    return result(field, label, "FAILED", "未打开省市区选择器");
  }
  for (let pathIndex = 0, columnIndex = 0; pathIndex < path.length; pathIndex += 1, columnIndex += 1) {
    const part = path[pathIndex];
    const target = await waitForCascaderNode(dropdown, columnIndex, part);
    if (!target) {
      const shouldSkipVirtualCity =
        pathIndex === 1 && (cleanText(part) === cleanText(path[0]) || cleanText(part) === "市辖区");
      if (shouldSkipVirtualCity) {
        columnIndex -= 1;
        await waitForCascaderColumnReady(dropdown, columnIndex + 1);
        continue;
      }
      return result(field, label, "FAILED", `未找到省市区选项：${part}`);
    }
    clickElement(target);
    await sleep(180);
    if (pathIndex < path.length - 1) {
      await waitForCascaderColumnReady(dropdown, columnIndex + 1);
    }
  }
  dispatchFieldEvents(input);
  return result(field, label, "SUCCESS");
}

export function pageHasSignupForm() {
  return Boolean(
    findInputByPlaceholder("请输入考生姓名") &&
      findInputByPlaceholder("请输入身份证号码") &&
      findInputByPlaceholder("请输入手机号码"),
  );
}

export function pageHasLoginForm() {
  return Boolean(
    findInputByPlaceholder("请输入身份证号码") ||
      findInputByPlaceholder("请输入证件号码") ||
      document.querySelector("input[type='password']"),
  );
}
