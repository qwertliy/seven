from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.services.station_sync.browser import get_station_browser_manager
from app.services.station_sync.captcha import calculate_captcha, recognize_captcha
from app.services.station_sync.validator import format_exam_time, validate_id_card


class StationSyncTraceCollector:
    """Collect browser trace events for one station sync run."""

    def __init__(self, trace_label: str, *, max_events: int = 120) -> None:
        """Initialize one trace collector."""
        self.trace_label = trace_label
        self.max_events = max(20, max_events)
        self._events: list[dict[str, Any]] = []
        self._sequence = 0

    def record(self, kind: str, message: str, **detail: Any) -> None:
        """Record one trace event."""
        self._sequence += 1
        event = {
            "seq": self._sequence,
            "kind": kind,
            "message": message,
            "detail": _trace_value(detail) if detail else {},
            "at": datetime.now().isoformat(),
        }
        self._events.append(event)
        if len(self._events) > self.max_events:
            self._events.pop(0)

    def record_request(self, request) -> None:
        """Record one browser request."""
        resource_type = getattr(request, "resource_type", None)
        if resource_type in {"image", "stylesheet", "font", "media", "manifest"}:
            return
        self.record(
            "request",
            f"{getattr(request, 'method', 'GET')} {getattr(request, 'url', '')}",
            method=getattr(request, "method", None),
            url=getattr(request, "url", None),
            resourceType=resource_type,
            postData=_trim_text(getattr(request, "post_data", None), 1000),
        )

    def record_response(self, response) -> None:
        """Record one browser response."""
        request = getattr(response, "request", None)
        self.record(
            "response",
            f"{getattr(response, 'status', 0)} {getattr(response, 'url', '')}",
            status=getattr(response, "status", None),
            url=getattr(response, "url", None),
            method=getattr(request, "method", None),
            resourceType=getattr(request, "resource_type", None),
            contentType=(getattr(response, "headers", {}) or {}).get("content-type"),
        )

    async def record_page_state(self, page, stage: str, *, note: str | None = None) -> None:
        """Record one page state checkpoint."""
        title = None
        with suppress(Exception):
            title = await page.title()
        self.record(
            "checkpoint",
            stage,
            pageUrl=getattr(page, "url", None),
            pageTitle=title,
            note=note,
        )

    def record_body(self, url: str, body: Any) -> None:
        """Record one matched response body."""
        self.record("body", url, url=url, body=body)

    def record_error(self, message: str, **detail: Any) -> None:
        """Record one error event."""
        self.record("error", message, **detail)

    def snapshot(self) -> dict[str, Any]:
        """Return the collected trace snapshot."""
        return {
            "traceLabel": self.trace_label,
            "eventCount": len(self._events),
            "events": list(self._events),
        }


