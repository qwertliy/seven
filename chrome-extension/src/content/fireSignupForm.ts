import type {
  FillFieldResult,
  FillPageResponse,
  FireLoginCredential,
  FireRegisterCredential,
  FireSignupProfile,
} from "../types/chromePlugin";
import {
  clickRadioByText,
  fillDatePickerByPlaceholder,
  fillTextByPlaceholder,
  findInputByPlaceholder,
  pageHasLoginForm,
  pageHasSignupForm,
  result,
  selectCascaderByPlaceholder,
  selectElementUiOption,
} from "./domFillers";
import { sendRuntimeMessage } from "./runtimeMessage";

function summarize(results: FillFieldResult[]): FillPageResponse {
  const successCount = results.filter((item) => item.status === "SUCCESS").length;
  const failedCount = results.filter((item) => item.status === "FAILED").length;
  const skippedCount = results.filter((item) => item.status === "SKIPPED").length;
  return {
    ok: failedCount === 0,
    message: `已填写 ${successCount} 项，跳过 ${skippedCount} 项，失败 ${failedCount} 项。请核对页面后手动保存。`,
    results,
  };
}

async function runField(action: () => FillFieldResult | Promise<FillFieldResult>, field: string, label: string) {
  try {
    return await action();
  } catch (error) {
    return result(field, label, "FAILED", error instanceof Error ? error.message : "页面字段处理失败");
  }
}

function fillPassword(value: string) {
  const passwordInput = document.querySelector<HTMLInputElement>("input[type='password']");
  if (!passwordInput) {
    return result("loginPassword", "密码", "FAILED", "未找到密码输入框");
  }
  const descriptor = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
  descriptor?.set?.call(passwordInput, value);
  passwordInput.dispatchEvent(new Event("input", { bubbles: true }));
  passwordInput.dispatchEvent(new Event("change", { bubbles: true }));
  return result("loginPassword", "密码", "SUCCESS");
}

function fillNativeInput(
  element: HTMLInputElement | HTMLTextAreaElement | null,
  field: string,
  label: string,
  value?: string | null,
  allowReadonly = false,
) {
  if (!value) {
    return result(field, label, "SKIPPED", "系统资料为空");
  }
  if (!element) {
    return result(field, label, "FAILED", `未找到${label}输入框`);
  }
  if ((element.disabled || element.readOnly) && !allowReadonly) {
    return result(field, label, "SKIPPED", `${label}输入框不可编辑`);
  }
  const prototype = element instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(prototype, "value");
  descriptor?.set?.call(element, value);
  element.dispatchEvent(new Event("input", { bubbles: true }));
  element.dispatchEvent(new Event("change", { bubbles: true }));
  element.dispatchEvent(new Event("blur", { bubbles: true }));
  return result(field, label, "SUCCESS");
}

function visible(element: Element) {
  const rect = element.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
}

function sleep(ms: number) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

function clickElement(element: HTMLElement) {
  element.scrollIntoView({ block: "center", inline: "center" });
  element.focus?.();
  element.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, cancelable: true, view: window }));
  element.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, cancelable: true, view: window }));
  element.dispatchEvent(new MouseEvent("mouseup", { bubbles: true, cancelable: true, view: window }));
  element.dispatchEvent(new PointerEvent("pointerup", { bubbles: true, cancelable: true, view: window }));
  element.click();
}

function visibleElements<T extends Element>(selector: string) {
  return Array.from(document.querySelectorAll<T>(selector)).filter(visible);
}

function findRegisterInput(placeholders: string[], fallback?: (input: HTMLInputElement) => boolean) {
  for (const placeholder of placeholders) {
    const input = findInputByPlaceholder(placeholder);
    if (input) {
      return input as HTMLInputElement;
    }
  }
  if (!fallback) {
    return null;
  }
  return Array.from(document.querySelectorAll<HTMLInputElement>("input.el-input__inner, input"))
    .filter(visible)
    .find((input) => !input.disabled && !input.readOnly && fallback(input)) || null;
}

function findPasswordInputs() {
  return Array.from(document.querySelectorAll<HTMLInputElement>("input[type='password']"))
    .filter(visible)
    .filter((input) => !input.disabled && !input.readOnly);
}

function cleanText(value?: string | null) {
  return (value || "").replace(/\s+/g, "").trim();
}

function extensionFromMimeType(mimeType?: string) {
  if (mimeType?.includes("pdf")) {
    return "pdf";
  }
  if (mimeType?.includes("png")) {
    return "png";
  }
  return "jpg";
}

