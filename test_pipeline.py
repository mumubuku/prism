import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from pathlib import Path
from prism.models.config import PrismConfig, LLMConfig, TargetConfig
from prism.pipeline import PrismPipeline

config = PrismConfig(
    llm=LLMConfig(api_key="sk-sp-djI.guUrgYOEVsaR9-8sxv459pEHvtOCJcZclJOP06wPTh0sId0tzSIsMo3m4f6Xqj--29K1gy0HwD06LQrR4MfTD2mIv0trQjRoZh8BlekHgLkCTFWjhWg9SCMCe86MU_9e.MEUCIQC_EE2ZRDagF_p8NNVyh4wfCjYhuG0JKVaxtI25aHrvpAIgcjdpC-bEy95-5YJsPzAMjK2bKtj-ybZn2SHKykvXGVI"),
    target=TargetConfig(
        project_path=Path("c:\\Users\\Administrator\\Documents\\trae_projects\\11\\demo_backend\\leave_java_src"),
        base_url="http://localhost:18081",
    ),
    verbose=True,
)

pipeline = PrismPipeline(config)
state = pipeline.chain_only()

result_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/pipeline_result.txt")
result_path.parent.mkdir(parents=True, exist_ok=True)
lines = []
lines.append("=" * 60)
lines.append("  Prism Pipeline 验证结果")
lines.append("=" * 60)
lines.append(f"\n端点数: {len(state.code_analysis.endpoints)}")
lines.append(f"调用链数: {len(state.code_analysis.call_chains)}")
lines.append(f"模块数: {len(state.code_analysis.modules)}")
for mod_name, mod_info in state.code_analysis.modules.items():
    lines.append(f"  {mod_name}: {len(mod_info.controllers)}C, {len(mod_info.services)}S, {len(mod_info.endpoints)}E")
for cc in state.code_analysis.call_chains:
    lines.append(f"  {cc.entry_method}: calls={cc.calls}, dao={cc.dao_calls}")
lines.append(f"\n链路数: {len(state.chain_links)}")
for chain in state.chain_links:
    lines.append(f"  {chain.name}: {chain.business_flow}")
for exec in state.chain_executions:
    lines.append(f"\n链路执行: {'✅' if exec.passed else '❌'}")
    for sr in exec.step_results:
        lines.append(f"  {'✅' if sr.passed else '❌'} {sr.test_case_name} [HTTP {sr.response.status_code if sr.response else 'N/A'}]")
    if exec.context:
        lines.append(f"  上下文: {exec.context}")
    if exec.state_assertion_results:
        lines.append(f"  断言结果:")
        for ar in exec.state_assertion_results:
            lines.append(f"    {'✅' if ar.get('passed') else '❌'} {ar.get('assertion')} - {ar.get('detail')}")
lines.append(f"\nBug报告数: {len(state.bug_reports)}")
for b in state.bug_reports:
    lines.append(f"  [{b.severity.value}] {b.title}")
    lines.append(f"  描述: {b.description}")
    if b.suggested_fix:
        lines.append(f"  修复: {b.suggested_fix}")
    lines.append(f"  置信度: {b.confidence}")
result_path.write_text("\n".join(lines), encoding="utf-8")
print(f"\n结果已保存: {result_path}")
