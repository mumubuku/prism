import httpx
import json
import time
from prism.models.schemas import (
    TestStep, TestExecution, TestSuite, TestReport,
    HttpRequestLog, HttpResponseLog,
)
from prism.models.config import PrismConfig


class ApiInvoker:

    def __init__(self, config: PrismConfig):
        self.config = config
        self.base_url = config.target.base_url.rstrip("/")
        self.timeout = config.strategy.request_timeout_seconds
        self.session_headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        self.auth_token: str | None = None

    def set_auth_token(self, token: str, header_name: str = "Authorization", prefix: str = "Bearer "):
        self.auth_token = token
        self.session_headers[header_name] = f"{prefix}{token}"

    def execute_step(self, step: TestStep) -> TestExecution:
        url = self._build_url(step.url, step.query_params)
        headers = {**self.session_headers, **step.headers}
        body = step.body

        request_log = HttpRequestLog(
            method=step.method.value,
            url=url,
            headers=headers,
            body=body,
            query_params=step.query_params,
        )

        start_time = time.time()
        try:
            with httpx.Client(timeout=self.timeout, verify=False) as client:
                response = client.request(
                    method=step.method.value,
                    url=url,
                    headers=headers,
                    json=body if body else None,
                )

            elapsed = (time.time() - start_time) * 1000

            try:
                resp_body = response.json()
            except Exception:
                resp_body = response.text

            response_log = HttpResponseLog(
                status_code=response.status_code,
                headers=dict(response.headers),
                body=resp_body,
                elapsed_ms=elapsed,
            )

            passed = self._check_response(step, response_log)

            return TestExecution(
                test_case_id="",
                test_case_name=step.name,
                passed=passed,
                request=request_log,
                response=response_log,
                execution_time_ms=elapsed,
            )

        except httpx.TimeoutException:
            elapsed = (time.time() - start_time) * 1000
            return TestExecution(
                test_case_id="",
                test_case_name=step.name,
                passed=False,
                request=request_log,
                error_message=f"Request timed out after {self.timeout}s",
                execution_time_ms=elapsed,
            )
        except Exception as e:
            elapsed = (time.time() - start_time) * 1000
            return TestExecution(
                test_case_id="",
                test_case_name=step.name,
                passed=False,
                request=request_log,
                error_message=str(e),
                execution_time_ms=elapsed,
            )

    def execute_test_case(self, test_case, setup_results: dict | None = None) -> TestExecution:
        setup_context = setup_results or {}

        for setup_step in test_case.setup_steps:
            setup_exec = self.execute_step(setup_step)
            if not setup_exec.passed:
                return TestExecution(
                    test_case_id=test_case.id,
                    test_case_name=test_case.name,
                    passed=False,
                    error_message=f"Setup step failed: {setup_step.name} - {setup_exec.error_message}",
                )
            if setup_exec.response and isinstance(setup_exec.response.body, dict):
                setup_context.update(setup_exec.response.body)

        all_assertions = []
        overall_passed = True

        for step in test_case.steps:
            resolved_step = self._resolve_variables(step, setup_context)
            execution = self.execute_step(resolved_step)

            if not execution.passed:
                overall_passed = False

            if execution.response:
                for assertion in step.assertions:
                    result = self._evaluate_assertion(assertion, execution.response)
                    all_assertions.append(result)
                    if not result.get("passed", False):
                        overall_passed = False

            if setup_context is not None and execution.response and isinstance(execution.response.body, dict):
                setup_context.update(execution.response.body)

        for teardown_step in test_case.teardown_steps:
            self.execute_step(teardown_step)

        return TestExecution(
            test_case_id=test_case.id,
            test_case_name=test_case.name,
            passed=overall_passed,
            assertion_results=all_assertions,
        )

    def execute_suite(self, suite: TestSuite) -> TestReport:
        executions = []
        for tc in suite.test_cases:
            if self.config.verbose:
                print(f"  [Invoker] Executing: {tc.name} ({tc.test_type.value})")

            execution = self.execute_test_case(tc)
            executions.append(execution)

            status = "PASS" if execution.passed else "FAIL"
            if self.config.verbose:
                detail = ""
                if not execution.passed:
                    detail = f" - {execution.error_message or 'Assertion failed'}"
                    if execution.response:
                        detail += f" [HTTP {execution.response.status_code}]"
                print(f"    {status}{detail}")

        report = TestReport(suite_name=suite.target_api, executions=executions)
        report.compute_summary()
        return report

    def _build_url(self, path: str, query_params: dict | None = None) -> str:
        url = f"{self.base_url}{path}"
        if query_params:
            params = "&".join(f"{k}={v}" for k, v in query_params.items() if v is not None)
            if params:
                url += f"?{params}"
        return url

    def _check_response(self, step: TestStep, response: HttpResponseLog) -> bool:
        if step.expected_status and response.status_code != step.expected_status:
            return False

        if isinstance(response.body, dict):
            body_str = json.dumps(response.body)
        elif isinstance(response.body, str):
            body_str = response.body
        else:
            body_str = ""

        for expected in step.expected_body_contains:
            if expected not in body_str:
                return False

        for not_expected in step.expected_body_not_contains:
            if not_expected in body_str:
                return False

        return True

    def _evaluate_assertion(self, assertion: str, response: HttpResponseLog) -> dict:
        body = response.body if isinstance(response.body, dict) else {}
        body_str = json.dumps(body) if isinstance(body, dict) else str(body)

        passed = True
        detail = ""

        if "status code" in assertion.lower():
            expected_code = int("".join(filter(str.isdigit, assertion)) or 0)
            if expected_code and response.status_code != expected_code:
                passed = False
                detail = f"Expected {expected_code}, got {response.status_code}"

        elif "should contain" in assertion.lower() or "should have" in assertion.lower():
            keyword = assertion.split("contain")[-1].strip().strip("'\"")
            if keyword and keyword not in body_str:
                passed = False
                detail = f"Body does not contain '{keyword}'"

        elif "should not" in assertion.lower():
            keyword = assertion.split("not")[-1].strip().strip("'\"")
            if keyword and keyword in body_str:
                passed = False
                detail = f"Body should not contain '{keyword}'"

        elif "should be" in assertion.lower():
            parts = assertion.split("should be")
            if len(parts) >= 2:
                field = parts[0].strip()
                expected_val = parts[1].strip().strip("'\"")
                actual = self._get_nested_value(body, field)
                if actual is not None and str(actual) != expected_val:
                    passed = False
                    detail = f"Field '{field}': expected '{expected_val}', got '{actual}'"

        return {"assertion": assertion, "passed": passed, "detail": detail}

    def _get_nested_value(self, data: dict, path: str):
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

    def _resolve_variables(self, step: TestStep, context: dict) -> TestStep:
        if not context:
            return step

        import copy
        resolved = copy.deepcopy(step)

        if resolved.body and isinstance(resolved.body, dict):
            resolved.body = self._resolve_dict(resolved.body, context)

        if resolved.url:
            for key, val in context.items():
                placeholder = "{" + str(key) + "}"
                if placeholder in resolved.url:
                    resolved.url = resolved.url.replace(placeholder, str(val))

        if resolved.query_params:
            resolved.query_params = self._resolve_dict(resolved.query_params, context)

        return resolved

    def _resolve_dict(self, d: dict, context: dict) -> dict:
        result = {}
        for k, v in d.items():
            if isinstance(v, str):
                for ck, cv in context.items():
                    placeholder = "{" + str(ck) + "}"
                    v = v.replace(placeholder, str(cv))
                result[k] = v
            elif isinstance(v, dict):
                result[k] = self._resolve_dict(v, context)
            else:
                result[k] = v
        return result

    def health_check(self) -> bool:
        try:
            with httpx.Client(timeout=5.0, verify=False) as client:
                response = client.get(f"{self.base_url}/actuator/health")
                return response.status_code == 200
        except Exception:
            try:
                with httpx.Client(timeout=5.0, verify=False) as client:
                    response = client.get(self.base_url)
                    return response.status_code < 500
            except Exception:
                return False
