import json
import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from pathlib import Path
from prism.tools.code_reader import JavaCodeReader
from prism.tools.chain_builder import ChainBuilder
from prism.tools.chain_executor import ChainExecutor
from prism.tools.api_invoker import ApiInvoker
from prism.agents.test_designer import TestDesignerAgent
from prism.agents.bug_analyzer import BugAnalyzerAgent
from prism.models.config import PrismConfig
from prism.models.schemas import PrismState, CodeAnalysis
from prism.utils.chain_doc import generate_chain_doc_to_file


def main():
    print("=" * 60)
    print("  Prism 完整流程验证 - 请假系统 (LLM增强)")
    print("=" * 60)

    config = PrismConfig(
        target={"project_path": Path("c:\\Users\\Administrator\\Documents\\trae_projects\\11\\demo_backend\\leave_java_src"), "base_url": "http://localhost:18081"},
        verbose=True,
    )

    project_path = Path("c:\\Users\\Administrator\\Documents\\trae_projects\\11\\demo_backend\\leave_java_src")
    base_url = "http://localhost:18081"

    print("\n[Phase 1] 代码分析...")
    reader = JavaCodeReader()
    analysis = reader.read_project(project_path, ["src/main/java"])

    print(f"  解析到 {len(analysis.endpoints)} 个API端点:")
    for ep in analysis.endpoints:
        print(f"    {ep.method.value} {ep.path} - {ep.name}")

    print("\n[Phase 2] 链路构建...")
    builder = ChainBuilder()
    chains = builder.build_chains(analysis, base_url)

    print(f"  识别到 {len(chains)} 条业务链路:")
    for chain in chains:
        print(f"    {chain.name}: {chain.business_flow}")

    print("\n[Phase 3] 链路执行...")
    executor = ChainExecutor(base_url, timeout=10.0)
    state = PrismState(
        code_analysis=analysis,
        chain_links=chains,
    )

    for chain in chains:
        print(f"\n  执行链路: {chain.name}")
        try:
            execution = executor.execute_chain(chain)
            state.chain_executions.append(execution)
        except Exception as e:
            print(f"    执行异常: {e}")
            continue

        print(f"    结果: {'✅ 通过' if execution.passed else '❌ 失败'}")
        for sr in execution.step_results:
            status = "✅" if sr.passed else "❌"
            http_code = sr.response.status_code if sr.response else "N/A"
            print(f"    {status} Step {sr.test_case_name} [HTTP {http_code}]")

    print("\n[Phase 4] 单接口测试设计 (LLM增强)...")
    designer = TestDesignerAgent(config)
    state = designer.design(state)

    total_tests = sum(len(s.test_cases) for s in state.test_suites)
    print(f"  设计了 {total_tests} 个测试用例")

    print("\n[Phase 5] 单接口测试执行...")
    invoker = ApiInvoker(config)
    for suite in state.test_suites:
        report = invoker.execute_suite(suite)
        state.test_reports.append(report)
        print(f"  Suite: {report.suite_name} - Total: {report.total}, Passed: {report.passed}, Failed: {report.failed}")

    print("\n[Phase 6] 问题分析 (LLM增强)...")
    analyzer = BugAnalyzerAgent(config)
    state = analyzer.analyze(state)

    print(f"  发现 {len(state.bug_reports)} 个问题:")
    for b in state.bug_reports:
        icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢", "info": "ℹ️"}.get(b.severity.value, "❓")
        print(f"    {icon} [{b.severity.value}] {b.title}")
        if b.description:
            print(f"       描述: {b.description[:100]}")
        if b.suggested_fix:
            print(f"       修复建议: {b.suggested_fix[:100]}")

    print("\n[Phase 7] 生成链路文档...")
    doc_path = "c:\\Users\\Administrator\\Documents\\trae_projects\\11\\output\\chain_doc_llm.md"
    doc = generate_chain_doc_to_file(state, doc_path)
    print(f"  链路文档已保存: {doc_path}")

    print("\n" + "=" * 60)
    print("  Prism 完整流程验证完成")
    print("=" * 60)


if __name__ == "__main__":
    main()