function dataUrlToFile(dataUrl: string, fileName: string, fallbackMimeType?: string) {
  const [meta, base64 = ""] = dataUrl.split(",");
  const mimeType = /data:([^;]+);base64/.exec(meta)?.[1] || fallbackMimeType || "image/jpeg";
  const binary = atob(base64);
  const bytes = new Uint8Array(binary.length);
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index);
  }
  return new File([bytes], fileName, { type: mimeType });
}

async function downloadPhotoFile(photo: NonNullable<FireSignupProfile["photo"]>) {
  if (!photo.url) {
    throw new Error("照片地址为空");
  }
  const response = await sendRuntimeMessage<{ ok?: boolean; dataUrl?: string; mimeType?: string; reason?: string }>({
    type: "DOWNLOAD_PHOTO_AS_DATA_URL",
    payload: { url: photo.url },
  });
  if (!response?.ok || !response.dataUrl) {
    throw new Error(response?.reason || "下载照片失败，请确认插件后台已加载");
  }
  const suffix = extensionFromMimeType(response.mimeType);
  const rawName = photo.name || `candidate-photo.${suffix}`;
  const fileName = /\.(jpe?g|png)$/i.test(rawName) ? rawName : `${rawName}.${suffix}`;
  return dataUrlToFile(response.dataUrl, fileName, response.mimeType);
}

async function downloadSignupAssetFile(asset: NonNullable<FireSignupProfile["educationCertificateFiles"]>[number], fallbackName: string) {
  if (!asset.url) {
    throw new Error(asset.key ? "文件缺少临时访问地址，请确认后端已重启并生成 url" : "文件地址为空");
  }
  const response = await sendRuntimeMessage<{ ok?: boolean; dataUrl?: string; mimeType?: string; reason?: string }>({
    type: "DOWNLOAD_PHOTO_AS_DATA_URL",
    payload: { url: asset.url },
  });
  if (!response?.ok || !response.dataUrl) {
    throw new Error(response?.reason || "下载附件失败，请确认插件后台已加载");
  }
  const suffix = extensionFromMimeType(response.mimeType);
  const rawName = asset.name || `${fallbackName}.${suffix}`;
  const hasExtension = /\.[a-z0-9]{2,8}$/i.test(rawName);
  return dataUrlToFile(response.dataUrl, hasExtension ? rawName : `${rawName}.${suffix}`, response.mimeType);
}

async function waitForPhotoDialog(timeoutMs = 6000) {
  const startedAt = Date.now();
  while (Date.now() - startedAt <= timeoutMs) {
    const dialog = visibleElements<HTMLElement>(".el-dialog")
      .find((item) => {
        const title = cleanText(item.querySelector(".el-dialog__title")?.textContent);
        const hasUploadButton = Boolean(
          Array.from(item.querySelectorAll<HTMLElement>("button, .el-button"))
            .find((button) => cleanText(button.textContent).includes("上传照片")),
        );
        return title.includes("证件照上传") || Boolean(item.querySelector("#imageCanvas")) || Boolean(item.querySelector('input[type="file"]')) || hasUploadButton;
      });
    if (dialog) {
      return dialog;
    }
    await sleep(100);
  }
  return null;
}

function findPhotoOpenButton() {
  const exactButton = visibleElements<HTMLElement>(".clip-photo-btn")
    .find((item) => cleanText(item.textContent).includes("上传考生照片") || cleanText(item.textContent).includes("上传照片"));
  if (exactButton) {
    return exactButton;
  }
  const photoFormItem = visibleElements<HTMLElement>(".el-form-item")
    .find((item) => {
      const label = cleanText(item.querySelector(".el-form-item__label")?.textContent);
      return label.includes("考生照片") || label.includes("证件照") || label.includes("照片");
    });
  const scopedButton = photoFormItem
    ? Array.from(photoFormItem.querySelectorAll<HTMLElement>(".clip-photo-btn, button.el-button, .el-button, [role='button']"))
      .filter(visible)
      .find((item) => {
        const text = cleanText(item.textContent);
        return text.includes("上传考生照片") || text.includes("上传照片") || text.includes("上传") || text.includes("修改");
      })
    : undefined;
  if (scopedButton) {
    return scopedButton;
  }
  return visibleElements<HTMLElement>("button.el-button, .el-button, [role='button']")
    .find((item) => {
      const text = cleanText(item.textContent);
      return text.includes("上传考生照片") || text.includes("上传照片") || text.includes("证件照上传");
    });
}

