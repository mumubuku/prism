from prism.tools.assertion_checker import AssertionChecker
from prism.models.schemas import (
    TestExecution, HttpResponseLog,
)


class TestAssertionChecker:

    def setup_method(self):
        self.checker = AssertionChecker()

    def test_check_server_error(self):
        execution = TestExecution(
            test_case_id="1",
            test_case_name="test1",
            passed=False,
            response=HttpResponseLog(status_code=500, body={"error": "Internal Server Error"}),
        )
        issues = self.checker.check_execution(execution)
        assert any(i["type"] == "server_error" for i in issues)

    def test_check_stack_trace_exposed(self):
        execution = TestExecution(
            test_case_id="1",
            test_case_name="test1",
            passed=False,
            response=HttpResponseLog(
                status_code=500,
                body={"exception": "NullPointerException", "trace": "at com.example..."},
            ),
        )
        issues = self.checker.check_execution(execution)
        assert any(i["type"] == "stack_trace_exposed" for i in issues)

    def test_check_business_error(self):
        execution = TestExecution(
            test_case_id="1",
            test_case_name="test1",
            passed=False,
            response=HttpResponseLog(
                status_code=400,
                body={"error": "Customer ID cannot be null"},
            ),
        )
        issues = self.checker.check_execution(execution)
        assert any(i["type"] == "business_error" for i in issues)

    def test_check_no_issues_on_success(self):
        execution = TestExecution(
            test_case_id="1",
            test_case_name="test1",
            passed=True,
            response=HttpResponseLog(status_code=200, body={"orderId": "ORD-123"}),
        )
        issues = self.checker.check_execution(execution)
        assert len(issues) == 0

    def test_check_request_error(self):
        execution = TestExecution(
            test_case_id="1",
            test_case_name="test1",
            passed=False,
            error_message="Connection refused",
        )
        issues = self.checker.check_execution(execution)
        assert any(i["type"] == "request_error" for i in issues)

    def test_compare_with_expected(self):
        execution = TestExecution(
            test_case_id="1",
            test_case_name="test1",
            passed=False,
            response=HttpResponseLog(status_code=500, body={"error": "NPE"}),
        )
        result = self.checker.compare_with_expected(execution, "Should return 400")
        assert result is not None
        assert "500" in result
