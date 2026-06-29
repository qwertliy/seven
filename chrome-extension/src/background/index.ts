import { startExtensionDevReload } from "../dev/extensionReload";

startExtensionDevReload();

chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => undefined);
});

chrome.action.onClicked.addListener((tab) => {
  if (tab.windowId !== undefined) {
    chrome.sidePanel.open({ windowId: tab.windowId }).catch(() => undefined);
  }
});

type DateSyncPayload = {
  placeholder: string;
  index?: number;
  value: string;
};

type DownloadPhotoPayload = {
  url: string;
};

type ScopedFileInjectionPayload = {
  dataUrl: string;
  mimeType: string;
  fileName: string;
  labels: string[];
};

async function downloadPhotoAsDataUrl(payload: DownloadPhotoPayload) {
  if (!payload.url) {
    return { ok: false, reason: "照片地址为空" };
  }
  try {
    const response = await fetch(payload.url);
    if (!response.ok) {
      return { ok: false, reason: `下载照片失败：HTTP ${response.status}` };
    }
    const blob = await response.blob();
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(new Error("读取照片文件失败"));
      reader.readAsDataURL(blob);
    });
    return { ok: true, dataUrl, mimeType: blob.type || "image/jpeg" };
  } catch (error) {
    return { ok: false, reason: error instanceof Error ? error.message : "下载照片失败" };
  }
}

