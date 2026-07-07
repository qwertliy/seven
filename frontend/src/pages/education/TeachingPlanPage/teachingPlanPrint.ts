import type { TeachingPlanDetail, TeachingPlanPrintStudent } from "@/api/booking";
import { formatDateTimeSecond, formatPrintDate, formatPrintTime } from "@/utils/date";

function escapeHtml(value: unknown) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function printableText(value?: string | number | null) {
  if (value === undefined || value === null || value === "") {
    return "";
  }
  return String(value);
}

function latestPracticeExamText(value?: string | null) {
  if (!value) {
    return "";
  }
  return formatPrintDate(value);
}

function teachingPlanPrintStudents(plan: TeachingPlanDetail) {
  const rows: TeachingPlanPrintStudent[] = plan.printStudents?.length
    ? plan.printStudents
    : plan.students.map((student) => ({ ...student, lessonCount: 0 }));
  return rows.map((row, index) => ({
    ...row,
    displayIndex: index + 1,
    professionalType: row.professionalType || plan.courseName,
  }));
}

function publicScheduleSignUrl(plan: TeachingPlanDetail) {
  return plan.signUrl || `${window.location.origin}/public/education/schedules/${plan.id}/sign`;
}

function buildPrintLoadingHtml() {
  return `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>正在生成签到表</title>
  <style>
    * { box-sizing: border-box; }
    body { margin: 0; min-height: 100vh; display: grid; place-items: center; color: #334155; font-family: "Microsoft YaHei", Arial, sans-serif; background: #f8fafc; }
    .loading { padding: 20px 24px; border: 1px solid #e2e8f0; border-radius: 8px; background: #fff; box-shadow: 0 12px 32px rgba(15,23,42,.08); }
  </style>
</head>
<body>
  <div class="loading">正在生成签到表打印页...</div>
</body>
</html>`;
}

function buildQrHtml(plan: TeachingPlanDetail) {
  const qrUrl = plan.signQRCodeUrl;
  const signUrl = publicScheduleSignUrl(plan);
  if (qrUrl) {
    return `
      <div class="qr-box">
        <img src="${escapeHtml(qrUrl)}" alt="课程签到码" />
        <div>课程签到码</div>
      </div>`;
  }
  return `
    <div class="qr-box qr-link">
      <div>课程签到链接</div>
      <span>${escapeHtml(signUrl)}</span>
    </div>`;
}

function buildRowsHtml(plan: TeachingPlanDetail) {
  const rows = teachingPlanPrintStudents(plan);
  if (!rows.length) {
    return '<tr><td colspan="11" class="empty-cell">暂无学员</td></tr>';
  }
  return rows
    .map(
      (row) => `
        <tr>
          <td class="nowrap center">${row.displayIndex}</td>
          <td class="nowrap">${escapeHtml(printableText(row.studentName))}</td>
          <td class="major-cell">${escapeHtml(printableText(row.professionalType))}</td>
          <td class="nowrap center">${escapeHtml(printableText(row.phone))}</td>
          <td>${escapeHtml(printableText(row.academicTeacherName || plan.teacherName))}</td>
          <td>${escapeHtml(latestPracticeExamText(row.latestPracticeExam))}</td>
          <td class="center">${escapeHtml(row.lessonCount ?? 0)}</td>
          <td class="sign-cell"></td>
          <td>${escapeHtml(formatDateTimeSecond(row.morningSignTime, ""))}</td>
          <td>${escapeHtml(formatDateTimeSecond(row.afternoonSignTime, ""))}</td>
          <td>${escapeHtml(printableText(row.remark))}</td>
        </tr>`,
    )
    .join("");
}

