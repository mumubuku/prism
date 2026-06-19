import json
import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from pathlib import Path
from prism.tools.code_reader import JavaCodeReader
from prism.tools.chain_builder import ChainBuilder
from prism.tools.chain_executor import ChainExecutor
from prism.models.schemas import PrismState
from prism.utils.chain_doc import generate_chain_doc_to_file


def main():
    print("=" * 60)
    print("  Prism 链路测试验证 - 请假系统")
    print("=" * 60)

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
        for step in chain.steps:
            print(f"      Step {step.step_order}: {step.name} - {step.method.value} {step.url}")
            if step.save_fields:
                print(f"        保存字段: {step.save_fields}")
            if step.assertions:
                print(f"        断言: {step.assertions}")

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
        if execution.error_message:
            print(f"    错误: {execution.error_message}")

        for sr in execution.step_results:
            status = "✅" if sr.passed else "❌"
            http_code = sr.response.status_code if sr.response else "N/A"
            print(f"    {status} Step {sr.test_case_name} [HTTP {http_code}]")

        if execution.context:
            print(f"    上下文数据: {execution.context}")

        for ar in execution.state_assertion_results:
            ar_status = "✅" if ar.get("passed") else "❌"
            print(f"    {ar_status} 断言: {ar.get('assertion')} - {ar.get('detail')}")

    print("\n[Phase 4] 生成链路文档...")
    doc_path = "c:\\Users\\Administrator\\Documents\\trae_projects\\11\\output\\chain_doc.md"
    doc = generate_chain_doc_to_file(state, doc_path)
    print(f"  链路文档已保存: {doc_path}")

    print("\n" + "=" * 60)
    print("  验证完成")
    print("=" * 60)

    print("\n链路文档内容:\n")
    print(doc[:500])

    result_path = "c:\\Users\\Administrator\\Documents\\trae_projects\\11\\output\\e2e_result.txt"
    Path(result_path).parent.mkdir(parents=True, exist_ok=True)
    Path(result_path).write_text(doc, encoding="utf-8")
    print(f"\n完整结果已保存: {result_path}")


if __name__ == "__main__":
    main()
