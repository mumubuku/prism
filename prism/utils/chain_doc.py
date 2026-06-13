from prism.models.schemas import PrismState, ChainLink, ChainExecution


def generate_chain_doc(state: PrismState) -> str:
    if not state.chain_links:
        return "## 业务链路\n\n未生成业务链路"

    sections = []

    sections.append("## 业务链路设计\n")
    sections.append(f"共识别 **{len(state.chain_links)}** 条业务链路\n")

    if state.code_analysis and state.code_analysis.call_chains:
        sections.append("\n### 内部调用链\n")
        for cc in state.code_analysis.call_chains:
            sections.append(f"- **{cc.entry_method}**: Controller → {', '.join(cc.calls[:5])}")
            if cc.dao_calls:
                sections.append(f"  DAO: {', '.join(cc.dao_calls[:3])}")
            if cc.cross_module_calls:
                sections.append(f"  跨模块: {', '.join(cc.cross_module_calls)}")

    if state.code_analysis and state.code_analysis.modules:
        sections.append("\n### 模块概览\n")
        for mod_name, mod_info in state.code_analysis.modules.items():
            sections.append(f"- **{mod_name}**: {len(mod_info.controllers)} Controllers, {len(mod_info.services)} Services, {len(mod_info.endpoints)} Endpoints")
            if mod_info.depends_on:
                sections.append(f"  依赖: {', '.join(mod_info.depends_on)}")

    for chain in state.chain_links:
        sections.append(_render_chain_link(chain))

    if state.chain_executions:
        sections.append("\n---\n\n## 链路执行结果\n")
        for ce in state.chain_executions:
            sections.append(_render_chain_execution(ce))

    return "\n".join(sections)


def _render_chain_link(chain: ChainLink) -> str:
    lines = []
    lines.append(f"\n### {chain.name}\n")
    lines.append(f"> {chain.description}\n")
    lines.append(f"\n**业务流程**: {chain.business_flow}\n")

    lines.append("\n| 步骤 | 操作 | 接口 | 请求体 | 保存字段 | 断言 |")
    lines.append("|------|------|------|--------|----------|------|")

    for step in chain.steps:
        body_str = ""
        if step.body:
            items = []
            for k, v in step.body.items():
                if isinstance(v, str) and v.startswith("$"):
                    items.append(f"{k}=*引用变量*")
                else:
                    items.append(f"{k}={v}")
            body_str = ", ".join(items)
            if len(body_str) > 60:
                body_str = body_str[:57] + "..."

        save_str = ""
        if step.save_fields:
            pairs = [f"{k}→{v}" for k, v in step.save_fields.items()]
            save_str = ", ".join(pairs)

        assertions_str = "; ".join(step.assertions) if step.assertions else "-"
        if len(assertions_str) > 50:
            assertions_str = assertions_str[:47] + "..."

        lines.append(
            f"| {step.step_order} | {step.name} | "
            f"{step.method.value} `{step.url}` | "
            f"{body_str or '-'} | {save_str or '-'} | {assertions_str} |"
        )

    if chain.state_assertions:
        lines.append("\n**跨步骤断言**:\n")
        for sa in chain.state_assertions:
            lines.append(f"- {sa}")

    lines.append(f"\n优先级: {chain.priority}/10\n")

    return "\n".join(lines)


def _render_chain_execution(ce: ChainExecution) -> str:
    lines = []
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
                priority_keys = ["status", "leaveId", "orderId", "taskId", "id",
                                 "balance", "detail", "message", "error"]
                for pk in priority_keys:
                    if pk in sr.response.body:
                        val = sr.response.body[pk]
                        if isinstance(val, dict):
                            val = str(val)[:40]
                        resp_summary = f"{pk}={val}"
                        break
                if not resp_summary:
                    keys = list(sr.response.body.keys())[:3]
                    resp_summary = ", ".join(str(k) for k in keys)
            elif sr.response.body:
                resp_summary = str(sr.response.body)[:40]

        elapsed = f"{sr.execution_time_ms:.0f}ms" if sr.execution_time_ms else "-"
        lines.append(f"| {sr.test_case_name} | {step_status} | {http_code} | {resp_summary} | {elapsed} |")

    if ce.context:
        lines.append("\n**上下文数据传递**:\n")
        for k, v in ce.context.items():
            lines.append(f"- `{k}` = `{v}`")

    if ce.state_assertion_results:
        lines.append("\n**跨步骤断言结果**:\n")
        for ar in ce.state_assertion_results:
            ar_status = "✅" if ar.get("passed") else "❌"
            lines.append(f"- {ar_status} {ar.get('assertion', '')} — {ar.get('detail', '')}")

    return "\n".join(lines)


def generate_chain_doc_to_file(state: PrismState, output_path: str) -> str:
    doc = generate_chain_doc(state)
    from pathlib import Path
    p = Path(output_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(doc, encoding="utf-8")
    return doc
