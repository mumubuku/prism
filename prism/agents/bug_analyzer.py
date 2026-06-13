import json

from prism.models.config import PrismConfig
from prism.models.schemas import PrismState, BugReport, Severity
from prism.prompts import BUG_ANALYZER_SYSTEM, BUG_ANALYZER_USER
from prism.utils.llm_caller import LLMCaller


class BugAnalyzerAgent:

    def __init__(self, config: PrismConfig, llm_caller: LLMCaller | None = None):
        self.config = config
        self.llm_caller = llm_caller
        if llm_caller is None and config.llm.api_key:
            self.llm_caller = LLMCaller(config)

    def analyze(self, state: PrismState) -> PrismState:
        if self.config.verbose:
            print("\n" + "=" * 60)
            print("Phase 4: 分析测试结果，发现逻辑问题")
            print("=" * 60)

        bug_reports = []

        failed_executions = []
        for report in state.test_reports:
            for execution in report.executions:
                if not execution.passed:
                    failed_executions.append(execution)

        chain_failures = []
        chain_assertion_failures = []
        if state.chain_executions:
            for ce in state.chain_executions:
                if not ce.passed:
                    chain_failures.append(ce)
                    bug_reports.append(BugReport(
                        title=f"链路测试失败: {ce.chain_name}",
                        severity=Severity.HIGH,
                        description=ce.error_message or "链路执行失败",
                        api_endpoint="chain",
                        expected_behavior="所有链路步骤应通过",
                        actual_behavior=ce.error_message or "步骤执行失败",
                        confidence=0.7,
                    ))

                    for sr in ce.step_results:
                        if not sr.passed and sr.response:
                            actual_code = sr.response.status_code
                            actual_body = sr.response.body if isinstance(sr.response.body, dict) else {}
                            detail_msg = actual_body.get("detail", actual_body.get("message", ""))
                            severity = Severity.HIGH
                            if actual_code == 200:
                                severity = Severity.CRITICAL

                            bug_reports.append(BugReport(
                                title=f"异常行为: {sr.test_case_name}",
                                severity=severity,
                                description=f"期望HTTP {sr.error_message or '409'}, 实际HTTP {actual_code}. {detail_msg}",
                                api_endpoint=sr.request.url if sr.request else "",
                                expected_behavior=sr.error_message or "应返回409 Conflict",
                                actual_behavior=f"HTTP {actual_code}: {detail_msg or str(actual_body)[:200]}",
                                request_detail=json.dumps(sr.request.body, ensure_ascii=False) if sr.request and sr.request.body else "",
                                response_detail=json.dumps(actual_body, ensure_ascii=False)[:500] if isinstance(actual_body, dict) else str(actual_body)[:200],
                                confidence=0.85 if actual_code == 200 else 0.7,
                            ))

                for ar in ce.state_assertion_results:
                    if not ar.get("passed", True):
                        chain_assertion_failures.append(ar)
                        bug_reports.append(BugReport(
                            title=f"状态断言失败: {ar.get('assertion', '')}",
                            severity=Severity.HIGH,
                            description=ar.get("detail", ""),
                            api_endpoint="chain",
                            expected_behavior=ar.get("assertion", ""),
                            actual_behavior=ar.get("detail", ""),
                            confidence=0.8,
                        ))

        if failed_executions or chain_assertion_failures:
            if self.config.verbose:
                print(f"  发现 {len(failed_executions)} 个失败测试, {len(chain_assertion_failures)} 个链路断言失败，开始分析...")
            bug_reports.extend(self._analyze_with_llm(state, failed_executions))

        if not bug_reports and not failed_executions:
            if self.config.verbose:
                print("  所有测试通过，未发现逻辑问题")

        state.bug_reports = bug_reports
        state.current_phase = "bug_analysis_complete"

        if self.config.verbose and bug_reports:
            by_severity = {}
            for b in bug_reports:
                by_severity[b.severity.value] = by_severity.get(b.severity.value, 0) + 1
            print(f"\n  发现问题: {len(bug_reports)} 个")
            for sev, count in sorted(by_severity.items()):
                icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢", "info": "ℹ️"}.get(sev, "❓")
                print(f"    {icon} {sev}: {count}")
            for b in bug_reports[:5]:
                print(f"    - [{b.severity.value}] {b.title}")

        return state

    def _analyze_with_llm(self, state: PrismState, failed: list) -> list[BugReport]:
        endpoints_summary = self._format_endpoints(state)
        test_results = self._format_test_results(state)
        failed_details = self._format_failed_details(failed)

        if not self.llm_caller:
            return self._generate_rule_based_bug_reports(state, failed)

        prompt = BUG_ANALYZER_USER.replace("{endpoints_summary}", endpoints_summary).replace("{test_results}", test_results).replace("{failed_details}", failed_details)

        try:
            response = self.llm_caller.invoke(BUG_ANALYZER_SYSTEM, prompt)
            return self._parse_bug_reports(response)
        except Exception as e:
            if self.config.verbose:
                print(f"  [BugAnalyzer] LLM analysis failed: {e}")
            return self._generate_rule_based_bug_reports(state, failed)

    def _format_endpoints(self, state: PrismState) -> str:
        if not state.code_analysis:
            return "No endpoint data"
        lines = []
        for ep in state.code_analysis.endpoints:
            lines.append(f"- [{ep.method.value}] {ep.path}: {ep.description}")
            for rule in ep.business_rules[:3]:
                lines.append(f"  Rule: {rule}")
        return "\n".join(lines)

    def _format_test_results(self, state: PrismState) -> str:
        lines = []
        for report in state.test_reports:
            lines.append(f"Suite: {report.suite_name} - Total: {report.total}, Passed: {report.passed}, Failed: {report.failed}")
            for ex in report.executions:
                status = "PASS" if ex.passed else "FAIL"
                lines.append(f"  [{status}] {ex.test_case_name}")
                if ex.response:
                    lines.append(f"    HTTP {ex.response.status_code}")
        return "\n".join(lines)

    def _format_failed_details(self, failed: list) -> str:
        lines = []
        for ex in failed:
            lines.append(f"Test: {ex.test_case_name}")
            if ex.request:
                lines.append(f"  Request: {ex.request.method} {ex.request.url}")
                if ex.request.body:
                    lines.append(f"  Body: {json.dumps(ex.request.body, ensure_ascii=False)[:500]}")
            if ex.response:
                lines.append(f"  Response: HTTP {ex.response.status_code}")
                if ex.response.body:
                    body_str = json.dumps(ex.response.body, ensure_ascii=False) if isinstance(ex.response.body, dict) else str(ex.response.body)
                    lines.append(f"  Body: {body_str[:500]}")
            if ex.error_message:
                lines.append(f"  Error: {ex.error_message}")
            for ar in ex.assertion_results:
                if not ar.get("passed", True):
                    lines.append(f"  Assertion Failed: {ar.get('assertion', '')} - {ar.get('detail', '')}")
            lines.append("")
        return "\n".join(lines)

    def _parse_bug_reports(self, response: str) -> list[BugReport]:
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0]

            data = json.loads(json_str.strip())
            if not isinstance(data, list):
                data = [data]

            reports = []
            for b in data:
                try:
                    severity_str = b.get("severity", "medium").lower()
                    try:
                        severity = Severity(severity_str)
                    except ValueError:
                        severity = Severity.MEDIUM

                    reports.append(BugReport(
                        title=b.get("title", "Unknown bug"),
                        severity=severity,
                        description=b.get("description", ""),
                        api_endpoint=b.get("api_endpoint", ""),
                        request_detail=b.get("request_detail", ""),
                        expected_behavior=b.get("expected_behavior", ""),
                        actual_behavior=b.get("actual_behavior", ""),
                        response_detail=b.get("response_detail", ""),
                        suggested_fix=b.get("suggested_fix"),
                        confidence=float(b.get("confidence", 0.5)),
                        related_test_id=b.get("related_test_id", ""),
                    ))
                except Exception:
                    continue

            return reports

        except (json.JSONDecodeError, KeyError):
            return []

    def _generate_rule_based_bug_reports(self, state: PrismState, failed: list) -> list[BugReport]:
        reports = []

        for ex in failed:
            detail = ex.error_message or "Test failed"
            if ex.response:
                detail += f" [HTTP {ex.response.status_code}]"

            severity = Severity.MEDIUM
            title = f"Test failure: {ex.test_case_name}"

            if ex.response and ex.response.status_code == 500:
                severity = Severity.HIGH
                title = f"Server error on {ex.test_case_name}"
            elif ex.response and ex.response.status_code == 409:
                severity = Severity.MEDIUM
                title = f"State conflict on {ex.test_case_name}"

            if ex.request and ex.request.body:
                body = ex.request.body
                if isinstance(body, dict):
                    for key in ("days", "amount", "quantity", "leaveDays"):
                        if key in body and isinstance(body[key], (int, float)):
                            if body[key] <= 0:
                                severity = Severity.LOW
                                title = f"Boundary: negative/zero value for {key} not rejected"

            reports.append(BugReport(
                title=title,
                severity=severity,
                description=detail,
                api_endpoint=ex.request.url if ex.request else "",
                request_detail=json.dumps(ex.request.body, ensure_ascii=False) if ex.request and ex.request.body else "",
                expected_behavior="Test should pass",
                actual_behavior=detail,
                confidence=0.6,
            ))

        return reports

    def _generate_basic_bug_reports(self, failed: list) -> list[BugReport]:
        reports = []
        for ex in failed:
            detail = ex.error_message or "Test failed"
            if ex.response:
                detail += f" [HTTP {ex.response.status_code}]"

            reports.append(BugReport(
                title=f"Test failure: {ex.test_case_name}",
                severity=Severity.MEDIUM,
                description=detail,
                api_endpoint=ex.request.url if ex.request else "",
                request_detail=json.dumps(ex.request.body, ensure_ascii=False) if ex.request and ex.request.body else "",
                expected_behavior="Test should pass",
                actual_behavior=detail,
                confidence=0.6,
            ))
        return reports