async function waitForPhotoPreview(dialog: HTMLElement, timeoutMs = 30000) {
  const startedAt = Date.now();
  // 第一步：等待 src 有值（识别接口返回并调用 getLastPhoto）
  while (Date.now() - startedAt <= timeoutMs) {
    const image = dialog.querySelector<HTMLImageElement>("#result-circle");
    if (image?.src && image.src !== location.href && !image.src.endsWith("#") && image.src !== "") {
      break;
    }
    await sleep(400);
  }
  // 第二步：等 loading mask 消失，确保 Vue 完成渲染
  const maskDeadline = Date.now() + 5000;
  while (Date.now() < maskDeadline) {
    const mask = dialog.querySelector<HTMLElement>(".el-loading-mask");
    if (!mask || !visible(mask)) return true;
    await sleep(200);
  }
  return true;
}

async function waitForPhotoDialogClosed(timeoutMs = 6000) {
  const startedAt = Date.now();
  while (Date.now() - startedAt <= timeoutMs) {
    const dialog = await waitForPhotoDialog(120);
    if (!dialog) {
      return true;
    }
    await sleep(160);
  }
  return false;
}

function findDialogUploadButton(dialog: HTMLElement) {
  return Array.from(dialog.querySelectorAll<HTMLElement>("button.el-button, .el-button, [role='button']"))
    .filter(visible)
    .find((item) => cleanText(item.textContent).includes("上传照片"));
}