function buildPrintHtml(plan: TeachingPlanDetail) {
  const printTitle = `教学计划签到表 - ${printableText(plan.courseName) || plan.id}`;
  return `<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(printTitle)}</title>
  <style>
    @page { size: A4 portrait; margin: 8mm; }
    * { box-sizing: border-box; }
    body { margin: 0; background: #eef2f7; color: #111827; font-family: "Microsoft YaHei", SimSun, Arial, sans-serif; }
    .toolbar { position: sticky; top: 0; z-index: 2; display: flex; justify-content: center; gap: 10px; padding: 10px; background: rgba(248,250,252,.96); border-bottom: 1px solid #d1d5db; }
    .toolbar button { height: 32px; padding: 0 16px; border: 1px solid #9ca3af; border-radius: 4px; background: #fff; cursor: pointer; }
    .toolbar .primary { color: #fff; border-color: #1677ff; background: #1677ff; }
    .page { width: 194mm; min-height: 281mm; margin: 16px auto; padding: 8mm; background: #fff; box-shadow: 0 8px 28px rgba(15,23,42,.12); }
    .header { display: grid; grid-template-columns: 24mm 1fr 24mm; align-items: start; gap: 6mm; margin-bottom: 4mm; }
    .qr-box { width: 22mm; color: #64748b; font-size: 9px; line-height: 1.35; text-align: center; }
    .qr-box img { display: block; width: 22mm; height: 22mm; border: 1px solid #e5e7eb; padding: 1mm; background: #fff; }
    .qr-link { width: 24mm; text-align: left; word-break: break-all; }
    .qr-link span { display: block; margin-top: 2mm; color: #0f172a; }
    .kicker { text-align: center; color: #64748b; font-size: 12px; font-weight: 600; }
    h1 { margin: 2mm 0 0; text-align: center; color: #0f172a; font-size: 19px; line-height: 1.25; }
    .meta { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 2mm; margin-bottom: 4mm; }
    .meta-item { border: 1px solid #dbe3ee; padding: 1.5mm 2mm; background: #f8fafc; }
    .meta-label { color: #64748b; font-size: 10px; line-height: 1.35; }
    .meta-value { margin-top: .5mm; overflow: hidden; color: #0f172a; font-size: 11px; font-weight: 600; line-height: 1.35; text-overflow: ellipsis; white-space: nowrap; }
    table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 9px; }
    thead { display: table-header-group; }
    tr { break-inside: avoid; page-break-inside: avoid; }
    th, td { border: 1px solid #111827; padding: 2px 2px; line-height: 1.3; text-align: center; vertical-align: middle; word-break: break-word; }
    th { background: #eef2f7; color: #111827; font-weight: 600; text-align: center; }
    td { min-height: 9mm; }
    .center { text-align: center; }
    .nowrap { white-space: nowrap; word-break: keep-all; }
    .major-cell { white-space: nowrap; word-break: keep-all; }
    .sign-cell { height: 9mm; }
    .empty-cell { height: 18mm; color: #64748b; text-align: center; }
    .col-index { width: 4.5%; }
    .col-name { width: 8.5%; }
    .col-major { width: 18%; }
    .col-phone { width: 10%; }
    .col-teacher { width: 6%; }
    .col-exam { width: 8%; }
    .col-count { width: 6.5%; }
    .col-signer { width: 7.5%; }
    .col-time { width: 8.5%; }
    .col-remark { width: 8%; }
    @media print {
      body { background: #fff; }
      .toolbar { display: none; }
      .page { width: auto; min-height: auto; margin: 0; padding: 0; box-shadow: none; }
      .meta-item { background: #fff; }
      th { background: #eef2f7 !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    }
  </style>
</head>
<body>
  <div class="toolbar">
    <button type="button" onclick="window.close()">关闭</button>
    <button type="button" class="primary" onclick="window.print()">打印</button>
  </div>
  <main class="page">
    <header class="header">
      ${buildQrHtml(plan)}
      <div>
        <div class="kicker">教学计划签到表</div>
        <h1>《${escapeHtml(printableText(plan.courseName))}》</h1>
      </div>
      <div></div>
    </header>
    <section class="meta">
      <div class="meta-item">
        <div class="meta-label">上课日期</div>
        <div class="meta-value">${escapeHtml(formatPrintDate(plan.startTime))}</div>
      </div>
      <div class="meta-item">
        <div class="meta-label">上课时间</div>
        <div class="meta-value">${escapeHtml(formatPrintTime(plan.startTime))} - ${escapeHtml(formatPrintTime(plan.endTime))}</div>
      </div>
      <div class="meta-item">
        <div class="meta-label">讲师</div>
        <div class="meta-value">${escapeHtml(printableText(plan.teacherName))}</div>
      </div>
      <div class="meta-item">
        <div class="meta-label">站点</div>
        <div class="meta-value">${escapeHtml(printableText(plan.siteName))}</div>
      </div>
    </section>
    <table>
      <colgroup>
        <col class="col-index" />
        <col class="col-name" />
        <col class="col-major" />
        <col class="col-phone" />
        <col class="col-teacher" />
        <col class="col-exam" />
        <col class="col-count" />
        <col class="col-signer" />
        <col class="col-time" />
        <col class="col-time" />
        <col class="col-remark" />
      </colgroup>
      <thead>
        <tr>
          <th>序号</th>
          <th>姓名</th>
          <th>专业类型</th>
          <th>联系电话</th>
          <th>教务老师</th>
          <th>最新实操考试</th>
          <th>上课次数</th>
          <th>签到人</th>
          <th>上午签到时间</th>
          <th>下午签到时间</th>
          <th>备注</th>
        </tr>
      </thead>
      <tbody>${buildRowsHtml(plan)}</tbody>
    </table>
  </main>
  <script>
    window.addEventListener("load", function () {
      var images = Array.prototype.slice.call(document.images || []);
      var imageReadyList = images.map(function (image) {
        if (image.complete) {
          return Promise.resolve();
        }
        return new Promise(function (resolve) {
          image.addEventListener("load", resolve, { once: true });
          image.addEventListener("error", resolve, { once: true });
        });
      });
      var timeout = new Promise(function (resolve) {
        setTimeout(resolve, 1200);
      });
      Promise.race([Promise.all(imageReadyList), timeout]).then(function () {
        window.focus();
        setTimeout(function () { window.print(); }, 150);
      });
    });
  </script>
</body>
</html>`;
}

/**
 * Open a dedicated print window synchronously during the print button click.
 */
export function openTeachingPlanPrintWindow() {
  const printWindow = window.open("", "_blank", "width=1200,height=800");
  if (!printWindow) {
    throw new Error("浏览器已阻止打印预览窗口，请允许弹窗后重试");
  }
  printWindow.document.open();
  printWindow.document.write(buildPrintLoadingHtml());
  printWindow.document.close();
  return printWindow;
}

/**
 * Render the teaching plan sign sheet into an already opened print window.
 */
export function renderTeachingPlanPrintWindow(plan: TeachingPlanDetail, printWindow: Window) {
  printWindow.document.open();
  printWindow.document.write(buildPrintHtml(plan));
  printWindow.document.close();
}
