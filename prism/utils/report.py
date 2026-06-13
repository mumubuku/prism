from pathlib import Path
from datetime import datetime
from prism.models.schemas import PrismState, Severity


class ReportGenerator:

    def generate(self, state: PrismState, output_path: Path | str | None = None) -> str:
        report = self._build(state)
        if output_path:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(report, encoding="utf-8")
        return report

    def _build(self, state: PrismState) -> str:
        sections = [
            self._header(),
            self._project_overview(state),
            self._api_endpoints(state),
            self._chain_links(state),
            self._chain_execution_results(state),
            self._test_design(state),
            self._test_results(state),
            self._bug_reports(state),
            self._footer(),
        ]
        return "\n\n".join(sections)

    def _header(self) -> str:
        return f"""# Prism 分析报告

> 棱镜折射，照见隐藏的逻辑缺陷

生成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

---"""

    def _project_overview(self, state: PrismState) -> str:
        if not state.code_analysis:
            return "## 项目概览\n\n无数据"

        ca = state.code_analysis
        total_tests = sum(len(s.test_cases) for s in state.test_suites)
        total_passed = sum(r.passed for r in state.test_reports) if state.test_reports else 0
        total_failed = sum(r.failed for r in state.test_reports) if state.test_reports else 0

        overview = f"""## 项目概览

| 指标 | 数值 |
|------|------|
| 源文件数 | {len(ca.files)} |
| API端点数 | {len(ca.endpoints)} |
| 内部调用链 | {len(ca.call_chains)} |
| 模块数 | {len(ca.modules)} |
| 测试用例总数 | {total_tests} |
| 测试通过 | {total_passed} |
| 测试失败 | {total_failed} |
| 发现问题 | {len(state.bug_reports)} |
| 迭代次数 | {state.iteration} |"""

        if ca.modules:
            overview += "\n\n### 模块概览\n\n"
            overview += "| 模块 | Controllers | Services | Endpoints | 依赖 |\n"
            overview += "|------|-------------|----------|-----------|------|\n"
            for mod_name, mod_info in ca.modules.items():
                deps = ", ".join(mod_info.depends_on) if mod_info.depends_on else "-"
                overview += f"| {mod_name} | {len(mod_info.controllers)} | {len(mod_info.services)} | {len(mod_info.endpoints)} | {deps} |\n"

        if ca.call_chains:
            overview += "\n\n### 内部调用链\n\n"
            for cc in ca.call_chains[:10]:
                overview += f"- **{cc.entry_method}**: {', '.join(cc.calls[:5])}\n"
                if cc.dao_calls:
                    overview += f"  DAO: {', '.join(cc.dao_calls[:3])}\n"
                if cc.cross_module_calls:
                    overview += f"  跨模块: {', '.join(cc.cross_module_calls)}\n"

        return overview

    def _api_endpoints(self, state: PrismState) -> str:
        if not state.code_analysis or not state.code_analysis.endpoints:
            return "## API端点\n\n未发现API端点"

        lines = ["## API端点\n"]
        lines.append("| 方法 | 路径 | 名称 | 参数数 | 业务规则 |")
        lines.append("|------|------|------|--------|----------|")

        for ep in state.code_analysis.endpoints:
            rules = "; ".join(ep.business_rules[:2]) if ep.business_rules else "-"
            lines.append(f"| {ep.method.value} | `{ep.path}` | {ep.name} | {len(ep.parameters)} | {rules[:60]} |")

        return "\n".join(lines)

    def _chain_links(self, state: PrismState) -> str:
        if not state.chain_links:
            return "## 业务链路\n\n未生成业务链路"

        lines = ["## 业务链路\n"]
        lines.append(f"共识别 **{len(state.chain_links)}** 条业务链路\n")

        for chain in state.chain_links:
            lines.append(f"### {chain.name}\n")
            lines.append(f"> {chain.description}\n")
            lines.append(f"**业务流程**: {chain.business_flow}\n")
            lines.append("\n| 步骤 | 操作 | 接口 | 请求体 | 断言 |")
            lines.append("|------|------|------|--------|------|")

            for step in chain.steps:
                body_str = ""
                if step.body:
                    items = []
                    for k, v in step.body.items():
                        if isinstance(v, str) and v.startswith("$"):
                            items.append(f"{k}=*引用*")
                        else:
                            items.append(f"{k}={v}")
                    body_str = ", ".join(items)
                    if len(body_str) > 60:
                        body_str = body_str[:57] + "..."

                assertions_str = "; ".join(step.assertions) if step.assertions else "-"
                if len(assertions_str) > 50:
                    assertions_str = assertions_str[:47] + "..."

                lines.append(
                    f"| {step.step_order} | {step.name} | "
                    f"{step.method.value} `{step.url}` | "
                    f"{body_str or '-'} | {assertions_str} |"
                )

            if chain.state_assertions:
                lines.append("\n**跨步骤断言**:\n")
                for sa in chain.state_assertions:
                    lines.append(f"- {sa}")

            lines.append(f"\n优先级: {chain.priority}/10\n")

        return "\n".join(lines)

    def _chain_execution_results(self, state: PrismState) -> str:
        if not state.chain_executions:
            return "## 链路执行结果\n\n未执行链路测试"

        lines = ["## 链路执行结果\n"]

        total_chains = len(state.chain_executions)
        passed_chains = sum(1 for ce in state.chain_executions if ce.passed)
        total_steps = sum(len(ce.step_results) for ce in state.chain_executions)
        passed_steps = sum(sum(1 for sr in ce.step_results if sr.passed) for ce in state.chain_executions)

        lines.append(f"**链路通过率**: {passed_chains}/{total_chains}  ")
        lines.append(f"**步骤通过率**: {passed_steps}/{total_steps}\n")

        for ce in state.chain_executions:
            status = "✅ 通过" if ce.passed else "❌ 失败"
            lines.append(f"\n### {ce.chain_name} - {status}\n")

            if ce.error_message:
                lines.append(f"> 错误: {ce.error_message}\n")

            lines.append("\n| 步骤 | 状态 | HTTP | 响应摘要 | 耗时 |")
            lines.append("|------|------|------|----------|------|")

            for sr in ce.step_results:
                step_status = "✅" if sr.passed else "❌"
                http_code = ""
                resp_summary = ""
                if sr.response:
                    http_code = str(sr.response.status_code)
                    if isinstance(sr.response.body, dict):
                        if "status" in sr.response.body:
                            resp_summary = f"status={sr.response.body['status']}"
                        elif "balance" in sr.response.body:
                            resp_summary = f"balance={sr.response.body['balance']}"
                        elif "detail" in sr.response.body:
                            resp_summary = f"detail={sr.response.body['detail']}"
                        else:
                            keys = list(sr.response.body.keys())[:3]
                            resp_summary = ", ".join(str(k) for k in keys)
                    elif sr.response.body:
                        resp_summary = str(sr.response.body)[:40]

                elapsed = f"{sr.execution_time_ms:.0f}ms" if sr.execution_time_ms else "-"
                lines.append(f"| {sr.test_case_name} | {step_status} | {http_code} | {resp_summary} | {elapsed} |")

            if ce.state_assertion_results:
                lines.append("\n**跨步骤断言结果**:\n")
                for ar in ce.state_assertion_results:
                    ar_status = "✅" if ar.get("passed") else "❌"
                    lines.append(f"- {ar_status} {ar.get('assertion', '')} — {ar.get('detail', '')}")

        return "\n".join(lines)

    def _test_design(self, state: PrismState) -> str:
        if not state.test_suites:
            return "## 测试设计\n\n未生成测试用例"

        lines = ["## 测试设计\n"]

        by_type: dict[str, int] = {}
        for suite in state.test_suites:
            for tc in suite.test_cases:
                by_type[tc.test_type.value] = by_type.get(tc.test_type.value, 0) + 1

        lines.append("### 测试类型分布\n")
        lines.append("| 测试类型 | 数量 |")
        lines.append("|----------|------|")
        type_names = {
            "happy_path": "主链路测试",
            "boundary_value": "边界值测试",
            "equivalence_class": "等价类测试",
            "error_path": "异常路径测试",
            "concurrency": "并发测试",
        }
        for t, c in sorted(by_type.items()):
            name = type_names.get(t, t)
            lines.append(f"| {name} | {c} |")

        lines.append("\n### 测试用例详情\n")
        for suite in state.test_suites:
            lines.append(f"**{suite.target_api}**\n")
            for tc in suite.test_cases:
                icon = {"happy_path": "✅", "boundary_value": "📐", "equivalence_class": "🔄", "error_path": "❌", "concurrency": "⚡"}.get(tc.test_type.value, "•")
                lines.append(f"- {icon} [{tc.test_type.value}] {tc.name} (P{tc.priority})")
                if tc.description:
                    lines.append(f"  - {tc.description}")
                if tc.boundaries_tested:
                    for b in tc.boundaries_tested[:2]:
                        lines.append(f"  - 边界: {b.parameter_name} {b.boundary_type} = {b.test_value}")

        return "\n".join(lines)

    def _test_results(self, state: PrismState) -> str:
        if not state.test_reports:
            return "## 测试结果\n\n未执行测试"

        lines = ["## 测试结果\n"]

        total = sum(r.total for r in state.test_reports)
        passed = sum(r.passed for r in state.test_reports)

        pass_rate = f"{passed/total*100:.1f}%" if total > 0 else "N/A"

        lines.append(f"**通过率**: {pass_rate} ({passed}/{total})\n")

        for report in state.test_reports:
            lines.append(f"### {report.suite_name}\n")
            lines.append("| 状态 | 测试名 | HTTP状态 | 耗时 | 错误信息 |")
            lines.append("|------|--------|----------|------|----------|")

            for ex in report.executions:
                status = "✅ PASS" if ex.passed else "❌ FAIL"
                http_code = ex.response.status_code if ex.response else "N/A"
                time_ms = f"{ex.execution_time_ms:.0f}ms"
                error = (ex.error_message or "")[:50]
                lines.append(f"| {status} | {ex.test_case_name} | {http_code} | {time_ms} | {error} |")

        return "\n".join(lines)

    def _bug_reports(self, state: PrismState) -> str:
        if not state.bug_reports:
            return "## 问题报告\n\n🎉 未发现逻辑问题！"

        lines = ["## 问题报告\n"]

        severity_order = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]
        for sev in severity_order:
            bugs = [b for b in state.bug_reports if b.severity == sev]
            if not bugs:
                continue

            icon = {Severity.CRITICAL: "🔴", Severity.HIGH: "🟠", Severity.MEDIUM: "🟡", Severity.LOW: "🟢", Severity.INFO: "ℹ️"}.get(sev, "❓")
            lines.append(f"### {icon} {sev.value.upper()} ({len(bugs)} 个)\n")

            for bug in bugs:
                lines.append(f"#### {bug.title}\n")
                lines.append(f"- **API**: `{bug.api_endpoint}`")
                lines.append(f"- **描述**: {bug.description}")
                lines.append(f"- **预期行为**: {bug.expected_behavior}")
                lines.append(f"- **实际行为**: {bug.actual_behavior}")
                if bug.request_detail:
                    lines.append(f"- **请求详情**: `{bug.request_detail[:200]}`")
                if bug.response_detail:
                    lines.append(f"- **响应详情**: `{bug.response_detail[:200]}`")
                if bug.suggested_fix:
                    lines.append(f"- **修复建议**: {bug.suggested_fix}")
                lines.append(f"- **置信度**: {bug.confidence:.0%}")
                lines.append("")

        return "\n".join(lines)

    def _footer(self) -> str:
        return "---\n\n*报告由 Prism 生成 - 后端代码逻辑问题发现Agent*"
