import re

from prism.models.schemas import (
    CodeAnalysis, ApiEndpoint, HttpMethod, ChainLink, ChainStep,
)
from prism.models.config import PrismConfig
from prism.utils.llm_caller import LLMCaller
from prism.prompts import CHAIN_REVIEW_SYSTEM, CHAIN_REVIEW_USER


class ChainBuilder:

    STATE_KEYWORDS = {
        "PENDING": ["create", "submit", "apply", "request", "add", "post"],
        "APPROVED": ["approve", "confirm", "accept", "verify", "validate"],
        "REJECTED": ["reject", "deny", "refuse", "disapprove"],
        "CANCELLED": ["cancel", "withdraw", "abort", "revoke"],
        "REFUNDED": ["refund", "return", "revert"],
        "SHIPPED": ["ship", "deliver", "send", "dispatch"],
        "COMPLETED": ["complete", "finish", "close", "done"],
        "CONFIRMED": ["confirm"],
        "DELIVERED": ["deliver"],
    }

    CRUD_STATE_KEYWORDS = {
        "create": ["add", "create", "save", "insert", "post"],
        "read": ["get", "find", "list", "search", "count"],
        "update": ["update", "edit", "modify", "put", "patch"],
        "delete": ["delete", "remove"],
    }

    BALANCE_KEYWORDS = ["balance", "quota", "leave", "stock", "inventory", "count", "amount", "credit", "deduct"]

    def __init__(self, config: PrismConfig | None = None):
        self.llm_caller = None
        if config and config.llm.api_key and config.strategy.enable_llm_chain_review:
            self.llm_caller = LLMCaller(config)

    def build_chains(self, analysis: CodeAnalysis, base_url: str) -> list[ChainLink]:
        endpoints = analysis.endpoints
        if not endpoints:
            return []

        self.dto_registry = analysis.dto_registry
        self.enum_registry = analysis.enum_registry

        state_endpoints = self._group_by_state_transition(endpoints)
        is_crud = self._is_crud_project(state_endpoints)

        balance_endpoints = self._find_balance_endpoints(endpoints)
        all_query_endpoints = self._find_query_endpoints(endpoints)

        chains = []

        if is_crud:
            crud_groups = self._group_by_crud_resource(endpoints)
            for resource_name, crud_ops in crud_groups.items():
                create_ep = crud_ops.get("create")
                if not create_ep:
                    continue
                resource_query = self._filter_query_by_resource(all_query_endpoints, create_ep)
                read_ep = crud_ops.get("read")
                if read_ep and read_ep not in resource_query:
                    resource_query = [read_ep] + resource_query

                crud_chain = self._build_crud_chain(resource_name, crud_ops, resource_query)
                chains.append(crud_chain)

                crud_anomaly = self._build_crud_anomaly_chain(resource_name, crud_ops, resource_query)
                if crud_anomaly:
                    chains.append(crud_anomaly)
        else:
            for state_group in state_endpoints:
                create_ep = state_group.get("create")
                if not create_ep:
                    continue

                resource_query = self._filter_query_by_resource(all_query_endpoints, create_ep)
                group_query = state_group.get("query")
                if group_query:
                    resource_query = [group_query] + resource_query

                main_chain = self._build_main_chain(create_ep, state_group, balance_endpoints, resource_query)
                chains.append(main_chain)

                reject_chain = self._build_reject_chain(create_ep, state_group, balance_endpoints, resource_query)
                if reject_chain:
                    chains.append(reject_chain)

                boundary_chain = self._build_boundary_chain(create_ep, state_group, balance_endpoints, resource_query, analysis)
                if boundary_chain:
                    chains.append(boundary_chain)

                anomaly_chain = self._build_anomaly_chain(create_ep, state_group, balance_endpoints, resource_query)
                if anomaly_chain:
                    chains.append(anomaly_chain)

        if self.llm_caller and chains:
            try:
                chains = self._review_chains_with_llm(chains, analysis)
            except Exception:
                pass

        return chains

    def _is_crud_project(self, state_endpoints: list[dict[str, ApiEndpoint]]) -> bool:
        real_state_keywords = {"APPROVED", "REJECTED", "REFUNDED", "SHIPPED", "COMPLETED", "CONFIRMED", "DELIVERED"}
        for group in state_endpoints:
            for key in group:
                if key in real_state_keywords:
                    return False
        return True

    def _group_by_crud_resource(self, endpoints: list[ApiEndpoint]) -> dict[str, dict[str, ApiEndpoint]]:
        resource_groups: dict[str, dict[str, ApiEndpoint]] = {}

        for ep in endpoints:
            path_parts = ep.path.strip("/").split("/")
            non_var_parts = [p for p in path_parts if not p.startswith("{")]
            if len(non_var_parts) >= 3:
                resource = non_var_parts[-1]
            elif len(non_var_parts) >= 2:
                resource = non_var_parts[1]
            elif non_var_parts:
                resource = non_var_parts[0]
            else:
                continue

            skip_resources = {"employees", "customers", "users", "accounts", "departments", "teams"}
            if resource in skip_resources:
                continue

            if resource not in resource_groups:
                resource_groups[resource] = {}

            crud_role = self._infer_crud_role(ep)
            if crud_role:
                existing = resource_groups[resource].get(crud_role)
                if not existing or crud_role == "create":
                    resource_groups[resource][crud_role] = ep

        return {k: v for k, v in resource_groups.items() if "create" in v}

    def _infer_crud_role(self, ep: ApiEndpoint) -> str | None:
        name_lower = ep.name.lower()

        for role, keywords in self.CRUD_STATE_KEYWORDS.items():
            for kw in keywords:
                if name_lower.startswith(kw):
                    return role

        if ep.method == HttpMethod.POST:
            return "create"
        if ep.method == HttpMethod.GET:
            path_vars = re.findall(r"\{(\w+)\}", ep.path)
            if path_vars:
                return "read"
            return "read"
        if ep.method == HttpMethod.PUT or ep.method == HttpMethod.PATCH:
            return "update"
        if ep.method == HttpMethod.DELETE:
            return "delete"

        return None

    def _build_crud_chain(self, resource_name: str, crud_ops: dict[str, ApiEndpoint], query_endpoints: list[ApiEndpoint]) -> ChainLink:
        chain_steps = []
        step_order = 1

        create_ep = crud_ops["create"]
        create_step = self._make_crud_create_step(create_ep, step_order)
        chain_steps.append(create_step)
        step_order += 1

        if query_endpoints:
            read_step = self._make_query_step(query_endpoints[0], step_order, f"读取创建的{resource_name}")
            chain_steps.append(read_step)
            step_order += 1

        update_ep = crud_ops.get("update")
        if update_ep:
            update_step = self._make_crud_update_step(update_ep, step_order, resource_name)
            chain_steps.append(update_step)
            step_order += 1

            if query_endpoints:
                verify_step = self._make_query_step(query_endpoints[0], step_order, f"验证更新后的{resource_name}")
                chain_steps.append(verify_step)
                step_order += 1

        delete_ep = crud_ops.get("delete")
        if delete_ep:
            delete_step = self._make_crud_delete_step(delete_ep, step_order, resource_name)
            chain_steps.append(delete_step)
            step_order += 1

            if query_endpoints:
                verify_delete_step = ChainStep(
                    step_order=step_order,
                    name=f"验证{resource_name}已删除",
                    method=HttpMethod.GET,
                    url=query_endpoints[0].path,
                    expected_status=404,
                    save_fields={},
                    assertions=["已删除的资源不应再能查询到"],
                )
                chain_steps.append(verify_delete_step)

        business_flow = " → ".join(s.name for s in chain_steps)

        state_assertions = ["创建后应能查询到资源"]
        if update_ep:
            state_assertions.append("更新后查询应返回更新后的值")
        if delete_ep:
            state_assertions.append("删除后查询应返回404")

        return ChainLink(
            id=f"CHAIN_{resource_name}_crud",
            name=f"{resource_name} CRUD链路",
            description=f"{resource_name}资源的完整CRUD链路测试（创建→读取→更新→删除）",
            business_flow=business_flow,
            steps=chain_steps,
            state_assertions=state_assertions,
            priority=10,
        )

    def _make_crud_create_step(self, ep: ApiEndpoint, order: int) -> ChainStep:
        body = self._infer_request_body(ep)

        save_fields = {}
        path_vars = re.findall(r"\{(\w+)\}", ep.path)
        for var_name in path_vars:
            save_fields[var_name] = var_name
        if not save_fields:
            id_field_names = ["id", "petTypeId", "specialtyId", "vetId", "visitId", "ownerId", "petId"]
            for id_name in id_field_names:
                save_fields[id_name] = id_name

        return ChainStep(
            step_order=order,
            name=f"创建{ep.name}",
            method=ep.method,
            url=ep.path,
            headers={"Content-Type": "application/json"},
            body=body,
            expected_status=200,
            save_fields=save_fields,
            assertions=["应返回创建的资源ID"],
        )

    def _make_crud_update_step(self, ep: ApiEndpoint, order: int, resource_name: str) -> ChainStep:
        body = self._infer_request_body(ep)

        url = ep.path
        path_vars = re.findall(r"\{(\w+)\}", url)
        for var_name in path_vars:
            placeholder = f"{{{var_name}}}"
            url = url.replace(placeholder, f"${{{var_name}}}")

        return ChainStep(
            step_order=order,
            name=f"更新{resource_name}",
            method=ep.method,
            url=url,
            headers={"Content-Type": "application/json"},
            body=body,
            expected_status=200,
            save_fields={},
            assertions=["更新应成功"],
        )

    def _make_crud_delete_step(self, ep: ApiEndpoint, order: int, resource_name: str) -> ChainStep:
        url = ep.path
        path_vars = re.findall(r"\{(\w+)\}", url)
        for var_name in path_vars:
            placeholder = f"{{{var_name}}}"
            url = url.replace(placeholder, f"${{{var_name}}}")

        return ChainStep(
            step_order=order,
            name=f"删除{resource_name}",
            method=ep.method,
            url=url,
            headers={"Content-Type": "application/json"},
            expected_status=200,
            save_fields={},
            assertions=["删除应成功"],
        )

    def _build_crud_anomaly_chain(self, resource_name: str, crud_ops: dict[str, ApiEndpoint], query_endpoints: list[ApiEndpoint]) -> ChainLink | None:
        anomaly_steps = []
        step_order = 1

        create_ep = crud_ops["create"]
        create_step = self._make_crud_create_step(create_ep, step_order)
        anomaly_steps.append(create_step)
        step_order += 1

        delete_ep = crud_ops.get("delete")
        if not delete_ep:
            return None

        delete_url = delete_ep.path
        path_vars = re.findall(r"\{(\w+)\}", delete_url)
        for var_name in path_vars:
            placeholder = f"{{{var_name}}}"
            delete_url = delete_url.replace(placeholder, f"${{{var_name}}}")

        anomaly_steps.append(ChainStep(
            step_order=step_order,
            name=f"删除{resource_name}",
            method=delete_ep.method,
            url=delete_url,
            headers={"Content-Type": "application/json"},
            expected_status=200,
            save_fields={},
            assertions=["删除应成功"],
        ))
        step_order += 1

        anomaly_steps.append(ChainStep(
            step_order=step_order,
            name=f"重复删除{resource_name}（应被拒绝）",
            method=delete_ep.method,
            url=delete_url,
            headers={"Content-Type": "application/json"},
            expected_status=404,
            save_fields={},
            assertions=["已删除的资源不应能再次删除"],
        ))
        step_order += 1

        if query_endpoints:
            anomaly_steps.append(ChainStep(
                step_order=step_order,
                name=f"查询已删除的{resource_name}（应返回404）",
                method=HttpMethod.GET,
                url=query_endpoints[0].path,
                expected_status=404,
                save_fields={},
                assertions=["已删除的资源不应能查询到"],
            ))

        business_flow = " → ".join(s.name for s in anomaly_steps)

        return ChainLink(
            id=f"CHAIN_{resource_name}_crud_anomaly",
            name=f"{resource_name} CRUD异常链路",
            description=f"{resource_name}资源的CRUD异常链路测试（创建→删除→重复删除应404→查询应404）",
            business_flow=business_flow,
            steps=anomaly_steps,
            state_assertions=["重复删除应返回404", "删除后查询应返回404"],
            priority=7,
        )

    def _build_main_chain(self, create_ep, state_group, balance_endpoints, query_endpoints) -> ChainLink:
        chain_steps = []
        step_order = 1

        if balance_endpoints:
            initial_step = self._make_balance_initial_step(balance_endpoints[0], step_order)
            chain_steps.append(initial_step)
            step_order += 1

        create_step = self._make_create_step(create_ep, step_order)
        chain_steps.append(create_step)
        step_order += 1

        if balance_endpoints:
            deduct_step = self._make_balance_check_step(balance_endpoints[0], step_order, "检查扣减后状态")
            chain_steps.append(deduct_step)
            step_order += 1

        if query_endpoints:
            query_step = self._make_query_step(query_endpoints[0], step_order, "查询创建后状态")
            chain_steps.append(query_step)
            step_order += 1

        for state_name, ep in state_group.items():
            if state_name in ("create", "query", "CANCELLED", "REJECTED", "REFUNDED"):
                continue

            state_step = self._make_state_step(ep, state_name, step_order, create_ep)
            chain_steps.append(state_step)
            step_order += 1

            if query_endpoints:
                query_step = self._make_query_step(query_endpoints[0], step_order, f"查询{state_name}后状态")
                chain_steps.append(query_step)
                step_order += 1

        cancel_ep = state_group.get("CANCELLED")
        if cancel_ep:
            cancel_step = self._make_state_step(cancel_ep, "CANCELLED", step_order, create_ep)
            chain_steps.append(cancel_step)
            step_order += 1

            if balance_endpoints:
                restore_step = self._make_balance_restore_step(balance_endpoints[0], step_order)
                chain_steps.append(restore_step)
                step_order += 1

            if query_endpoints:
                final_query = self._make_query_step(query_endpoints[0], step_order, "查询最终状态")
                chain_steps.append(final_query)

        business_flow = " → ".join(s.name for s in chain_steps)

        state_assertions = []
        if balance_endpoints:
            state_assertions.append("取消后资源数量应恢复到初始值")
        state_assertions.append("每个状态转换后查询应返回正确状态")

        return ChainLink(
            id=f"CHAIN_{create_ep.name}_main",
            name=f"{create_ep.name}主链路",
            description=f"{create_ep.method.value} {create_ep.path} 的完整业务链路测试（创建→审批→取消→恢复）",
            business_flow=business_flow,
            steps=chain_steps,
            state_assertions=state_assertions,
            priority=10,
        )

    def _build_reject_chain(self, create_ep, state_group, balance_endpoints, query_endpoints) -> ChainLink | None:
        reject_ep = state_group.get("REJECTED")
        if not reject_ep:
            return None

        chain_steps = []
        step_order = 1

        if balance_endpoints:
            initial_step = self._make_balance_initial_step(balance_endpoints[0], step_order)
            chain_steps.append(initial_step)
            step_order += 1

        create_step = self._make_create_step(create_ep, step_order)
        chain_steps.append(create_step)
        step_order += 1

        if balance_endpoints:
            deduct_step = self._make_balance_check_step(balance_endpoints[0], step_order, "检查扣减后状态")
            chain_steps.append(deduct_step)
            step_order += 1

        reject_step = self._make_state_step(reject_ep, "REJECTED", step_order, create_ep)
        chain_steps.append(reject_step)
        step_order += 1

        if balance_endpoints:
            restore_step = self._make_balance_restore_step(balance_endpoints[0], step_order)
            chain_steps.append(restore_step)
            step_order += 1

        if query_endpoints:
            final_query = self._make_query_step(query_endpoints[0], step_order, "查询拒绝后状态")
            chain_steps.append(final_query)

        business_flow = " → ".join(s.name for s in chain_steps)

        state_assertions = []
        if balance_endpoints:
            state_assertions.append("拒绝后资源数量应恢复到初始值")
        state_assertions.append("拒绝后状态应为REJECTED")

        return ChainLink(
            id=f"CHAIN_{create_ep.name}_reject",
            name=f"{create_ep.name}拒绝链路",
            description=f"{create_ep.method.value} {create_ep.path} 的拒绝链路测试（创建→拒绝→恢复）",
            business_flow=business_flow,
            steps=chain_steps,
            state_assertions=state_assertions,
            priority=9,
        )

    def _build_boundary_chain(self, create_ep, state_group, balance_endpoints, query_endpoints, analysis) -> ChainLink | None:
        boundary_body = self._infer_boundary_body(create_ep, analysis)
        if not boundary_body:
            return None

        chain_steps = []
        step_order = 1

        if balance_endpoints:
            initial_step = self._make_balance_initial_step(balance_endpoints[0], step_order)
            chain_steps.append(initial_step)
            step_order += 1

        create_step = ChainStep(
            step_order=step_order,
            name="创建（边界值）",
            method=create_ep.method,
            url=create_ep.path,
            headers={"Content-Type": "application/json"},
            body=boundary_body,
            expected_status=400,
            save_fields={},
            assertions=["应拒绝超出资源限制的请求"],
        )
        chain_steps.append(create_step)

        business_flow = " → ".join(s.name for s in chain_steps)

        return ChainLink(
            id=f"CHAIN_{create_ep.name}_boundary",
            name=f"{create_ep.name}边界链路",
            description=f"{create_ep.method.value} {create_ep.path} 的边界值链路测试（超出余额/数量限制）",
            business_flow=business_flow,
            steps=chain_steps,
            state_assertions=["超出资源限制的请求应被拒绝"],
            priority=8,
        )

    def _build_anomaly_chain(self, create_ep, state_group, balance_endpoints, query_endpoints) -> ChainLink | None:
        anomaly_steps = []
        step_order = 1

        create_step = self._make_create_step(create_ep, step_order)
        anomaly_steps.append(create_step)
        step_order += 1

        approved_ep = state_group.get("APPROVED")
        cancelled_ep = state_group.get("CANCELLED")

        if not approved_ep and not cancelled_ep:
            return None

        if approved_ep:
            approve_step = self._make_state_step(approved_ep, "APPROVED", step_order, create_ep)
            anomaly_steps.append(approve_step)
            step_order += 1

            url = approved_ep.path
            path_vars = re.findall(r"\{(\w+)\}", url)
            for var_name in path_vars:
                placeholder = f"{{{var_name}}}"
                url = url.replace(placeholder, f"${{{var_name}}}")

            body = self._infer_request_body(approved_ep)
            if not body and approved_ep.method in (HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH):
                body = {"approverId": "M001", "approved": True, "comment": "重复审批"}

            anomaly_steps.append(ChainStep(
                step_order=step_order,
                name="重复审批（应被拒绝）",
                method=approved_ep.method,
                url=url,
                headers={"Content-Type": "application/json"},
                body=body if body else None,
                expected_status=409,
                save_fields={},
                assertions=["已审批的资源不应被再次审批"],
            ))
            step_order += 1

        if cancelled_ep and approved_ep:
            cancel_step = self._make_state_step(cancelled_ep, "CANCELLED", step_order, create_ep)
            anomaly_steps.append(cancel_step)
            step_order += 1

            url = approved_ep.path
            path_vars = re.findall(r"\{(\w+)\}", url)
            for var_name in path_vars:
                placeholder = f"{{{var_name}}}"
                url = url.replace(placeholder, f"${{{var_name}}}")

            body = self._infer_request_body(approved_ep)
            if not body and approved_ep.method in (HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH):
                body = {"approverId": "M001", "approved": True, "comment": "取消后再审批"}

            anomaly_steps.append(ChainStep(
                step_order=step_order,
                name="取消后再审批（应被拒绝）",
                method=approved_ep.method,
                url=url,
                headers={"Content-Type": "application/json"},
                body=body if body else None,
                expected_status=409,
                save_fields={},
                assertions=["已取消的资源不应被再次审批"],
            ))
            step_order += 1

        if cancelled_ep:
            url = cancelled_ep.path
            path_vars = re.findall(r"\{(\w+)\}", url)
            for var_name in path_vars:
                placeholder = f"{{{var_name}}}"
                url = url.replace(placeholder, f"${{{var_name}}}")

            body = self._infer_request_body(cancelled_ep)
            if not body and cancelled_ep.method in (HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH):
                body = {"reason": "重复取消"}

            anomaly_steps.append(ChainStep(
                step_order=step_order,
                name="重复取消（应被拒绝）",
                method=cancelled_ep.method,
                url=url,
                headers={"Content-Type": "application/json"},
                body=body if body else None,
                expected_status=409,
                save_fields={},
                assertions=["已取消的资源不应被再次取消"],
            ))

        business_flow = " → ".join(s.name for s in anomaly_steps)

        return ChainLink(
            id=f"CHAIN_{create_ep.name}_anomaly",
            name=f"{create_ep.name}异常发现链路",
            description=f"{create_ep.method.value} {create_ep.path} 的异常发现链路测试（重复操作应被拒绝）",
            business_flow=business_flow,
            steps=anomaly_steps,
            state_assertions=["重复操作应被拒绝"],
            priority=7,
        )

    def _infer_boundary_body(self, create_ep, analysis) -> dict | None:
        normal_body = self._infer_request_body(create_ep)
        if not normal_body:
            return None

        boundary_body = dict(normal_body)

        for key, value in boundary_body.items():
            if isinstance(value, int):
                if key in ("days", "quantity", "amount", "count", "leaveDays"):
                    boundary_body[key] = 9999
                elif key in ("employeeId", "customerId", "userId", "orderId"):
                    pass
            elif isinstance(value, str):
                if key in ("leaveType", "type"):
                    boundary_body[key] = "INVALID_TYPE"

        if "days" in boundary_body and isinstance(boundary_body["days"], int):
            boundary_body["days"] = 9999

        if boundary_body == normal_body:
            return None

        return boundary_body

    def _make_balance_initial_step(self, balance_ep, order) -> ChainStep:
        balance_url = self._resolve_balance_url(balance_ep)
        return ChainStep(
            step_order=order,
            name="查询初始状态",
            method=HttpMethod.GET,
            url=balance_url,
            save_fields={"initial_state": ""},
            assertions=["应返回初始资源数量"],
        )

    def _make_balance_check_step(self, balance_ep, order, name) -> ChainStep:
        balance_url = self._resolve_balance_url(balance_ep)
        return ChainStep(
            step_order=order,
            name=name,
            method=HttpMethod.GET,
            url=balance_url,
            assertions=["资源数量应已扣减"],
        )

    def _make_balance_restore_step(self, balance_ep, order) -> ChainStep:
        balance_url = self._resolve_balance_url(balance_ep)
        return ChainStep(
            step_order=order,
            name="检查恢复",
            method=HttpMethod.GET,
            url=balance_url,
            save_fields={"final_state": ""},
            assertions=["资源数量应恢复到初始值"],
        )

    def _make_query_step(self, query_ep, order, name) -> ChainStep:
        query_url = query_ep.path
        path_vars = re.findall(r"\{(\w+)\}", query_url)
        for var_name in path_vars:
            placeholder = f"{{{var_name}}}"
            query_url = query_url.replace(placeholder, f"${{{var_name}}}")

        return ChainStep(
            step_order=order,
            name=name,
            method=HttpMethod.GET,
            url=query_url,
            assertions=["状态应正确"],
        )

    def _resolve_balance_url(self, balance_ep) -> str:
        balance_url = balance_ep.path
        path_vars = re.findall(r"\{(\w+)\}", balance_url)
        for var_name in path_vars:
            placeholder = f"{{{var_name}}}"
            if "employee" in var_name.lower():
                balance_url = balance_url.replace(placeholder, "E001")
            elif "customer" in var_name.lower():
                balance_url = balance_url.replace(placeholder, "C001")
            elif "user" in var_name.lower():
                balance_url = balance_url.replace(placeholder, "U001")
            else:
                balance_url = balance_url.replace(placeholder, "E001")
        return balance_url

    def _review_chains_with_llm(self, chains: list[ChainLink], analysis: CodeAnalysis) -> list[ChainLink]:
        endpoints_summary = "\n".join(f"- [{ep.method.value}] {ep.path}: {ep.name}" for ep in analysis.endpoints)

        for chain in chains:
            steps_desc = "\n".join(
                f"Step {s.step_order}: {s.name} | {s.method.value} {s.url} | body={s.body} | assertions={s.assertions}"
                for s in chain.steps
            )

            prompt = CHAIN_REVIEW_USER.replace("{chain_description}", chain.business_flow).replace("{chain_steps}", steps_desc).replace("{endpoints_summary}", endpoints_summary)

            try:
                response = self.llm_caller.invoke(CHAIN_REVIEW_SYSTEM, prompt)
                review = self._parse_chain_review(response)
                if review and not review.get("is_valid", True):
                    for assertion in review.get("suggested_assertions", []):
                        if assertion not in chain.state_assertions:
                            chain.state_assertions.append(assertion)
            except Exception:
                pass

        return chains

    def _parse_chain_review(self, response: str) -> dict | None:
        import json
        json_match = None
        for block in response.split("```"):
            if "json" in block[:10]:
                json_match = block.split("json", 1)[1].strip()
                break
        if not json_match:
            start = response.find("{")
            end = response.rfind("}") + 1
            if start >= 0 and end > start:
                json_match = response[start:end]
        if json_match:
            try:
                return json.loads(json_match)
            except json.JSONDecodeError:
                return None
        return None

    def _group_by_state_transition(self, endpoints: list[ApiEndpoint]) -> list[dict[str, ApiEndpoint]]:
        resource_groups: dict[str, dict[str, ApiEndpoint]] = {}

        for ep in endpoints:
            path_parts = ep.path.strip("/").split("/")
            if len(path_parts) >= 2:
                resource = path_parts[1]
            elif path_parts:
                resource = path_parts[0]
            else:
                resource = ep.path

            singular_map = {
                "leaves": "leave", "orders": "order", "tasks": "task",
                "tickets": "ticket", "requests": "request", "applications": "application",
                "products": "product", "items": "item", "invoices": "invoice",
                "payments": "payment", "shipments": "shipment", "refunds": "refund",
            }
            if resource in singular_map:
                group_key = resource
            elif resource in ("employees", "customers", "users", "accounts", "departments", "teams"):
                continue
            else:
                group_key = resource

            if group_key not in resource_groups:
                resource_groups[group_key] = {}

            state = self._infer_state_role(ep)
            if state:
                resource_groups[group_key][state] = ep

        return [g for g in resource_groups.values() if len(g) >= 2]

    def _infer_state_role(self, ep: ApiEndpoint) -> str | None:
        name_lower = ep.name.lower()
        path_lower = ep.path.lower()

        if ep.method == HttpMethod.POST and not any(k in path_lower for k in ["approve", "confirm", "cancel", "refund", "reject", "deliver", "ship", "complete", "close", "finish", "done"]):
            return "create"

        for state, keywords in self.STATE_KEYWORDS.items():
            for kw in keywords:
                if kw in name_lower or kw in path_lower:
                    return state

        if ep.method == HttpMethod.GET:
            path_vars = re.findall(r"\{(\w+)\}", ep.path)
            if path_vars and not any(k in path_lower for k in ["customers", "users", "employees", "accounts", "list", "search", "all"]):
                return "query"

        if ep.method == HttpMethod.DELETE:
            if any(k in name_lower for k in ["cancel", "withdraw", "abort", "revoke", "remove", "delete"]):
                return "CANCELLED"
            return None

        return None

    def _find_balance_endpoints(self, endpoints: list[ApiEndpoint]) -> list[ApiEndpoint]:
        results = []
        for ep in endpoints:
            path_lower = ep.path.lower()
            name_lower = ep.name.lower()
            if any(kw in path_lower or kw in name_lower for kw in self.BALANCE_KEYWORDS):
                if ep.method == HttpMethod.GET:
                    results.append(ep)
        return results

    def _find_query_endpoints(self, endpoints: list[ApiEndpoint]) -> list[ApiEndpoint]:
        results = []
        for ep in endpoints:
            if ep.method == HttpMethod.GET:
                path_vars = re.findall(r"\{(\w+)\}", ep.path)
                if path_vars and not any(k in ep.path.lower() for k in ["customers", "users", "employees", "accounts", "list", "search", "all"]):
                    results.append(ep)
        return results

    def _filter_query_by_resource(self, all_queries: list[ApiEndpoint], create_ep: ApiEndpoint) -> list[ApiEndpoint]:
        create_path_parts = [p for p in create_ep.path.split("/") if p and not p.startswith("{")]
        if len(create_path_parts) >= 2:
            resource_segment = create_path_parts[-1]
        elif create_path_parts:
            resource_segment = create_path_parts[-1]
        else:
            return all_queries[:1] if all_queries else []

        filtered = []
        for q in all_queries:
            q_path_parts = [p for p in q.path.split("/") if p and not p.startswith("{")]
            if len(q_path_parts) >= 2:
                q_resource = q_path_parts[-1]
                if q_resource == resource_segment:
                    filtered.append(q)
            elif len(q_path_parts) == 1:
                if q_path_parts[0] == resource_segment:
                    filtered.append(q)

        return filtered if filtered else all_queries[:1]

    def _make_create_step(self, ep: ApiEndpoint, order: int) -> ChainStep:
        body = self._infer_request_body(ep)

        save_fields = {}
        path_vars = re.findall(r"\{(\w+)\}", ep.path)
        for var_name in path_vars:
            save_fields[var_name] = var_name
        if not save_fields:
            id_field_names = ["id", "leaveId", "orderId", "taskId", "ticketId", "requestId", "applicationId"]
            for id_name in id_field_names:
                save_fields[id_name] = id_name

        return ChainStep(
            step_order=order,
            name=f"创建{ep.name}",
            method=ep.method,
            url=ep.path,
            headers={"Content-Type": "application/json"},
            body=body,
            expected_status=200,
            save_fields=save_fields,
            assertions=["应返回创建的资源ID", "状态应为PENDING"],
        )

    def _infer_request_body(self, ep: ApiEndpoint) -> dict:
        body = {}
        has_dto_param = False

        for p in ep.parameters:
            if p.location == "body":
                simple_types = ("String", "string", "Integer", "int", "Long", "long",
                                "BigDecimal", "Double", "double", "Float", "float",
                                "Number", "Boolean", "boolean")
                if p.param_type in simple_types:
                    body[p.name] = self._param_default(p)
                else:
                    dto_fields = getattr(self, "dto_registry", {}).get(p.param_type)
                    if dto_fields:
                        for field_name, field_info in dto_fields.items():
                            body[field_name] = self._param_default_from_info(field_name, field_info)
                    else:
                        has_dto_param = True

        if has_dto_param or not body:
            body = self._expand_dto_from_source(ep, body)

        self._apply_common_defaults(body)
        return body

    def _param_default_from_info(self, field_name: str, field_info: dict) -> str | int | float | bool:
        name_lower = field_name.lower()
        field_type = field_info.get("type", "String")

        if "employee" in name_lower:
            return "E001"
        if "customer" in name_lower:
            return "C001"
        if "user" in name_lower:
            return "U001"
        if "approver" in name_lower:
            return "M001"
        if "reason" in name_lower or "comment" in name_lower:
            return "测试原因"
        if "type" in name_lower or "leaveType" in name_lower:
            return "ANNUAL"
        if "date" in name_lower and "start" in name_lower:
            return "2025-06-16"
        if "date" in name_lower and "end" in name_lower:
            return "2025-06-17"
        if field_type in ("Integer", "int", "Long", "long", "BigDecimal", "Double", "double", "Float", "float", "Number"):
            return 2
        if field_type in ("Boolean", "boolean"):
            return True
        return "test_value"

    def _param_default(self, p) -> str | int | float | bool:
        name_lower = p.name.lower()
        if "employee" in name_lower:
            return "E001"
        if "customer" in name_lower:
            return "C001"
        if "user" in name_lower:
            return "U001"
        if "approver" in name_lower:
            return "M001"
        if "reason" in name_lower or "comment" in name_lower:
            return "测试原因"
        if "type" in name_lower or "leaveType" in name_lower:
            return "ANNUAL"
        if "date" in name_lower and "start" in name_lower:
            return "2025-06-16"
        if "date" in name_lower and "end" in name_lower:
            return "2025-06-17"
        if p.param_type in ("Integer", "int", "Long", "long", "BigDecimal", "Double", "double", "Float", "float", "Number"):
            return 2
        if p.param_type in ("Boolean", "boolean"):
            return True
        return "test_value"

    def _expand_dto_from_source(self, ep: ApiEndpoint, existing: dict) -> dict:
        body = dict(existing)
        source = ep.source_code

        dto_fields = {
            "employeeId": "E001",
            "customerId": "C001",
            "userId": "U001",
            "orderId": "ORD-001",
            "leaveType": "ANNUAL",
            "type": "ANNUAL",
            "startDate": "2025-06-16",
            "endDate": "2025-06-17",
            "reason": "家中有事需要处理",
            "comment": "同意",
            "description": "测试描述",
            "name": "测试名称",
            "title": "测试标题",
            "amount": 100,
            "quantity": 1,
            "days": 2,
            "price": 99.9,
            "status": "PENDING",
            "approverId": "M001",
            "approved": True,
        }

        for field, default in dto_fields.items():
            if field not in body:
                patterns = [
                    f"request.get{field[0].upper()}{field[1:]}",
                    f"request.is{field[0].upper()}{field[1:]}",
                    f"request.{field}",
                    f".get{field[0].upper()}{field[1:]}()",
                    f".is{field[0].upper()}{field[1:]}()",
                    f"\"{field}\"",
                ]
                for pattern in patterns:
                    if pattern in source:
                        body[field] = default
                        break

        if not body and ep.method in (HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH):
            path_lower = ep.path.lower()
            if "leave" in path_lower:
                body = {"employeeId": "E001", "leaveType": "ANNUAL", "startDate": "2025-06-16", "endDate": "2025-06-17", "reason": "家中有事需要处理"}
            elif "order" in path_lower:
                body = {"customerId": "C001", "productId": "P001", "quantity": 1}
            elif "approve" in path_lower:
                body = {"approverId": "M001", "approved": True, "comment": "同意"}
            elif "cancel" in path_lower:
                body = {"reason": "临时变更计划"}

        return body

    def _apply_common_defaults(self, body: dict) -> dict:
        if "leaveType" in body:
            body["leaveType"] = "ANNUAL"
        if "startDate" in body and body["startDate"] == "test_value":
            body["startDate"] = "2025-06-16"
        if "endDate" in body and body["endDate"] == "test_value":
            body["endDate"] = "2025-06-17"
        if "reason" in body and body["reason"] == "test_value":
            body["reason"] = "家中有事需要处理"
        return body

    def _make_state_step(self, ep: ApiEndpoint, state_name: str, order: int, create_ep: ApiEndpoint) -> ChainStep:
        url = ep.path
        path_vars = re.findall(r"\{(\w+)\}", url)
        for var_name in path_vars:
            placeholder = f"{{{var_name}}}"
            url = url.replace(placeholder, f"${{{var_name}}}")

        body = self._infer_request_body(ep)

        if not body and ep.method in (HttpMethod.POST, HttpMethod.PUT, HttpMethod.PATCH):
            if "approve" in ep.path.lower():
                body = {"approverId": "M001", "approved": state_name == "APPROVED", "comment": "同意"}
            elif "cancel" in ep.path.lower():
                body = {"reason": "临时变更计划"}
            elif "reject" in ep.path.lower():
                body = {"approverId": "M001", "approved": False, "comment": "不同意"}

        query_params = {}
        for p in ep.parameters:
            if p.location == "query":
                query_params[p.name] = self._param_default(p)

        return ChainStep(
            step_order=order,
            name=f"{state_name}操作",
            method=ep.method,
            url=url,
            headers={"Content-Type": "application/json"},
            body=body if body else None,
            query_params=query_params,
            expected_status=200,
            assertions=[f"状态应变为{state_name}"],
        )
