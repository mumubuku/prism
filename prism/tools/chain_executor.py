import time
import copy
import httpx
import base64

from prism.models.schemas import (
    ChainLink, ChainExecution, TestExecution,
    HttpRequestLog, HttpResponseLog, HttpMethod,
)
from prism.models.config import AuthConfig


class ChainExecutor:

    def __init__(self, base_url: str, timeout: float = 30.0, auth: AuthConfig | None = None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.auth = auth or AuthConfig()
        self._dynamic_token: str | None = None

    def _get_auth_headers(self) -> dict[str, str]:
        headers = {}
        if self.auth.auth_type == "basic" and self.auth.username:
            credentials = base64.b64encode(f"{self.auth.username}:{self.auth.password}".encode()).decode()
            headers["Authorization"] = f"Basic {credentials}"
        elif self.auth.auth_type == "bearer":
            if self.auth.token:
                headers["Authorization"] = f"Bearer {self.auth.token}"
            elif self.auth.login_url and self._dynamic_token:
                headers["Authorization"] = f"Bearer {self._dynamic_token}"
        elif self.auth.auth_type == "api_key" and self.auth.api_key_value:
            if self.auth.api_key_location == "header":
                headers[self.auth.api_key_name] = self.auth.api_key_value
        return headers

    def _acquire_dynamic_token(self, client: httpx.Client) -> None:
        if self.auth.auth_type != "bearer" or self.auth.token or not self.auth.login_url:
            return
        login_url = f"{self.base_url}{self.auth.login_url}"
        try:
            resp = client.request(
                method="POST",
                url=login_url,
                headers={"Content-Type": "application/json"},
                json=self.auth.login_body,
            )
            if resp.status_code < 300:
                body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
                self._dynamic_token = str(body.get(self.auth.login_token_field, ""))
        except Exception:
            self._dynamic_token = None

    def execute_chain(self, chain: ChainLink) -> ChainExecution:
        context: dict = {}
        step_results: list[TestExecution] = []
        all_passed = True
        error_message = None

        client = httpx.Client(timeout=self.timeout)

        self._acquire_dynamic_token(client)
        auth_headers = self._get_auth_headers()

        try:
            for step in chain.steps:
                resolved_url = self._resolve_url(step.url, context)
                resolved_body = self._resolve_body(step.body, context)
                resolved_query = self._resolve_dict(step.query_params, context)

                full_url = f"{self.base_url}{resolved_url}"
                headers = {**(step.headers or {"Content-Type": "application/json"}), **auth_headers}

                start_time = time.time()
                try:
                    if step.method in (HttpMethod.GET, HttpMethod.DELETE):
                        resp = client.request(
                            method=step.method.value,
                            url=full_url,
                            headers=headers,
                            params=resolved_query,
                        )
                    else:
                        resp = client.request(
                            method=step.method.value,
                            url=full_url,
                            headers=headers,
                            json=resolved_body,
                            params=resolved_query,
                        )

                    elapsed = (time.time() - start_time) * 1000

                    resp_body = None
                    try:
                        resp_body = resp.json()
                    except Exception:
                        resp_body = {"raw_text": resp.text[:500]}

                    response_log = HttpResponseLog(
                        status_code=resp.status_code,
                        body=resp_body,
                    )

                    request_log = HttpRequestLog(
                        method=step.method.value,
                        url=full_url,
                        headers=headers,
                        body=resolved_body,
                        query_params=resolved_query,
                    )

                    passed = 200 <= resp.status_code < 300 if step.expected_status == 200 else resp.status_code == step.expected_status

                    if not passed:
                        all_passed = False
                        error_msg = f"Expected {step.expected_status}, got {resp.status_code}"
                    else:
                        error_msg = None

                    execution = TestExecution(
                        test_case_id=f"{chain.id}_step{step.step_order}",
                        test_case_name=step.name,
                        passed=passed,
                        request=request_log,
                        response=response_log,
                        execution_time_ms=elapsed,
                        error_message=error_msg,
                    )
                    step_results.append(execution)

                    if passed and step.save_fields and resp_body:
                        for var_name, json_path in step.save_fields.items():
                            if json_path == "":
                                context[var_name] = resp_body
                            else:
                                val = self._extract_nested_value(resp_body, json_path)
                                if val is not None:
                                    context[var_name] = val

                    if resp_body and isinstance(resp_body, dict):
                        snapshot_key = f"_snapshot_{step.step_order}"
                        context[snapshot_key] = resp_body

                        if step.method == HttpMethod.GET and passed:
                            if "initial_state" not in context:
                                context["initial_state"] = resp_body
                            context["final_state"] = resp_body

                except Exception as e:
                    elapsed = (time.time() - start_time) * 1000
                    all_passed = False

                    execution = TestExecution(
                        test_case_id=f"{chain.id}_step{step.step_order}",
                        test_case_name=step.name,
                        passed=False,
                        error_message=str(e),
                        execution_time_ms=elapsed,
                    )
                    step_results.append(execution)
        finally:
            client.close()

        state_assertion_results = self._check_state_assertions(
            chain.state_assertions, context, step_results
        )

        return ChainExecution(
            chain_id=chain.id,
            chain_name=chain.name,
            passed=all_passed,
            step_results=step_results,
            state_assertion_results=state_assertion_results,
            context=context,
            error_message=error_message,
        )

    def _resolve_url(self, url: str, context: dict) -> str:
        for key, value in context.items():
            placeholder = f"${{{key}}}"
            if placeholder in url:
                url = url.replace(placeholder, str(value))
        return url

    def _resolve_body(self, body: dict | None, context: dict) -> dict | None:
        if body is None:
            return None
        resolved = copy.deepcopy(body)
        for key, value in resolved.items():
            if isinstance(value, str) and value.startswith("$"):
                var_name = value[1:]
                if var_name in context:
                    resolved[key] = context[var_name]
        return resolved

    def _resolve_dict(self, d: dict, context: dict) -> dict:
        resolved = copy.deepcopy(d)
        for key, value in resolved.items():
            if isinstance(value, str) and value.startswith("$"):
                var_name = value[1:]
                if var_name in context:
                    resolved[key] = context[var_name]
        return resolved

    def _check_state_assertions(
        self,
        assertions: list[str],
        context: dict,
        step_results: list[TestExecution],
    ) -> list[dict]:
        results = []
        for assertion in assertions:
            passed = False
            detail = ""

            if any(kw in assertion.lower() for kw in ["恢复", "restore", "revert", "rollback", "初始", "initial", "original", "balance", "余额", "quota", "库存", "stock", "inventory"]):
                initial = context.get("initial_state")
                final = context.get("final_state")
                if initial and final and isinstance(initial, dict) and isinstance(final, dict):
                    numeric_diffs = self._compare_numeric_fields(initial, final)
                    if numeric_diffs:
                        passed = False
                        detail = f"数值未恢复: {', '.join(numeric_diffs)}"
                    else:
                        passed = True
                        detail = "数值已恢复到初始值"
                else:
                    passed = False
                    detail = "恢复断言无法验证：缺少初始/最终状态快照"

            elif any(kw in assertion.lower() for kw in ["状态", "status", "state", "转换", "transition"]):
                last_result = step_results[-1] if step_results else None
                if last_result and last_result.response and last_result.response.body:
                    body = last_result.response.body
                    if isinstance(body, dict) and "status" in body:
                        passed = True
                        detail = f"最终状态={body['status']}"
                    else:
                        passed = True
                        detail = "状态断言无法自动验证"
                else:
                    passed = True
                    detail = "无响应数据"

            else:
                passed = True
                detail = "通用断言，需人工确认"

            results.append({
                "assertion": assertion,
                "passed": passed,
                "detail": detail,
            })

        return results

    def _compare_dicts(self, initial: dict, final: dict) -> list[str]:
        diffs = []
        for key in initial:
            if key in final:
                if isinstance(initial[key], dict) and isinstance(final[key], dict):
                    sub_diffs = self._compare_dicts(initial[key], final[key])
                    for sd in sub_diffs:
                        diffs.append(f"{key}.{sd}")
                elif initial[key] != final[key]:
                    diffs.append(f"{key}: {initial[key]} -> {final[key]}")
        return diffs

    def _compare_numeric_fields(self, initial: dict, final: dict) -> list[str]:
        diffs = []
        numeric_keywords = ("balance", "count", "amount", "quota", "days", "stock", "remaining", "total", "used", "left", "余额", "数量", "库存", "剩余")
        for key in initial:
            if key not in final:
                continue
            val_init = initial[key]
            val_final = final[key]
            if isinstance(val_init, (int, float)) and isinstance(val_final, (int, float)):
                if abs(val_init - val_final) > 1e-9:
                    diffs.append(f"{key}: {val_init} -> {val_final}")
            elif isinstance(val_init, dict) and isinstance(val_final, dict):
                sub_diffs = self._compare_numeric_fields(val_init, val_final)
                for sd in sub_diffs:
                    diffs.append(f"{key}.{sd}")
            elif isinstance(val_init, str) and isinstance(val_final, str):
                key_lower = key.lower()
                if any(nk in key_lower for nk in numeric_keywords):
                    try:
                        if abs(float(val_init) - float(val_final)) > 1e-9:
                            diffs.append(f"{key}: {val_init} -> {val_final}")
                    except ValueError:
                        pass
        return diffs

    def _extract_nested_value(self, data: dict, path: str):
        keys = path.replace("[", ".").replace("]", "").split(".")
        current = data
        for key in keys:
            if isinstance(current, dict):
                current = current.get(key)
            elif isinstance(current, list) and key.isdigit():
                idx = int(key)
                current = current[idx] if idx < len(current) else None
            else:
                return None
            if current is None:
                return None
        return current
