import json
import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from pathlib import Path
from prism.tools.code_reader import JavaCodeReader
from prism.tools.chain_builder import ChainBuilder
from prism.tools.chain_executor import ChainExecutor
from prism.agents.bug_analyzer import BugAnalyzerAgent
from prism.models.config import PrismConfig
from prism.models.schemas import PrismState, TestReport, TestExecution, HttpRequestLog, HttpResponseLog, BugReport, Severity
from prism.utils.chain_doc import generate_chain_doc_to_file


def main():
    print("=" * 60)
    print("  Prism LLM增强验证 - 请假系统")
    print("=" * 60)

    config = PrismConfig()
    project_path = Path("c:\\Users\\Administrator\\Documents\\trae_projects\\11\\demo_backend\\leave_java_src")
    base_url = "http://localhost:18081"

    print("\n[Phase 1] 代码分析...")
    reader = JavaCodeReader()
    analysis = reader.read_project(project_path, ["src/main/java"])
    print(f"  解析到 {len(analysis.endpoints)} 个API端点")

    print("\n[Phase 2] 链路构建+执行...")
    builder = ChainBuilder()
    chains = builder.build_chains(analysis, base_url)
    executor = ChainExecutor(base_url, timeout=10.0)
    state = PrismState(code_analysis=analysis, chain_links=chains)

    for chain in chains:
        execution = executor.execute_chain(chain)
        state.chain_executions.append(execution)
        print(f"  链路 {chain.name}: {'✅' if execution.passed else '❌'}")
        for sr in execution.step_results:
            print(f"    {sr.test_case_name}: HTTP {sr.response.status_code if sr.response else 'N/A'}")

    print("\n[Phase 3] 模拟一个失败测试（余额恢复BUG）...")
    fake_failed = TestExecution(
        test_case_id="CHAIN_BALANCE_CHECK",
        test_case_name="检查余额恢复",
        passed=False,
        request=HttpRequestLog(
            method="GET",
            url="http://localhost:18081/api/employees/E001/leave-balance",
        ),
        response=HttpResponseLog(
            status_code=200,
            body={"employeeId": "E001", "balance": {"annualLeave": 8, "sickLeave": 5}},
        ),
        error_message="余额未恢复到初始值: 期望annualLeave=10, 实际=8",
    )

    fake_report = TestReport(suite_name="链路余额测试", executions=[fake_failed])
    fake_report.compute_summary()
    state.test_reports.append(fake_report)

    print("\n[Phase 4] LLM增强问题分析...")
    print("  调用qwen3.6-plus分析失败原因...")
    analyzer = BugAnalyzerAgent(config)
    state = analyzer.analyze(state)

    print(f"\n  发现 {len(state.bug_reports)} 个问题:")
    for b in state.bug_reports:
        icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢", "info": "ℹ️"}.get(b.severity.value, "❓")
        print(f"\n    {icon} [{b.severity.value}] {b.title}")
        print(f"       描述: {b.description}")
        if b.suggested_fix:
            print(f"       修复建议: {b.suggested_fix}")
        print(f"       置信度: {b.confidence}")

    print("\n[Phase 5] 生成链路文档...")
    doc_path = "c:\\Users\\Administrator\\Documents\\trae_projects\\11\\output\\chain_doc_llm.md"
    doc = generate_chain_doc_to_file(state, doc_path)
    print(f"  链路文档已保存: {doc_path}")

    print("\n" + "=" * 60)
    print("  LLM增强验证完成!")
    print("=" * 60)


if __name__ == "__main__":
    main()