function setFileInputFiles(fileInput: HTMLInputElement, file: File) {
  const dataTransfer = new DataTransfer();
  dataTransfer.items.add(file);
  fileInput.files = dataTransfer.files;
  fileInput.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
  fileInput.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
  fileInput.dispatchEvent(new CustomEvent("change", { bubbles: true, composed: true, detail: { files: dataTransfer.files, file } }));

  let current: HTMLElement | null = fileInput;
  while (current) {
    const vue = (current as { __vue__?: { $emit?: (event: string, value: unknown) => void } }).__vue__;
    vue?.$emit?.("change", dataTransfer.files);
    vue?.$emit?.("input", dataTransfer.files);
    current = current.parentElement;
  }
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

function formItemControls(formItem: HTMLElement) {
  return Array.from(formItem.querySelectorAll<HTMLElement>(
    "label.el-radio, .el-select, .el-input, button.el-button, .el-button, [role='button']",
  )).filter(visible);
}

async function clickQualificationOption(field: string, label: string, value?: string | null) {
  if (!value) {
    return result(field, label, "SKIPPED", "系统资料为空");
  }
  const formItem = findFormItemByLabels(["申报资格", "报考资格", "报名条件"]);
  if (!formItem) {
    return result(field, label, "FAILED", "未找到申报资格字段");
  }

  const radio = Array.from(formItem.querySelectorAll<HTMLElement>("label.el-radio, .el-radio, [role='radio']"))
    .filter(visible)
    .find((item) => cleanText(item.textContent).includes(cleanText(value)));
  if (radio) {
    clickElement(radio);
    return result(field, label, "SUCCESS");
  }

  const input = formItem.querySelector<HTMLInputElement>("input.el-input__inner, input");
  if (!input) {
    return result(field, label, "FAILED", `未找到选项：${value}`);
  }
  clickElement(input);
  await sleep(160);
  const startedAt = Date.now();
  while (Date.now() - startedAt <= 2200) {
    const option = visibleElements<HTMLElement>(".el-select-dropdown__item, .el-cascader-node")
      .find((item) => cleanText(item.textContent).includes(cleanText(value)));
    if (option) {
      clickElement(option);
      await sleep(180);
      return result(field, label, "SUCCESS");
    }
    await sleep(100);
  }
  return result(field, label, "FAILED", `未找到选项：${value}`);
}

function fileToDataUrl(file: File) {
  const reader = new FileReader();
  return new Promise<string>((resolve, reject) => {
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(new Error("读取附件文件失败"));
    reader.readAsDataURL(file);
  });
}

async function injectFileToMaterialInput(file: File, labels: string[]) {
  const dataUrl = await fileToDataUrl(file);
  return sendRuntimeMessage<{ ok?: boolean; reason?: string }>({
    type: "INJECT_FILE_TO_SCOPED_INPUT",
    payload: { dataUrl, mimeType: file.type, fileName: file.name, labels },
  });
}

async function waitForUploadedFileName(formItem: HTMLElement, fileName: string, timeoutMs = 6000) {
  const startedAt = Date.now();
  const targetName = cleanText(fileName);
  while (Date.now() - startedAt <= timeoutMs) {
    const text = cleanText(formItem.textContent);
    const hasUploadingMask = Boolean(
      Array.from(formItem.querySelectorAll<HTMLElement>(".el-loading-mask, .is-loading"))
        .find(visible),
    );
    if (text.includes(targetName) || (!hasUploadingMask && text.includes("上传成功"))) {
      return true;
    }
    await sleep(180);
  }
  return false;
}

async function uploadMaterialFiles(
  field: string,
  label: string,
  formLabels: string[],
  files?: FireSignupProfile["educationCertificateFiles"],
) {
  if (!files?.length) {
    return result(field, label, "SKIPPED", "系统资料未上传附件");
  }
  const formItem = findFormItemByLabels(formLabels);
  if (!formItem) {
    return result(field, label, "FAILED", `未找到${label}上传字段`);
  }
  const hasUploadControl = formItem.querySelector<HTMLInputElement>('input[type="file"]') || formItemControls(formItem).some((item) => cleanText(item.textContent).includes("上传"));
  if (!hasUploadControl) {
    return result(field, label, "FAILED", `未找到${label}文件选择控件`);
  }

  const failedReasons: string[] = [];
  for (let index = 0; index < files.length; index += 1) {
    const asset = files[index];
    try {
      const file = await downloadSignupAssetFile(asset, `${field}-${index + 1}`);
      const injectResult = await injectFileToMaterialInput(file, formLabels);
      if (!injectResult?.ok) {
        failedReasons.push(`${file.name}：${injectResult?.reason || "文件注入失败"}`);
        continue;
      }
      await waitForUploadedFileName(formItem, file.name);
    } catch (error) {
      failedReasons.push(`${asset.name || `第${index + 1}个文件`}：${error instanceof Error ? error.message : "上传失败"}`);
    }
  }
  if (failedReasons.length) {
    return result(field, label, "FAILED", failedReasons.join("；"));
  }
  return result(field, label, "SUCCESS");
}

/** Detect whether the current fire signup page is the material upload form. */
export function pageHasMaterialUploadForm() {
  const text = cleanText(document.body.textContent);
  return text.includes("申报资格") || text.includes("学历证明") || text.includes("考生承诺书") || text.includes("报名资料上传");
}

async function uploadCandidatePhoto(photo?: FireSignupProfile["photo"]) {
  if (!photo) {
    return result("photo", "考生照片", "SKIPPED", "系统资料未上传考生照片");
  }
  if (!photo.url) {
    return result("photo", "考生照片", "FAILED", photo.key ? "考生照片缺少临时访问地址，请确认后端已重启并生成 photo.url" : "考生照片缺少文件地址");
  }

  const openButton = findPhotoOpenButton();
  if (!openButton) {
    return result("photo", "考生照片", "FAILED", "未找到页面上传照片按钮");
  }
  clickElement(openButton);
  const dialog = await waitForPhotoDialog();
  if (!dialog) {
    return result("photo", "考生照片", "FAILED", "未打开证件照上传弹窗");
  }
  const file = await downloadPhotoFile(photo);

  // 通过 background 在 MAIN world 注入文件，确保页面 Vue 的 change 事件能正确读到 e.target.files[0]
  const reader = new FileReader();
  const dataUrl = await new Promise<string>((resolve, reject) => {
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(new Error("读取照片文件失败"));
    reader.readAsDataURL(file);
  });
  const injectResult = await sendRuntimeMessage<{ ok?: boolean; reason?: string }>({
    type: "INJECT_FILE_TO_INPUT",
    payload: { dataUrl, mimeType: file.type, fileName: file.name },
  });
  if (!injectResult?.ok) {
    return result("photo", "考生照片", "FAILED", injectResult?.reason || "文件注入失败");
  }

  const previewReady = await waitForPhotoPreview(dialog);
  if (!previewReady) {
    return result("photo", "考生照片", "FAILED", "照片已选择，但未等到识别预览完成");
  }

  const saveButton = visibleElements<HTMLElement>(".el-dialog button.el-button, .el-dialog .el-button")
    .find((item) => cleanText(item.textContent).includes("保存修改"));
  if (!saveButton) {
    return result("photo", "考生照片", "FAILED", "未找到保存修改按钮");
  }
  saveButton.click();
  await waitForPhotoDialogClosed();
  return result("photo", "考生照片", "SUCCESS");
}

export function fillFireLogin(payload: FireLoginCredential): FillPageResponse {
  if (!pageHasLoginForm()) {
    return {
      ok: false,
      message: "当前页面未识别到消防登录表单",
      results: [result("page", "页面", "FAILED", "未识别登录表单")],
    };
  }
  const accountInput =
    findInputByPlaceholder("请输入手机号码或身份证号") ||
    findInputByPlaceholder("请输入身份证号码") ||
    findInputByPlaceholder("请输入证件号码") ||
    findInputByPlaceholder("请输入账号") ||
    Array.from(document.querySelectorAll<HTMLInputElement>("input.el-input__inner, input[type='text']"))
      .filter((item) => {
        const placeholder = item.placeholder || "";
        return (
          !item.disabled &&
          !item.readOnly &&
          item.type !== "password" &&
          !placeholder.includes("验证码") &&
          !placeholder.includes("密码")
        );
      })[0];
  const results: FillFieldResult[] = [];
  if (!accountInput || accountInput.disabled) {
    results.push(result("loginAccount", "账号", "FAILED", "未找到可编辑账号输入框"));
  } else {
    const descriptor = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
    descriptor?.set?.call(accountInput, payload.loginAccount);
    accountInput.dispatchEvent(new Event("input", { bubbles: true }));
    accountInput.dispatchEvent(new Event("change", { bubbles: true }));
    results.push(result("loginAccount", "账号", "SUCCESS"));
  }
  results.push(fillPassword(payload.loginPassword));
  return summarize(results);
}

/** Fill the fire platform registration form without submitting it. */
export function fillFireRegister(payload: FireRegisterCredential): FillPageResponse {
  const text = cleanText(document.body.textContent);
  const hasRegisterHint = text.includes("注册") || text.includes("用户注册") || location.href.toLowerCase().includes("register");
  const mobileInput = findRegisterInput(
    ["请输入手机号码", "请输入手机号", "手机号码", "手机号"],
    (input) => {
      const placeholder = input.placeholder || "";
      return placeholder.includes("手机") && !placeholder.includes("验证码");
    },
  );
  const nameInput = findRegisterInput(
    ["请输入姓名", "请输入考生姓名", "请输入真实姓名", "姓名"],
    (input) => {
      const placeholder = input.placeholder || "";
      return placeholder.includes("姓名") || placeholder.includes("真实姓名");
    },
  );
  const idCardInput = findRegisterInput(
    ["请输入身份证号码", "请输入证件号码", "身份证号码", "证件号码"],
    (input) => {
      const placeholder = input.placeholder || "";
      return placeholder.includes("身份证") || placeholder.includes("证件");
    },
  );
  const passwordInputs = findPasswordInputs();

  if (!hasRegisterHint && !mobileInput && !nameInput && !idCardInput) {
    return {
      ok: false,
      message: "当前页面未识别到消防注册表单",
      results: [result("page", "页面", "FAILED", "请切换到消防平台用户注册页")],
    };
  }

  const results: FillFieldResult[] = [];
  results.push(fillNativeInput(mobileInput, "mobile", "手机号", payload.mobile));
  results.push(fillNativeInput(nameInput, "studentName", "姓名", payload.studentName));
  results.push(fillNativeInput(idCardInput, "idCardNo", "身份证号码", payload.idCardNo));
  results.push(fillNativeInput(passwordInputs[0] || null, "loginPassword", "默认密码", payload.loginPassword));
  if (passwordInputs[1]) {
    results.push(fillNativeInput(passwordInputs[1], "confirmPassword", "确认密码", payload.loginPassword));
  } else {
    results.push(result("confirmPassword", "确认密码", "SKIPPED", "未找到确认密码输入框"));
  }
  return summarize(results);
}

export async function fillFireSignupProfile(profile: FireSignupProfile): Promise<FillPageResponse> {
  if (!location.href.includes("/signup/baseInformation") || !pageHasSignupForm()) {
    return {
      ok: false,
      message: "当前页面未识别到报名基础信息表单",
      results: [result("page", "页面", "FAILED", "请切换到报名基础信息页")],
    };
  }

  const results: FillFieldResult[] = [];
  results.push(result("name", "姓名", "SKIPPED", "学员基础资料字段由消防页面已有信息展示，不自动改写"));
  results.push(await runField(() => fillTextByPlaceholder("nation", "民族", "请输入民族 如：汉族、蒙古族", profile.nation), "nation", "民族"));
  results.push(await runField(() => selectElementUiOption("personType", "人员类型", "请选择人员类型", profile.personTypeText || profile.personType), "personType", "人员类型"));
  results.push(await runField(() => selectCascaderByPlaceholder("idCardRegion", "户口所在地", "请选择省市区", profile.idCardRegion, 0), "idCardRegion", "户口所在地"));
  results.push(await runField(() => selectElementUiOption("politicalStatus", "政治面貌", "请选择政治面貌", profile.politicalStatusText || profile.politicalStatus), "politicalStatus", "政治面貌"));
  results.push(await runField(() => fillTextByPlaceholder("idCardAddress", "身份证地址", "请输入身份证地址", profile.idCardAddress), "idCardAddress", "身份证地址"));
  results.push(await runField(() => clickRadioByText("candidateIdentity", "报考身份", profile.candidateIdentityText), "candidateIdentity", "报考身份"));
  results.push(await runField(() => fillTextByPlaceholder("workUnit", "工作单位", "请输入工作单位", profile.workUnit), "workUnit", "工作单位"));
  results.push(await runField(() => fillDatePickerByPlaceholder("workStartDate", "参加工作时间", "请选择参加工作时间", profile.workStartDate), "workStartDate", "参加工作时间"));
  results.push(await runField(() => selectElementUiOption("occupation", "从事职业", "请选择从事职业", "其他行业"), "occupation", "从事职业"));
  results.push(await runField(() => fillTextByPlaceholder("schoolName", "所在学校", "请输入所在学校", profile.schoolName), "schoolName", "所在学校"));
  results.push(await runField(() => selectElementUiOption("schoolType", "学校类型", "请选择学校类型", "其他"), "schoolType", "学校类型"));
  results.push(result("educationLevel", "学历", "SKIPPED", "学校类型固定为其他，页面不展示学历"));
  results.push(result("majorName", "专业名称", "SKIPPED", "学校类型固定为其他，页面不展示专业名称"));
  results.push(await runField(() => fillDatePickerByPlaceholder("graduationDate", "毕业时间", "请选择毕业时间", profile.graduationDate), "graduationDate", "毕业时间"));
  results.push(await runField(() => selectCascaderByPlaceholder("contactRegion", "联系省市区", "请选择省市区", profile.contactRegion, 1), "contactRegion", "联系省市区"));
  results.push(await runField(() => fillTextByPlaceholder("contactAddress", "详细地址", "请输入详细地址", profile.contactAddress), "contactAddress", "详细地址"));

  results.push(await runField(() => uploadCandidatePhoto(profile.photo), "photo", "考生照片"));

  return summarize(results);
}

/** Fill and upload fire signup material fields from the aggregated student profile. */
export async function fillFireSignupMaterials(profile: FireSignupProfile): Promise<FillPageResponse> {
  if (!pageHasMaterialUploadForm()) {
    return {
      ok: false,
      message: "当前页面未识别到报名资料上传表单",
      results: [result("page", "页面", "FAILED", "请切换到报名资料上传页")],
    };
  }

  const results: FillFieldResult[] = [];
  results.push(await runField(
    () => clickQualificationOption("qualification", "申报资格", profile.qualificationText || profile.qualification),
    "qualification",
    "申报资格",
  ));
  results.push(await runField(
    () => uploadMaterialFiles(
      "educationCertificateFiles",
      "学历证明",
      ["学历证明", "毕业证", "学历证书"],
      profile.educationCertificateFiles,
    ),
    "educationCertificateFiles",
    "学历证明",
  ));
  results.push(await runField(
    () => uploadMaterialFiles(
      "candidateCommitmentFiles",
      "考生承诺书",
      ["考生承诺书", "承诺书"],
      profile.candidateCommitmentFiles,
    ),
    "candidateCommitmentFiles",
    "考生承诺书",
  ));
  results.push(await runField(
    () => uploadMaterialFiles(
      "otherAttachmentFiles",
      "其他报名附件",
      ["其他报名附件", "其他附件", "补充材料"],
      profile.otherAttachmentFiles,
    ),
    "otherAttachmentFiles",
    "其他报名附件",
  ));

  return summarize(results);
}