def _trace_value(value: Any) -> Any:
    """Convert trace values into JSON-safe structures."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _trace_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_trace_value(item) for item in value]
    if isinstance(value, tuple):
        return [_trace_value(item) for item in value]
    return value


def _trim_text(value: str | None, limit: int = 500) -> str | None:
    """Trim one text value for trace output."""
    if value is None:
        return None
    text = str(value)
    return text[:limit]


@dataclass
class StationSyncService:
    """Provide in-process station sync operations."""

    async def get_exam_time(self, *, id_card: str, password: str, is_single_pass: bool = False, trace: StationSyncTraceCollector | None = None) -> dict[str, Any]:
        """Query exam time and admission info from the station site."""
        trace = trace or StationSyncTraceCollector("exam-time")
        try:
            if not validate_id_card(id_card):
                raise AppError("STATION-SYNC-ID-CARD-INVALID", "身份证号格式错误", 400)
            if not password:
                raise AppError("STATION-SYNC-PASSWORD-EMPTY", "密码不能为空", 400)
            browser_manager = get_station_browser_manager()
            async with browser_manager.session() as session:
                page = session.page
                base_url = get_settings().station_sync_station_base_url.rstrip("/")
                await self._attach_debug_hooks(page, trace_label="exam-time", trace=trace)
                await trace.record_page_state(page, "open-exam-time-entry")
                await self._goto_station_page(page, f"{base_url}/userLogin", trace=trace)
                await trace.record_page_state(page, "exam-time-entry-opened")
                await page.wait_for_selector("img.code", timeout=max(30000, int(get_settings().station_sync_request_timeout_seconds) * 1000))
                await trace.record_page_state(page, "captcha-ready")
                if is_single_pass:
                    return await self._run_single_pass_flow(page, id_card=id_card, password=password, trace=trace)
                return await self._run_standard_flow(page, id_card=id_card, password=password, trace=trace)
        except AppError as exc:
            raise self._apply_trace_to_error(exc, trace) from exc
        except Exception as exc:
            error = AppError("STATION-SYNC-UNKNOWN", f"鉴定站同步失败：{exc}", 502)
            raise self._apply_trace_to_error(error, trace) from exc

    async def get_exam_score(self, *, id_card: str, password: str, trace: StationSyncTraceCollector | None = None) -> dict[str, Any]:
        """Query exam score information from the station site."""
        trace = trace or StationSyncTraceCollector("exam-score")
        try:
            if not validate_id_card(id_card):
                raise AppError("STATION-SYNC-ID-CARD-INVALID", "身份证号格式错误", 400)
            if not password:
                raise AppError("STATION-SYNC-PASSWORD-EMPTY", "密码不能为空", 400)
            browser_manager = get_station_browser_manager()
            async with browser_manager.session() as session:
                page = session.page
                base_url = get_settings().station_sync_station_base_url.rstrip("/")
                await self._attach_debug_hooks(page, trace_label="exam-score", trace=trace)
                await trace.record_page_state(page, "open-exam-score-entry")
                await self._goto_station_page(page, f"{base_url}/cjcx", trace=trace)
                await trace.record_page_state(page, "exam-score-entry-opened")
                await page.wait_for_selector("img.code", timeout=max(30000, int(get_settings().station_sync_request_timeout_seconds) * 1000))
                await trace.record_page_state(page, "captcha-ready")
                return await self._run_score_flow(page, id_card=id_card, password=password, trace=trace)
        except AppError as exc:
            raise self._apply_trace_to_error(exc, trace) from exc
        except Exception as exc:
            error = AppError("STATION-SYNC-UNKNOWN", f"鉴定站同步失败：{exc}", 502)
            raise self._apply_trace_to_error(error, trace) from exc

    async def trace_exam_time_flow(self, *, id_card: str, password: str, is_single_pass: bool = False) -> dict[str, Any]:
        """Trace one exam-time flow and return the structured result."""
        trace = StationSyncTraceCollector("exam-time")
        try:
            payload = await self.get_exam_time(id_card=id_card, password=password, is_single_pass=is_single_pass, trace=trace)
            return {"payload": payload, "trace": trace.snapshot()}
        except AppError as exc:
            return {
                "payload": None,
                "trace": trace.snapshot(),
                "error": {"code": exc.code, "message": exc.message, "statusCode": exc.status_code, "details": exc.details},
            }

    async def trace_exam_score_flow(self, *, id_card: str, password: str) -> dict[str, Any]:
        """Trace one exam-score flow and return the structured result."""
        trace = StationSyncTraceCollector("exam-score")
        try:
            payload = await self.get_exam_score(id_card=id_card, password=password, trace=trace)
            return {"payload": payload, "trace": trace.snapshot()}
        except AppError as exc:
            return {
                "payload": None,
                "trace": trace.snapshot(),
                "error": {"code": exc.code, "message": exc.message, "statusCode": exc.status_code, "details": exc.details},
            }

    async def _goto_station_page(self, page, url: str, *, trace: StationSyncTraceCollector | None = None) -> None:
        """Open a station SPA page without waiting for network idle."""
        settings = get_settings()
        timeout_ms = max(30000, int(settings.station_sync_request_timeout_seconds) * 1000)
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                if trace is not None:
                    trace.record("action", f"goto {url}", attempt=attempt + 1)
                await page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                with suppress(PlaywrightTimeoutError):
                    await page.wait_for_load_state("load", timeout=timeout_ms)
                return
            except PlaywrightError as exc:
                last_error = exc
                if trace is not None:
                    trace.record_error("goto failed", url=url, attempt=attempt + 1, error=str(exc))
                if attempt < 2:
                    await page.wait_for_timeout(2000 * (attempt + 1))
        message = str(last_error or "鉴定站页面打开失败")
        if "ERR_NAME_NOT_RESOLVED" in message or "ERR_INTERNET_DISCONNECTED" in message:
            raise AppError("STATION-SYNC-NETWORK-UNAVAILABLE", f"鉴定站网络不可用：{message}", 502) from last_error
        raise AppError("STATION-SYNC-PAGE-OPEN-FAILED", f"鉴定站页面打开失败：{message}", 502) from last_error

    async def _run_score_flow(self, page, *, id_card: str, password: str, trace: StationSyncTraceCollector | None = None) -> dict[str, Any]:
        """Run the score query flow."""
        if trace is not None:
            await trace.record_page_state(page, "score-flow-started")
        inputs = await page.locator("input[type='text']").all()
        captcha_text = await self._read_image_captcha(page, calculate=False, trace=trace)
        await inputs[1].fill(captcha_text)
        await page.fill("input[placeholder='请输入身份证号']", id_card)
        await page.fill("input[placeholder='请输入报名系统登录密码']", password)
        await inputs[1].dispatch_event("input")
        response = await self._click_and_wait_for_response(page, "button.scor-search-btn", "checkExamUserScoreRecently", trace=trace)
        if not response.get("success"):
            message = str(response.get("msg") or "查询失败")
            if "验证码错误" in message:
                captcha_text = await self._read_image_captcha(page, calculate=False, trace=trace)
                await inputs[1].fill(captcha_text)
                response = await self._click_and_wait_for_response(page, "button.scor-search-btn", "checkExamUserScoreRecently", trace=trace)
            if not response.get("success"):
                raise AppError("STATION-SYNC-SCORE-FAILED", f"查询失败: {response.get('msg') or message}", 502)
        if trace is not None:
            trace.record("result", "score query returned", payload=response)
        data = (response.get("data") or [{}])[0]
        score_info = data.get("scoreInfo") or []
        learn = next((item for item in score_info if item.get("examType") == "技能"), None)
        theory = next((item for item in score_info if item.get("examType") == "理论"), None)
        return {
            "success": True,
            "message": "成绩查询成功",
            "learnGrade": self._score_value(learn.get("examDate"), learn.get("examScore")) if learn else None,
            "learnPass": self._score_pass(learn.get("examScore")) if learn else None,
            "learnAbsent": learn.get("examLack") if learn else None,
            "learnTime": format_exam_time(learn.get("examDate")) if learn and learn.get("examDate") else None,
            "theoryGrade": self._score_value(theory.get("examDate"), theory.get("examScore")) if theory else None,
            "theoryPass": self._score_pass(theory.get("examScore")) if theory else None,
            "theoryAbsent": theory.get("examLack") if theory else None,
            "theoryTime": format_exam_time(theory.get("examDate")) if theory and theory.get("examDate") else None,
        }

    async def _run_standard_flow(self, page, *, id_card: str, password: str, trace: StationSyncTraceCollector | None = None) -> dict[str, Any]:
        """Run the normal exam time query flow."""
        if trace is not None:
            await trace.record_page_state(page, "standard-flow-started")
        await page.fill("input[placeholder='请输入手机号码或身份证号']", id_card)
        await page.fill("input[placeholder='请输入账号密码']", password)
        response = await self._login_with_captcha_retry(page, trace=trace)
        if trace is not None:
            trace.record("result", "login response received", payload=response)
            await trace.record_page_state(page, "after-login-click")
        query_current = await self._try_request_with_response(page, "queryCurrPrepareSignUpInfo", trace_label="queryCurrPrepareSignUpInfo", trace=trace)
        if trace is not None:
            trace.record("result", "current signup response received", payload=query_current)
        show_list = self._usable_signup_records(self._response_list(query_current, "showList"))
        if not show_list:
            show_list = self._usable_signup_records(self._response_list(response, "prepareSignUpInfo"))
            if not show_list:
                if trace is not None:
                    await trace.record_page_state(page, "fallback-to-makeup-flow")
                return await self._check_sign_up_info(page, trace=trace)
        last = show_list[-1]
        if len(show_list) > 1:
            if last.get("shbz") and str(last.get("yspzt") or "").strip() != "2":
                return self._build_audit_rejection_payload(last)
            await page.wait_for_selector(".dialog .more-history")
            await page.locator(".dialog .more-history").last.locator(".el-button").click()
        signup_status = str(last.get("lczt") or "").strip()
        audit_status = str(last.get("ybmlczt") or "").strip()
        existing_exam_user_index = str(last.get("examUserIndex") or "").strip()
        if signup_status == "10" and str(last.get("yspzt") or "").strip() == "2":
            payload: dict[str, Any] = self._build_pre_registration_payload(last, existing_exam_user_index)
            index_info = await self._try_request_with_response(page, "queryCurrPrepareSignUpIndexInfo", trace_label="queryCurrPrepareSignUpIndexInfo", trace=trace)
            if index_info:
                exam_user_index = str((self._response_object(index_info).get("examUserIndex") or "")).strip()
                if exam_user_index:
                    payload["examUserIndex"] = exam_user_index
                    payload["message"] = f"报名成功, 预报名编号: {exam_user_index}"
            return payload
        if signup_status == "10" and audit_status == "10" and existing_exam_user_index:
            return self._build_pre_registration_payload(last, existing_exam_user_index)
        if last.get("shbz") and signup_status == "10":
            return self._build_audit_rejection_payload(last)
        if last.get("ybmlczt") == "50":
            theory_info = await self._try_request_with_response(page, "queryTheoryExamLevelPreselect", trace_label="queryTheoryExamLevelPreselect", trace=trace)
            if theory_info:
                theory_payload = self._parse_theory_preselect_payload(theory_info)
                if theory_payload.get("theoryTime") or theory_payload.get("learnTime"):
                    return {
                        "success": True,
                        "message": "查询成功",
                        "stationSignupStatus": str(last.get("lczt") or ""),
                        "stationAuditStatus": str(last.get("ybmlczt") or ""),
                        **theory_payload,
                    }
            raise AppError("STATION-SYNC-SIGNUP-STATUS-INVALID", f"预报名状态: {str(last.get('ybmlczt') or '')}", 409)
        if last.get("ybmlczt") == "60" or last.get("lczt") == "60":
            ticket_info = await self._try_request_with_response(page, "queryExamUserAdmissionTicketLevel", trace_label="queryExamUserAdmissionTicketLevel", trace=trace)
            if ticket_info:
                admission_payload = self._parse_admission_ticket_payload(ticket_info)
                if admission_payload.get("admissionTicketNo") or admission_payload.get("theoryTime") or admission_payload.get("learnTime"):
                    return {
                        "success": True,
                        "message": "查询成功",
                        "stationSignupStatus": str(last.get("lczt") or ""),
                        "stationAuditStatus": str(last.get("ybmlczt") or ""),
                        "examUserIndex": str(last.get("examUserIndex") or "").strip() or None,
                        **admission_payload,
                    }
            theory_info = await self._try_request_with_response(page, "queryTheoryExamLevelPreselect", trace_label="queryTheoryExamLevelPreselect", trace=trace)
            if theory_info:
                theory_payload = self._parse_theory_preselect_payload(theory_info)
                if theory_payload.get("theoryTime") or theory_payload.get("learnTime"):
                    return {
                        "success": True,
                        "message": "查询成功",
                        "stationSignupStatus": str(last.get("lczt") or ""),
                        "stationAuditStatus": str(last.get("ybmlczt") or ""),
                        "examUserIndex": str(last.get("examUserIndex") or "").strip() or None,
                        **theory_payload,
                    }
            raise AppError("STATION-SYNC-SIGNUP-STATUS-INVALID", f"预报名状态: {str(last.get('ybmlczt') or last.get('lczt') or '')}", 409)
        raise AppError("STATION-SYNC-SIGNUP-STATUS-INVALID", f"预报名状态: {str(last.get('ybmlczt') or last.get('lczt') or '')}", 409)

    async def _run_single_pass_flow(self, page, *, id_card: str, password: str, trace: StationSyncTraceCollector | None = None) -> dict[str, Any]:
        """Login and run the single-pass make-up exam flow."""
        await page.fill("input[placeholder='请输入手机号码或身份证号']", id_card)
        await page.fill("input[placeholder='请输入账号密码']", password)
        await self._login_with_captcha_retry(page, trace=trace)
        return await self._check_sign_up_info(page, trace=trace)

    async def _login_with_captcha_retry(self, page, *, trace: StationSyncTraceCollector | None = None) -> dict[str, Any]:
        """Submit login form with captcha retry."""
        response: dict[str, Any] = {}
        captcha_src = ""
        for attempt in range(3):
            if trace is not None:
                await trace.record_page_state(page, f"login-attempt-{attempt + 1}-start")
            await self._read_login_captcha(page, previous_src=captcha_src if attempt else None, trace=trace)
            captcha_src = await page.locator("img.code").get_attribute("src") or captcha_src
            response = await self._click_and_wait_for_response(page, "button.login-btn", "doLoginForSignUp", trace=trace)
            if trace is not None:
                trace.record("result", "login response received", attempt=attempt + 1, payload=response)
            if response.get("success"):
                return response
            message = str(response.get("msg") or "登录失败")
            if "验证码" not in message:
                raise AppError("STATION-SYNC-LOGIN-FAILED", message, 502)
        raise AppError("STATION-SYNC-LOGIN-FAILED", response.get("msg") or "登录失败", 502)

    async def _check_sign_up_info(self, page, *, trace: StationSyncTraceCollector | None = None) -> dict[str, Any]:
        """Handle the make-up exam flow after login."""
        if trace is not None:
            await trace.record_page_state(page, "makeup-flow-started")
        history = (await self._click_and_wait_for_response(page, ".per-heaner-nav div", "getHistoryExamPlanConformMakeupList", trace_label="getHistoryExamPlanConformMakeupList", has_text="补考报名", trace=trace)).get("data") or []
        if history:
            if not history[0].get("auditstate"):
                raise AppError("STATION-SYNC-MAKEUP-REJECTED", "补考未报名", 409)
            makeup_list = self._response_list(
                await self._click_and_wait_for_response(page, ".per-main .el-button", "getMakeupExamPlanRecord", trace_label="getMakeupExamPlanRecord", trace=trace)
            )
            if not makeup_list:
                raise AppError("STATION-SYNC-MAKEUP-EMPTY", "未查询到补考计划", 409)
            makeup = makeup_list[0]
            if makeup.get("lczt") == "60":
                ticket = await self._try_request_with_response(page, "queryExamUserAdmissionTicketLevel", trace_label="queryExamUserAdmissionTicketLevel", trace=trace)
                if ticket:
                    admission_payload = self._parse_admission_ticket_payload(ticket)
                    if admission_payload.get("admissionTicketNo") or admission_payload.get("admissionExamTime"):
                        return {
                            "success": True,
                            "message": "查询成功",
                            "isMakeup": True,
                            **admission_payload,
                        }
                theory_info = await self._try_request_with_response(page, "queryTheoryExamLevelPreselect", trace_label="queryTheoryExamLevelPreselect", trace=trace)
                registration_info = await self._try_request_with_response(page, "queryRegistrationPlanLevel", trace_label="queryRegistrationPlanLevel", trace=trace)
                if theory_info:
                    theory_payload = self._parse_theory_preselect_payload(theory_info)
                    if theory_payload.get("theoryTime") or theory_payload.get("learnTime"):
                        is_skill = False
                        registration = self._response_object(registration_info) if registration_info else {}
                        is_skill = "技能" in str(registration.get("examinationType") or "")
                        return {
                            "success": True,
                            "message": "查询成功",
                            "isMakeup": True,
                            "type": 2 if is_skill else 1,
                            **theory_payload,
                        }
                raise AppError("STATION-SYNC-NO-EXAM-TIME", "未选择考试时间", 409)
        raise AppError("STATION-SYNC-EXAM-EMPTY", "未查询到考试信息", 409)

    def _build_audit_rejection_payload(self, record: dict[str, Any]) -> dict[str, Any]:
        """Build a structured payload for rejected audit results."""
        remark = str(record.get("shbz") or "").strip()
        message = f"资料审核未通过, 审核备注: {remark}" if remark else "资料审核未通过"
        return {
            "success": True,
            "message": message,
            "stationSignupStatus": str(record.get("lczt") or ""),
            "stationAuditStatus": str(record.get("ybmlczt") or ""),
            "registrationStatus": "REJECTED",
            "auditRemark": remark or None,
        }

    def _build_pre_registration_payload(self, record: dict[str, Any], exam_user_index: str | None = None) -> dict[str, Any]:
        """Build a structured payload for accepted pre-registration results."""
        pre_registration_no = (exam_user_index or str(record.get("examUserIndex") or "")).strip()
        payload: dict[str, Any] = {
            "success": True,
            "message": f"报名成功, 预报名编号: {pre_registration_no}" if pre_registration_no else "报名成功",
            "stationSignupStatus": str(record.get("lczt") or ""),
            "stationAuditStatus": str(record.get("ybmlczt") or ""),
        }
        if pre_registration_no:
            payload["examUserIndex"] = pre_registration_no
        return payload

    async def _read_login_captcha(self, page, *, previous_src: str | None = None, trace: StationSyncTraceCollector | None = None) -> str:
        """Read and fill the login captcha."""
        return await self._read_image_captcha(page, calculate=True, previous_src=previous_src, trace=trace)

    async def _read_image_captcha(self, page, *, calculate: bool, previous_src: str | None = None, trace: StationSyncTraceCollector | None = None) -> str:
        """Read captcha image from page and recognize it."""
        locator = page.locator("img.code")
        await locator.wait_for(state="visible", timeout=10000)
        src = await locator.get_attribute("src") or ""
        if previous_src and src == previous_src:
            await locator.click()
            src = await locator.get_attribute("src") or ""
        if not src.startswith("data:image") or (previous_src and src == previous_src):
            await page.wait_for_function(
                """(prev) => {
                    const el = document.querySelector('img.code');
                    const src = el && el.getAttribute('src');
                    return src && src.startsWith('data:image') && src !== prev;
                }""",
                arg=previous_src or src,
                timeout=5000,
            )
        captcha_src = await locator.get_attribute("src")
        if not captcha_src or not captcha_src.startswith("data:image"):
            raise AppError("STATION-SYNC-CAPTCHA-EMPTY", "验证码图片获取失败", 502)
        if trace is not None:
            trace.record("captcha", "captcha captured", calculate=calculate, sourceLength=len(captcha_src), pageUrl=getattr(page, "url", None))
        text = await asyncio.to_thread(calculate_captcha if calculate else recognize_captcha, captcha_src)
        if calculate:
            await page.fill("input[placeholder='请输入验证码']", text)
        else:
            inputs = await page.locator("input[type='text']").all()
            await inputs[1].fill(text)
        return text

    async def _wait_for_response(self, page, keyword: str, *, trace_label: str | None = None, trace: StationSyncTraceCollector | None = None) -> dict[str, Any]:
        """Wait for one matching JSON response."""
        timeout_ms = max(10000, int(get_settings().station_sync_request_timeout_seconds) * 1000)
        if trace is not None:
            trace.record("wait", f"waiting for {keyword}", timeoutMs=timeout_ms, traceLabel=trace_label)
        try:
            async with page.expect_response(lambda res: keyword in res.url and res.status == 200, timeout=timeout_ms) as response_info:
                pass
        except PlaywrightTimeoutError as exc:
            if trace is not None:
                trace.record_error("response wait timeout", keyword=keyword, traceLabel=trace_label, error=str(exc))
            raise AppError("STATION-SYNC-RESPONSE-TIMEOUT", f"等待接口超时：{keyword}", 502) from exc
        response = await response_info.value
        data = await self._read_response_json(response, trace_label=trace_label or keyword, trace=trace)
        if isinstance(data, dict):
            return data
        raise AppError("STATION-SYNC-RESPONSE-INVALID", "接口返回格式异常", 502)

    async def _click_and_wait_for_response(self, page, selector: str, keyword: str, **locator_kwargs: Any) -> dict[str, Any]:
        """Click one selector and wait for the matching response in the same async window."""
        trace_label = locator_kwargs.pop("trace_label", None)
        trace = locator_kwargs.pop("trace", None)
        timeout_ms = max(10000, int(get_settings().station_sync_request_timeout_seconds) * 1000)
        if trace is not None:
            trace.record("action", f"click {selector}", keyword=keyword, traceLabel=trace_label)
        try:
            async with page.expect_response(lambda res: keyword in res.url and res.status == 200, timeout=timeout_ms) as response_info:
                await page.locator(selector, **locator_kwargs).click()
        except PlaywrightTimeoutError as exc:
            if trace is not None:
                trace.record_error("click wait timeout", selector=selector, keyword=keyword, traceLabel=trace_label, error=str(exc))
            raise AppError("STATION-SYNC-RESPONSE-TIMEOUT", f"等待接口超时：{keyword}", 502) from exc
        response = await response_info.value
        data = await self._read_response_json(response, trace_label=trace_label or keyword, trace=trace)
        if isinstance(data, dict):
            return data
        raise AppError("STATION-SYNC-RESPONSE-INVALID", "接口返回格式异常", 502)

    async def _request_with_response(self, page, selector: str | None, keyword: str, **locator_kwargs: Any) -> dict[str, Any]:
        """Wait for one matching response, optionally by clicking a selector first."""
        if selector is None:
            return await self._wait_for_response(page, keyword, trace_label=locator_kwargs.pop("trace_label", None), trace=locator_kwargs.pop("trace", None))
        return await self._click_and_wait_for_response(page, selector, keyword, **locator_kwargs)

    async def _try_request_with_response(self, page, keyword: str, *, trace_label: str | None = None, trace: StationSyncTraceCollector | None = None) -> dict[str, Any] | None:
        """Try to read one response and return None when the upstream call is absent."""
        with suppress(Exception):
            return await self._request_with_response(page, None, keyword, trace_label=trace_label, trace=trace)
        return None

    async def _try_task_result(self, task: asyncio.Task, *, trace_label: str | None = None, trace: StationSyncTraceCollector | None = None) -> dict[str, Any] | None:
        """Return one response task result without bubbling optional endpoint failures."""
        with suppress(Exception):
            data = await task
            return data if isinstance(data, dict) else None
        if trace is not None:
            trace.record("result", "optional response task absent", traceLabel=trace_label)
        return None

    async def _try_admission_payload_from_task(self, task: asyncio.Task, *, wait_seconds: float, trace: StationSyncTraceCollector | None = None) -> dict[str, Any] | None:
        """Try to convert an already requested admission-ticket response into sync payload."""
        try:
            ticket_info = await asyncio.wait_for(asyncio.shield(task), timeout=wait_seconds)
        except (asyncio.TimeoutError, Exception):
            return None
        admission_payload = self._parse_admission_ticket_payload(ticket_info)
        if not (admission_payload.get("admissionTicketNo") or admission_payload.get("theoryTime") or admission_payload.get("learnTime")):
            return None
        if trace is not None:
            trace.record("result", "admission ticket response captured automatically", payload=admission_payload)
        return {
            "success": True,
            "message": "查询成功",
            "stationSignupStatus": "60",
            "stationAuditStatus": "60",
            **admission_payload,
        }

    async def _attach_debug_hooks(self, page, *, trace_label: str, trace: StationSyncTraceCollector | None = None) -> None:
        """Attach lightweight trace hooks for upstream request debugging."""
        if getattr(page, "_station_debug_hooks_attached", False):
            return
        page._station_debug_hooks_attached = True  # type: ignore[attr-defined]

        def _should_trace_request(request) -> bool:
            resource_type = getattr(request, "resource_type", None)
            if resource_type in {"image", "stylesheet", "font", "media", "manifest"}:
                return False
            url = str(getattr(request, "url", "") or "")
            return any(keyword in url for keyword in ("query", "login", "doLogin", "getHistory", "getMakeup", "checkExam", "prepareSignUp", "admission"))

        async def log_request(request) -> None:
            if not _should_trace_request(request):
                return
            if trace is not None:
                trace.record_request(request)
            try:
                post_data = request.post_data or ""
            except Exception:
                post_data = ""
            print(f"[station-sync:{trace_label}] request {request.method} {request.url} payload={post_data[:1000]}")

        async def log_response(response) -> None:
            request = getattr(response, "request", None)
            if request is not None and not _should_trace_request(request):
                return
            if trace is not None:
                trace.record_response(response)
            print(f"[station-sync:{trace_label}] response {response.status} {response.url}")

        async def log_request_failed(request) -> None:
            if not _should_trace_request(request):
                return
            if trace is not None:
                trace.record(
                    "requestfailed",
                    getattr(request, "url", ""),
                    url=getattr(request, "url", None),
                    method=getattr(request, "method", None),
                    resourceType=getattr(request, "resource_type", None),
                )

        async def log_console_message(msg) -> None:
            message_type = getattr(msg, "type", "log")
            if callable(message_type):
                message_type = message_type()
            message_text = getattr(msg, "text", "")
            if callable(message_text):
                message_text = message_text()
            message_location = getattr(msg, "location", {})
            if callable(message_location):
                message_location = message_location()
            if trace is not None:
                trace.record(
                    "console",
                    str(message_type),
                    text=_trim_text(str(message_text), 1000),
                    location=_trace_value(message_location),
                )

        async def log_page_error(exc) -> None:
            if trace is not None:
                trace.record("pageerror", str(exc), error=str(exc))

        async def log_frame_navigated(frame) -> None:
            if trace is not None:
                trace.record(
                    "navigated",
                    getattr(frame, "url", ""),
                    url=getattr(frame, "url", None),
                    pageUrl=getattr(page, "url", None),
                )

        async def safe_log_request_failed(request) -> None:
            await log_request_failed(request)

        async def safe_log_console_message(msg) -> None:
            await log_console_message(msg)

        async def safe_log_page_error(exc) -> None:
            await log_page_error(exc)

        async def safe_log_frame_navigated(frame) -> None:
            await log_frame_navigated(frame)

        page.on("request", lambda request: asyncio.create_task(log_request(request)))
        page.on("response", lambda response: asyncio.create_task(log_response(response)))
        page.on("requestfailed", lambda request: asyncio.create_task(safe_log_request_failed(request)))
        page.on("console", lambda msg: asyncio.create_task(safe_log_console_message(msg)))
        page.on("pageerror", lambda exc: asyncio.create_task(safe_log_page_error(exc)))
        page.on("framenavigated", lambda frame: asyncio.create_task(safe_log_frame_navigated(frame)))

    async def _read_response_json(self, response, *, trace_label: str, trace: StationSyncTraceCollector | None = None) -> dict[str, Any] | list[Any] | Any:
        """Read and log one response body for debugging."""
        try:
            data = await response.json()
        except Exception as exc:
            text = await response.text()
            if trace is not None:
                trace.record_error("response body decode failed", url=response.url, error=str(exc), text=_trim_text(text, 1000))
            print(f"[station-sync:{trace_label}] response-body-error url={response.url} error={exc} text={text[:1000]}")
            raise
        if trace is not None:
            trace.record_body(response.url, data)
        print(f"[station-sync:{trace_label}] response-json url={response.url} body={str(data)[:1000]}")
        return data

    def _apply_trace_to_error(self, error: AppError, trace: StationSyncTraceCollector | None) -> AppError:
        """Attach trace details to one app error."""
        if trace is None:
            return error
        details = dict(error.details or {})
        details.setdefault("trace", trace.snapshot())
        error.details = details
        return error

    def _response_object(self, response: dict[str, Any] | list[Any] | Any | None) -> dict[str, Any]:
        """Normalize one station response into a dict."""
        if not isinstance(response, dict):
            return {}
        data = response.get("data")
        if isinstance(data, dict):
            return data
        if isinstance(data, list) and data:
            first = data[0]
            return first if isinstance(first, dict) else {}
        return response if "data" not in response else {}

    def _response_list(self, response: dict[str, Any] | list[Any] | Any | None, key: str | None = None) -> list[dict[str, Any]]:
        """Normalize one station response into a list of dict rows."""
        if isinstance(response, list):
            return [item for item in response if isinstance(item, dict)]
        if not isinstance(response, dict):
            return []
        data = response.get("data")
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            if key and isinstance(data.get(key), list):
                return [item for item in data.get(key) if isinstance(item, dict)]
            if key and isinstance(data.get(key), dict):
                item = data.get(key)
                return [item] if isinstance(item, dict) else []
            for candidate_key in ("list", "rows", "showList", "subject"):
                candidate = data.get(candidate_key)
                if isinstance(candidate, list):
                    return [item for item in candidate if isinstance(item, dict)]
            if key and key in {"prepareSignUpInfo"}:
                candidate = data.get(key)
                if isinstance(candidate, dict):
                    return [candidate]
        if key and isinstance(response.get(key), list):
            return [item for item in response.get(key) if isinstance(item, dict)]
        if key and isinstance(response.get(key), dict):
            candidate = response.get(key)
            return [candidate] if isinstance(candidate, dict) else []
        return []

    def _usable_signup_records(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return signup records that include an actionable station status."""
        usable: list[dict[str, Any]] = []
        for record in records:
            has_prepare_signup = str(record.get("hasPrepareSignUp") or "").strip()
            has_status = any(
                str(record.get(key) or "").strip()
                for key in ("lczt", "ybmlczt", "shbz", "examUserIndex")
            )
            if has_prepare_signup == "2" and not has_status:
                continue
            if has_status or has_prepare_signup != "2":
                usable.append(record)
        return usable

    def _parse_theory_preselect_payload(self, response: dict[str, Any]) -> dict[str, Any]:
        """Parse theory preselect response into sync payload fields."""
        data = response.get("data") or []
        if isinstance(data, dict):
            data = data.get("list") or data.get("rows") or data.get("showList") or [data]
        chosen = next((item for item in data if str((item or {}).get("choiceStatus")) == "1"), None)
        if not chosen and data:
            chosen = data[0]
        if not isinstance(chosen, dict):
            return {}
        theory_time = format_exam_time(chosen.get("startDate") or chosen.get("examDate") or chosen.get("time"))
        learn_time = {"time": theory_time["time"], "timeQuan": "下午" if theory_time["timeQuan"] == "上午" else "上午"} if theory_time.get("time") else None
        return {
            "theoryTime": theory_time if theory_time.get("time") else None,
            "learnTime": learn_time,
            "examSite": str(chosen.get("spotName") or chosen.get("place") or "").strip() or None,
            "examAddress": str(chosen.get("spotAddress") or chosen.get("address") or "").strip() or None,
        }

    def _parse_admission_ticket_payload(self, response: dict[str, Any]) -> dict[str, Any]:
        """Parse admission ticket response into sync payload fields."""
        data = self._response_object(response)
        if not isinstance(data, dict):
            return {}
        subjects = data.get("subject") or data.get("subjects") or []
        if isinstance(subjects, dict):
            subjects = [subjects]
        if not subjects:
            subjects = self._response_list({"data": data}, "subject")
        theory = next((item for item in subjects if str((item or {}).get("type") or (item or {}).get("subjectType")) in {"1", "THEORY"}), None)
        skill = next((item for item in subjects if str((item or {}).get("type") or (item or {}).get("subjectType")) in {"2", "SKILL"}), None)
        theory_time = format_exam_time(theory.get("examinationDate") or theory.get("examTime") or theory.get("startDate")) if isinstance(theory, dict) else None
        learn_time = format_exam_time(skill.get("examinationDate") or skill.get("examTime") or skill.get("startDate")) if isinstance(skill, dict) else None
        admission_ticket_no = str(
            data.get("admissionTicketNo")
            or data.get("admissionTicketNumber")
            or data.get("ticketNo")
            or data.get("examUserIndex")
            or data.get("admission_no")
            or ""
        ).strip() or None
        exam_site = str(data.get("examSite") or data.get("spotName") or data.get("siteName") or data.get("site") or "").strip() or None
        exam_address = str(data.get("examAddress") or data.get("spotAddress") or data.get("address") or data.get("examSiteAddress") or "").strip() or None
        payload: dict[str, Any] = {
            "admissionTicketNo": admission_ticket_no,
            "examSite": exam_site,
            "examAddress": exam_address,
        }
        if theory_time and theory_time.get("time"):
            payload["theoryTime"] = theory_time
        if learn_time and learn_time.get("time"):
            payload["learnTime"] = learn_time
        if data.get("examTime") and "theoryTime" not in payload and "learnTime" not in payload:
            formatted = format_exam_time(str(data.get("examTime")))
            if formatted.get("time"):
                payload["theoryTime"] = formatted
        if not payload.get("admissionTicketNo") and data.get("subject"):
            payload["admissionTicketNo"] = str(data.get("subject")[0].get("admissionTicketNumber") or "").strip() or None
        return payload

    def _score_value(self, exam_date: Any, exam_score: Any) -> float | None:
        """Convert one score field into local numeric output."""
        if not exam_date:
            return None
        if exam_score in (None, ""):
            return None
        try:
            return float(exam_score)
        except (TypeError, ValueError):
            return None

    def _score_pass(self, exam_score: Any) -> int | None:
        """Convert one station score field into a pass flag."""
        if exam_score in (None, ""):
            return None
        try:
            return 1 if float(exam_score) > 60 else 0
        except (TypeError, ValueError):
            return None


_SERVICE: StationSyncService | None = None


def get_station_sync_service() -> StationSyncService:
    """Return singleton station sync service."""
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = StationSyncService()
    return _SERVICE
