import json
from prism.models.schemas import TestExecution


class AssertionChecker:

    def check_execution(self, execution: TestExecution) -> list[dict]:
        issues = []

        if execution.error_message:
            issues.append({
                "type": "request_error",
                "severity": "high",
                "message": execution.error_message,
                "test": execution.test_case_name,
            })
            return issues

        if execution.response is None:
            issues.append({
                "type": "no_response",
                "severity": "critical",
                "message": "No response received",
                "test": execution.test_case_name,
            })
            return issues

        resp = execution.response

        if resp.status_code >= 500:
            issues.append({
                "type": "server_error",
                "severity": "critical",
                "message": f"Server returned {resp.status_code}",
                "status_code": resp.status_code,
                "test": execution.test_case_name,
            })

        if resp.status_code == 404 and execution.passed is False:
            issues.append({
                "type": "endpoint_not_found",
                "severity": "high",
                "message": "API endpoint not found (404)",
                "test": execution.test_case_name,
            })

        if isinstance(resp.body, dict):
            body = resp.body

            if "error" in body and resp.status_code < 500:
                issues.append({
                    "type": "business_error",
                    "severity": "medium",
                    "message": f"Business error: {body.get('error', body.get('message', 'unknown'))}",
                    "response_body": body,
                    "test": execution.test_case_name,
                })

            if "exception" in body or "trace" in body:
                issues.append({
                    "type": "stack_trace_exposed",
                    "severity": "high",
                    "message": "Stack trace exposed in response - potential security issue",
                    "test": execution.test_case_name,
                })

            if resp.status_code == 200 and "data" not in body and "result" not in body and "id" not in body:
                if not any(k in body for k in ["orderId", "customerId", "status", "message", "token"]):
                    issues.append({
                        "type": "unexpected_response_format",
                        "severity": "low",
                        "message": "Response format doesn't match expected structure",
                        "response_body": body,
                        "test": execution.test_case_name,
                    })

        for assertion_result in execution.assertion_results:
            if not assertion_result.get("passed", True):
                issues.append({
                    "type": "assertion_failed",
                    "severity": "medium",
                    "message": f"Assertion failed: {assertion_result.get('assertion', '')} - {assertion_result.get('detail', '')}",
                    "test": execution.test_case_name,
                })

        return issues

    def compare_with_expected(self, execution: TestExecution, expected_behavior: str) -> str | None:
        if execution.passed:
            return None

        if execution.response is None:
            return f"Expected: {expected_behavior}, but got no response"

        resp = execution.response
        actual = f"HTTP {resp.status_code}"
        if isinstance(resp.body, dict):
            actual += f" - {json.dumps(resp.body, ensure_ascii=False)[:200]}"

        return f"Expected: {expected_behavior}, but got: {actual}"
