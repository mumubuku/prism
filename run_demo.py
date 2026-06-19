import json
import time
import httpx
from pathlib import Path

from prism.models.config import PrismConfig, LLMConfig, TargetConfig, TestStrategyConfig
from prism.models.schemas import (
    PrismState, CodeAnalysis, CodeFile, ApiEndpoint, ApiParameter, HttpMethod,
    TestSuite, TestCase, TestStep, TestType, BoundaryCondition,
    TestReport, TestExecution, HttpResponseLog, HttpRequestLog,
    BugReport, Severity,
)
from prism.tools.code_reader import JavaCodeReader
from prism.tools.api_invoker import ApiInvoker
from prism.tools.assertion_checker import AssertionChecker
from prism.agents.test_designer import TestDesignerAgent
from prism.agents.bug_analyzer import BugAnalyzerAgent
from prism.utils.report import ReportGenerator

BASE_URL = "http://localhost:18080"
JAVA_SRC = Path(__file__).parent / "demo_backend" / "java_src"


def phase1_code_analysis():
    print("\n" + "=" * 70)
    print("  Phase 1: 代码分析 - 读取Java源码，提取API端点和业务规则")
    print("=" * 70)

    reader = JavaCodeReader()
    config = PrismConfig(target=TargetConfig(project_path=JAVA_SRC, base_url=BASE_URL))
    analysis = reader.read_project(JAVA_SRC, ["src/main/java"])

    print(f"\n  发现 {len(analysis.files)} 个源文件:")
    for f in analysis.files:
        print(f"    - {f.path} ({f.package})")

    print(f"\n  发现 {len(analysis.endpoints)} 个API端点:")
    for ep in analysis.endpoints:
        params_str = ", ".join(f"{p.name}:{p.param_type}" for p in ep.parameters)
        print(f"    - [{ep.method.value}] {ep.path} ({ep.name}) params=[{params_str}]")
        for rule in ep.business_rules:
            print(f"        规则: {rule}")

    print(f"\n  服务逻辑条目: {len(analysis.service_logic_map)}")
    for method, logic in analysis.service_logic_map.items():
        print(f"    - {method}: {logic}")

    return analysis


def phase2_test_design(analysis: CodeAnalysis):
    print("\n" + "=" * 70)
    print("  Phase 2: 测试设计 - 基于测试理论生成测试用例")
    print("=" * 70)

    config = PrismConfig(
        target=TargetConfig(base_url=BASE_URL),
        strategy=TestStrategyConfig(
            enable_happy_path=True,
            enable_boundary=True,
            enable_equivalence=True,
            enable_error_path=True,
            max_test_cases_per_api=20,
        ),
    )

    state = PrismState(code_analysis=analysis)
    designer = TestDesignerAgent(config)
    state = designer.design(state)

    total = sum(len(s.test_cases) for s in state.test_suites)
    by_type = {}
    for s in state.test_suites:
        for tc in s.test_cases:
            by_type[tc.test_type.value] = by_type.get(tc.test_type.value, 0) + 1

    print(f"\n  总计生成 {total} 个测试用例:")
    type_names = {
        "happy_path": "主链路测试",
        "boundary_value": "边界值测试",
        "equivalence_class": "等价类测试",
        "error_path": "异常路径测试",
    }
    for t, c in sorted(by_type.items()):
        print(f"    - {type_names.get(t, t)}: {c}")

    print("\n  测试用例详情:")
    for suite in state.test_suites:
        print(f"\n  [{suite.target_api}]")
        for tc in suite.test_cases:
            icon = {"happy_path": "✅", "boundary_value": "📐", "equivalence_class": "🔄", "error_path": "❌"}.get(tc.test_type.value, "•")
            print(f"    {icon} {tc.name} (P{tc.priority})")
            for step in tc.steps:
                body_str = json.dumps(step.body, ensure_ascii=False)[:60] if step.body else ""
                print(f"       → {step.method.value} {step.url} body={body_str} expect={step.expected_status}")

    return state.test_suites


def phase3_test_execution(suites: list[TestSuite]):
    print("\n" + "=" * 70)
    print("  Phase 3: 接口调用 - 执行测试用例，发送HTTP请求")
    print("=" * 70)

    config = PrismConfig(target=TargetConfig(base_url=BASE_URL))
    invoker = ApiInvoker(config)

    reports = []
    for suite in suites:
        print(f"\n  执行测试套件: {suite.target_api}")
        report = invoker.execute_suite(suite)
        reports.append(report)

        for ex in report.executions:
            status = "✅ PASS" if ex.passed else "❌ FAIL"
            http_code = ex.response.status_code if ex.response else "N/A"
            time_ms = f"{ex.execution_time_ms:.0f}ms"
            error = ex.error_message[:50] if ex.error_message else ""
            print(f"    {status} | {ex.test_case_name} | HTTP {http_code} | {time_ms} | {error}")

    total = sum(r.total for r in reports)
    passed = sum(r.passed for r in reports)
    failed = sum(r.failed for r in reports)
    rate = f"{passed/total*100:.1f}%" if total > 0 else "N/A"

    print(f"\n  测试结果汇总: 通过率 {rate} ({passed}/{total})")
    print(f"    通过: {passed}  失败: {failed}")

    return reports