function syncElementUiDateInMainWorld(payload: DateSyncPayload) {
  type VueLike = {
    [key: string]: unknown;
    $set?: (target: object, key: string, value: string) => void;
    $forceUpdate?: () => void;
  };

  function visible(element: Element) {
    const rect = element.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }
  function setNativeValue(element: HTMLInputElement, value: string) {
    const descriptor = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
    if (descriptor?.set) {
      descriptor.set.call(element, value);
    } else {
      element.value = value;
    }
  }
  function dispatchFieldEvents(element: HTMLInputElement) {
    element.dispatchEvent(new Event("input", { bubbles: true }));
    element.dispatchEvent(new Event("change", { bubbles: true }));
    element.dispatchEvent(new Event("blur", { bubbles: true }));
  }
  function setByPath(root: unknown, path: string, value: string, vm?: { $set?: (target: object, key: string, value: string) => void }) {
    if (!root || !path) {
      return false;
    }
    const parts = String(path).split(".").filter(Boolean);
    let target = root as Record<string, unknown>;
    for (let i = 0; i < parts.length - 1; i += 1) {
      const key = parts[i];
      if (!target[key] || typeof target[key] !== "object") {
        target[key] = {};
      }
      target = target[key] as Record<string, unknown>;
    }
    const key = parts[parts.length - 1];
    if (!key) {
      return false;
    }
    if (vm?.$set) {
      vm.$set(target, key, value);
    } else {
      target[key] = value;
    }
    return true;
  }
  function emitDateValue(vm: unknown, value: string) {
    const instance = vm as { $emit?: (event: string, value: string) => void; value?: string; pickerVisible?: boolean } | undefined;
    if (!instance) {
      return false;
    }
    try {
      instance.$emit?.("input", value);
      instance.$emit?.("change", value);
      instance.$emit?.("blur", value);
      if ("value" in instance) {
        instance.value = value;
      }
      if ("pickerVisible" in instance) {
        instance.pickerVisible = false;
      }
      return true;
    } catch {
      return false;
    }
  }
  function candidatePaths(placeholder: string) {
    if (placeholder.includes("参加工作时间")) {
      return ["examUserBaseInfoObj.rycjgzsjStr"];
    }
    if (placeholder.includes("毕业时间")) {
      return ["examUserBaseInfoObj.rybysjStr"];
    }
    return [];
  }
  function candidateKeys(placeholder: string) {
    if (placeholder.includes("参加工作时间")) {
      return ["rycjgzsjStr"];
    }
    if (placeholder.includes("毕业时间")) {
      return ["rybysjStr"];
    }
    return [];
  }
  function collectVueInstances(input: HTMLInputElement) {
    const instances: VueLike[] = [];
    const seen = new Set<unknown>();
    function add(instance: unknown) {
      if (!instance || typeof instance !== "object" || seen.has(instance)) {
        return;
      }
      seen.add(instance);
      instances.push(instance as VueLike);
    }

    let current: HTMLElement | null = input;
    while (current) {
      add((current as { __vue__?: unknown }).__vue__);
      current = current.parentElement;
    }
    Array.from(document.querySelectorAll<HTMLElement>("*")).forEach((element) => {
      add((element as { __vue__?: unknown }).__vue__);
    });
    return instances;
  }
  function setKnownObjectKeys(root: unknown, keys: string[], value: string, vm?: VueLike) {
    if (!root || typeof root !== "object" || !keys.length) {
      return 0;
    }
    let count = 0;
    const seen = new WeakSet<object>();
    function visit(target: unknown, depth: number) {
      if (!target || typeof target !== "object" || depth > 8 || seen.has(target as object)) {
        return;
      }
      seen.add(target as object);
      const record = target as Record<string, unknown>;
      keys.forEach((key) => {
        if (Object.prototype.hasOwnProperty.call(record, key)) {
          if (vm?.$set) {
            vm.$set(record, key, value);
          } else {
            record[key] = value;
          }
          count += 1;
        }
      });
      Object.keys(record).forEach((key) => {
        const next = record[key];
        if (next && typeof next === "object") {
          visit(next, depth + 1);
        }
      });
    }
    visit(root, 0);
    return count;
  }
  function syncKnownPageModels(input: HTMLInputElement, value: string) {
    let ok = false;
    const paths = candidatePaths(input.placeholder || "");
    const keys = candidateKeys(input.placeholder || "");
    if (!paths.length) {
      return false;
    }
    const instances = collectVueInstances(input);
    instances.forEach((vue) => {
      for (const path of paths) {
        if (setByPath(vue.examForm, path, value, vue)) {
          ok = true;
        }
        if (setByPath(vue.form, path, value, vue)) {
          ok = true;
        }
        if (setByPath(vue.ruleForm, path, value, vue)) {
          ok = true;
        }
        if (setByPath(vue.$data, path, value, vue)) {
          ok = true;
        }
      }
      if (setKnownObjectKeys(vue, keys, value, vue) > 0) {
        ok = true;
      }
      vue.$forceUpdate?.();
    });
    return ok;
  }

  let ok = false;
  const details: string[] = [];
  const inputs = Array.from(document.querySelectorAll<HTMLInputElement>("input"))
    .filter((input) => input.getAttribute("placeholder") === payload.placeholder && visible(input));
  const input = inputs[payload.index || 0];
  if (!input) {
    return { ok: false, reason: "未找到日期输入框" };
  }
  setNativeValue(input, payload.value);
  dispatchFieldEvents(input);
  let current: HTMLElement | null = input;
  while (current) {
    if (emitDateValue((current as { __vue__?: unknown }).__vue__, payload.value)) {
      ok = true;
      details.push("组件事件已触发");
    }
    current = current.parentElement;
  }
  const formItem = input.closest<HTMLElement>(".el-form-item");
  const formItemVm = (formItem as { __vue__?: unknown } | null | undefined)?.__vue__ as {
    prop?: string;
    form?: { model?: unknown };
    $set?: (target: object, key: string, value: string) => void;
    clearValidate?: () => void;
    validate?: (trigger: string) => void;
  } | undefined;
  if (formItemVm?.prop && formItemVm.form?.model) {
    if (setByPath(formItemVm.form.model, formItemVm.prop, payload.value, formItemVm)) {
      ok = true;
      details.push(`表单 prop 已写入：${formItemVm.prop}`);
    }
    formItemVm.clearValidate?.();
    formItemVm.validate?.("");
  }
  if (syncKnownPageModels(input, payload.value)) {
    ok = true;
    details.push("页面 Vue 模型已写入");
  }
  const form = input.closest<HTMLElement>(".el-form");
  const formVm = (form as { __vue__?: unknown } | null | undefined)?.__vue__ as { clearValidate?: () => void } | undefined;
  formVm?.clearValidate?.();
  return { ok, value: input.value, reason: ok ? details.join("；") : "已写入输入框，但未确认写入 Vue 表单模型" };
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type === "DOWNLOAD_PHOTO_AS_DATA_URL") {
    downloadPhotoAsDataUrl(message.payload as DownloadPhotoPayload).then(sendResponse).catch((error) => {
      sendResponse({ ok: false, reason: error instanceof Error ? error.message : "下载照片失败" });
    });
    return true;
  }

  if (message?.type === "INJECT_FILE_TO_INPUT") {
    const tabId = sender.tab?.id;
    if (!tabId) {
      sendResponse({ ok: false, reason: "缺少当前标签页" });
      return false;
    }
    const { dataUrl, mimeType, fileName } = message.payload as { dataUrl: string; mimeType: string; fileName: string };
    chrome.scripting
      .executeScript({
        target: { tabId },
        world: "MAIN",
        func: (dataUrlArg: string, mimeTypeArg: string, fileNameArg: string) => {
          const input = document.querySelector<HTMLInputElement>('.el-dialog[aria-label="证件照上传"] input[type="file"]');
          if (!input) return { ok: false, reason: "未找到文件输入框" };
          const [, base64 = ""] = dataUrlArg.split(",");
          const binary = atob(base64);
          const bytes = new Uint8Array(binary.length);
          for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
          const file = new File([bytes], fileNameArg, { type: mimeTypeArg });
          const dt = new DataTransfer();
          dt.items.add(file);
          Object.defineProperty(input, "files", { value: dt.files, writable: true, configurable: true });
          input.dispatchEvent(new Event("change", { bubbles: true }));
          return { ok: true };
        },
        args: [dataUrl, mimeType, fileName],
      })
      .then((results) => sendResponse(results[0]?.result || { ok: false, reason: "主世界脚本无返回" }))
      .catch((error) => sendResponse({ ok: false, reason: error instanceof Error ? error.message : "注入失败" }));
    return true;
  }

  if (message?.type === "INJECT_FILE_TO_SCOPED_INPUT") {
    const tabId = sender.tab?.id;
    if (!tabId) {
      sendResponse({ ok: false, reason: "缺少当前标签页" });
      return false;
    }
    const payload = message.payload as ScopedFileInjectionPayload;
    chrome.scripting
      .executeScript({
        target: { tabId },
        world: "MAIN",
        func: (payloadArg: ScopedFileInjectionPayload) => {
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
          function findFormItemByLabels(labels: string[]) {
            const cleanLabels = labels.map(cleanText).filter(Boolean);
            return visibleElements<HTMLElement>(".el-form-item")
              .find((item) => {
                const label = cleanText(item.querySelector(".el-form-item__label")?.textContent);
                const text = cleanText(item.textContent);
                return cleanLabels.some((candidate) => label.includes(candidate) || text.includes(candidate));
              }) || null;
          }
          const formItem = findFormItemByLabels(payloadArg.labels);
          if (!formItem) return { ok: false, reason: "未找到对应上传字段" };
          const input = formItem.querySelector<HTMLInputElement>('input[type="file"]');
          if (!input) return { ok: false, reason: "未找到文件输入框" };

          const [, base64 = ""] = payloadArg.dataUrl.split(",");
          const binary = atob(base64);
          const bytes = new Uint8Array(binary.length);
          for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
          const file = new File([bytes], payloadArg.fileName, { type: payloadArg.mimeType });
          const dt = new DataTransfer();
          dt.items.add(file);
          Object.defineProperty(input, "files", { value: dt.files, writable: true, configurable: true });
          input.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
          input.dispatchEvent(new Event("change", { bubbles: true, composed: true }));

          let current: HTMLElement | null = input;
          while (current) {
            const vue = (current as { __vue__?: { $emit?: (event: string, value: unknown) => void } }).__vue__;
            vue?.$emit?.("change", dt.files);
            vue?.$emit?.("input", dt.files);
            current = current.parentElement;
          }
          return { ok: true };
        },
        args: [payload],
      })
      .then((results) => sendResponse(results[0]?.result || { ok: false, reason: "主世界脚本无返回" }))
      .catch((error) => sendResponse({ ok: false, reason: error instanceof Error ? error.message : "注入失败" }));
    return true;
  }

  if (message?.type !== "SYNC_ELEMENT_UI_DATE") {
    return false;
  }
  const tabId = sender.tab?.id;
  if (!tabId) {
    sendResponse({ ok: false, reason: "缺少当前标签页" });
    return false;
  }
  chrome.scripting
    .executeScript({
      target: { tabId },
      world: "MAIN",
      func: syncElementUiDateInMainWorld,
      args: [message.payload as DateSyncPayload],
    })
    .then((results) => {
      sendResponse(results[0]?.result || { ok: false, reason: "主世界脚本无返回" });
    })
    .catch((error) => {
      sendResponse({ ok: false, reason: error instanceof Error ? error.message : "主世界脚本执行失败" });
    });
  return true;
});
