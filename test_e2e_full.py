import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from pathlib import Path
from prism.tools.code_reader import JavaCodeReader
from prism.tools.chain_builder import ChainBuilder
from prism.tools.chain_executor import ChainExecutor
from prism.agents.bug_analyzer import BugAnalyzerAgent
from prism.models.config import PrismConfig
from prism.models.schemas import PrismState, TestReport, TestExecution, HttpRequestLog, HttpResponseLog
from prism.utils.chain_doc import generate_chain_doc_to_file

config = PrismConfig(verbose=True)
project_path = Path("c:\\Users\\Administrator\\Documents\\trae_projects\\11\\demo_backend\\leave_java_src")
base_url = "http://localhost:18081"

print("=" * 60)
print("  Prism 完整验证 (调用链 + 模块识别 + LLM分析)")
print("=" * 60)

print("\n[Phase 1] 代码分析 (含调用链和模块识别)...")
reader = JavaCodeReader()
analysis = reader.read_project(project_path, ["src/main/java"])
print(f"  解析到 {len(analysis.endpoints)} 个API端点")
for ep in analysis.endpoints:
    print(f"    {ep.method.value} {ep.path} - {ep.name}")

print(f"\n  内部调用链: {len(analysis.call_chains)} 条")
for cc in analysis.call_chains:
    print(f"    {cc.entry_method}")
    print(f"      调用: {', '.join(cc.calls[:5])}")
    if cc.dao_calls:
        print(f"      DAO: {', '.join(cc.dao_calls[:3])}")
    if cc.cross_module_calls:
        print(f"      跨模块: {', '.join(cc.cross_module_calls)}")

print(f"\n  模块识别: {len(analysis.modules)} 个模块")
for mod_name, mod_info in analysis.modules.items():
    print(f"    {mod_name}: {len(mod_info.controllers)} Controllers, {len(mod_info.services)} Services, {len(mod_info.endpoints)} Endpoints")
    if mod_info.depends_on:
        print(f"      依赖: {', '.join(mod_info.depends_on)}")

print("\n[Phase 2] 链路构建...")
builder = ChainBuilder()
chains = builder.build_chains(analysis, base_url)
print(f"  识别到 {len(chains)} 条业务链路")

print("\n[Phase 3] 链路执行...")
executor = ChainExecutor(base_url, timeout=10.0)
state = PrismState(code_analysis=analysis, chain_links=chains)

for chain in chains:
    execution = executor.execute_chain(chain)
    state.chain_executions.append(execution)
    print(f"  链路 {chain.name}: {'✅' if execution.passed else '❌'}")
    for sr in execution.step_results:
        status = "✅" if sr.passed else "❌"
        http_code = sr.response.status_code if sr.response else "N/A"
        print(f"    {status} {sr.test_case_name} [HTTP {http_code}]")

print("\n[Phase 4] 模拟余额恢复BUG...")
failed = TestExecution(
    test_case_id="TEST_BALANCE",
    test_case_name="余额恢复检查",
    passed=False,
    request=HttpRequestLog(method="GET", url="http://localhost:18081/api/employees/E001/leave-balance"),
    response=HttpResponseLog(status_code=200, body={"employeeId": "E001", "balance": {"annualLeave": 8, "sickLeave": 5}}),
    error_message="余额未恢复到初始值: 期望annualLeave=10, 实际=8",
)
report = TestReport(suite_name="链路余额测试", executions=[failed])
report.compute_summary()
state.test_reports.append(report)

print("\n[Phase 5] LLM问题分析...")
analyzer = BugAnalyzerAgent(config)
try:
    state = analyzer.analyze(state)
    print(f"  发现 {len(state.bug_reports)} 个问题:")
    for b in state.bug_reports:
        icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢", "info": "ℹ️"}.get(b.severity.value, "❓")
        print(f"    {icon} [{b.severity.value}] {b.title}")
        print(f"       描述: {b.description[:200]}")
        if b.suggested_fix:
            print(f"       修复: {b.suggested_fix[:200]}")
        print(f"       置信度: {b.confidence}")
except Exception as e:
    print(f"  LLM分析异常: {e}")
    import traceback
    traceback.print_exc()

print("\n[Phase 6] 生成链路文档...")
doc_path = "c:\\Users\\Administrator\\Documents\\trae_projects\\11\\output\\chain_doc_full.md"
try:
    doc = generate_chain_doc_to_file(state, doc_path)
    print(f"  链路文档已保存: {doc_path}")
except Exception as e:
    print(f"  文档生成异常: {e}")

result_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/e2e_full_result.txt")
result_path.parent.mkdir(parents=True, exist_ok=True)
lines = []
lines.append("=" * 60)
lines.append("  Prism 完整验证结果")
lines.append("=" * 60)
lines.append(f"\n端点数: {len(analysis.endpoints)}")
lines.append(f"调用链数: {len(analysis.call_chains)}")
for cc in analysis.call_chains:
    lines.append(f"  {cc.entry_method}: calls={cc.calls}, dao={cc.dao_calls}")
lines.append(f"模块数: {len(analysis.modules)}")
for mod_name, mod_info in analysis.modules.items():
    lines.append(f"  {mod_name}: {len(mod_info.controllers)}C, {len(mod_info.services)}S, {len(mod_info.endpoints)}E, deps={mod_info.depends_on}")
lines.append(f"\n链路数: {len(chains)}")
for chain in chains:
    lines.append(f"  {chain.name}: {chain.business_flow}")
for exec in state.chain_executions:
    lines.append(f"\n链路执行: {'✅' if exec.passed else '❌'}")
    for sr in exec.step_results:
        lines.append(f"  {'✅' if sr.passed else '❌'} {sr.test_case_name} [HTTP {sr.response.status_code if sr.response else 'N/A'}]")
lines.append(f"\nBug报告数: {len(state.bug_reports)}")
for b in state.bug_reports:
    lines.append(f"  [{b.severity.value}] {b.title}")
    lines.append(f"  描述: {b.description}")
    if b.suggested_fix:
        lines.append(f"  修复: {b.suggested_fix}")
    lines.append(f"  置信度: {b.confidence}")
result_path.write_text("\n".join(lines), encoding="utf-8")
print(f"\n结果已保存: {result_path}")

print("\n" + "=" * 60)
print("  验证完成!")
print("=" * 60)