def phase4_bug_analysis(analysis: CodeAnalysis, reports: list[TestReport]):
    print("\n" + "=" * 70)
    print("  Phase 4: 问题发现 - 分析失败测试，发现后端逻辑问题")
    print("=" * 70)

    config = PrismConfig(
        target=TargetConfig(base_url=BASE_URL),
        llm=LLMConfig(
            model_name="qwen-plus",
            api_key="",
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        ),
    )

    state = PrismState(code_analysis=analysis, test_reports=reports)
    analyzer = BugAnalyzerAgent(config)
    state = analyzer.analyze(state)

    checker = AssertionChecker()
    extra_bugs = []
    for report in reports:
        for ex in report.executions:
            if not ex.passed:
                issues = checker.check_execution(ex)
                for issue in issues:
                    if issue["type"] in ("server_error", "stack_trace_exposed", "business_error"):
                        expected = "400 Bad Request" if issue["type"] in ("business_error",) else "Proper error handling"
                        actual = f"HTTP {ex.response.status_code}" if ex.response else "Connection error"
                        extra_bugs.append(BugReport(
                            title=f"[{issue['type']}] {ex.test_case_name}",
                            severity=Severity.HIGH if issue["type"] == "server_error" else Severity.MEDIUM,
                            description=issue.get("detail", issue["type"]),
                            api_endpoint=ex.request.url if ex.request else "",
                            request_detail=json.dumps(ex.request.body, ensure_ascii=False) if ex.request and ex.request.body else "",
                            expected_behavior=expected,
                            actual_behavior=actual,
                            response_detail=json.dumps(ex.response.body, ensure_ascii=False)[:200] if ex.response and ex.response.body else "",
                            suggested_fix="Add proper input validation and error handling",
                            confidence=0.85,
                        ))

    all_bugs = state.bug_reports + extra_bugs

    seen = set()
    unique_bugs = []
    for b in all_bugs:
        key = (b.api_endpoint, b.title[:30])
        if key not in seen:
            seen.add(key)
            unique_bugs.append(b)

    if unique_bugs:
        print(f"\n  发现 {len(unique_bugs)} 个逻辑问题:")
        severity_icons = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢", "info": "ℹ️"}
        for bug in unique_bugs:
            icon = severity_icons.get(bug.severity.value, "❓")
            print(f"\n    {icon} [{bug.severity.value.upper()}] {bug.title}")
            print(f"       API: {bug.api_endpoint}")
            print(f"       描述: {bug.description}")
            print(f"       预期: {bug.expected_behavior}")
            print(f"       实际: {bug.actual_behavior}")
            if bug.suggested_fix:
                print(f"       修复: {bug.suggested_fix}")
    else:
        print("\n  🎉 未发现逻辑问题！")

    return unique_bugs


def generate_report(state: PrismState, bugs: list[BugReport]):
    print("\n" + "=" * 70)
    print("  生成报告")
    print("=" * 70)

    state.bug_reports = bugs
    gen = ReportGenerator()
    output = Path(__file__).parent / "prism_report_demo.md"
    report = gen.generate(state, output)
    print(f"\n  报告已保存: {output}")
    return report


def main():
    print("╔══════════════════════════════════════════════════════════════════╗")
    print("║  Prism - 后端代码逻辑问题发现Agent                              ║")
    print("║  棱镜折射，照见隐藏的逻辑缺陷                                    ║")
    print("╚══════════════════════════════════════════════════════════════════╝")

    try:
        r = httpx.get(f"{BASE_URL}/docs", timeout=3)
        print(f"\n  ✓ 后端服务连接成功: {BASE_URL}")
    except Exception:
        print(f"\n  ✗ 后端服务未启动: {BASE_URL}")
        print("  请先运行: python demo_backend/main.py")
        return

    analysis = phase1_code_analysis()

    suites = phase2_test_design(analysis)

    reports = phase3_test_execution(suites)

    bugs = phase4_bug_analysis(analysis, reports)

    state = PrismState(code_analysis=analysis, test_reports=reports, bug_reports=bugs)
    generate_report(state, bugs)

    print("\n" + "=" * 70)
    print("  闭环验证完成！")
    print("=" * 70)
    print(f"  代码分析: {len(analysis.endpoints)} 个API端点")
    total_tests = sum(len(s.test_cases) for s in suites)
    print(f"  测试设计: {total_tests} 个测试用例")
    total_exec = sum(r.total for r in reports)
    total_pass = sum(r.passed for r in reports)
    print(f"  接口调用: {total_exec} 次HTTP请求, {total_pass} 通过")
    print(f"  问题发现: {len(bugs)} 个逻辑问题")
    print("=" * 70)


if __name__ == "__main__":
    main()
