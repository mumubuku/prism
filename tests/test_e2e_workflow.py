
from prism.models.config import PrismConfig, LLMConfig, TargetConfig
from prism.models.schemas import (
    PrismState, CodeAnalysis, CodeFile, ApiEndpoint, ApiParameter, HttpMethod,
    TestSuite, TestCase, TestStep, TestType, BoundaryCondition,
    TestReport, TestExecution, HttpResponseLog, HttpRequestLog,
    BugReport, Severity,
)
from prism.tools.api_invoker import ApiInvoker
from prism.tools.assertion_checker import AssertionChecker
from prism.agents.test_designer import TestDesignerAgent
from prism.agents.bug_analyzer import BugAnalyzerAgent
from prism.utils.report import ReportGenerator


ORDER_CONTROLLER_CODE = '''package com.example.controller;

import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/orders")
public class OrderController {
    @PostMapping
    public Order createOrder(@RequestBody CreateOrderRequest request) {
        return orderService.createOrder(request.getCustomerId(), request.getAmount());
    }

    @GetMapping("/{orderId}")
    public Order getOrder(@PathVariable String orderId) {
        return orderService.findOrder(orderId);
    }

    @PostMapping("/{orderId}/confirm")
    public Order confirmOrder(@PathVariable String orderId) {
        return orderService.confirmOrder(orderId);
    }

    @DeleteMapping("/{orderId}")
    public Order cancelOrder(@PathVariable String orderId, @RequestParam String reason) {
        return orderService.cancelOrder(orderId, reason);
    }
}
'''


class TestEndToEndWorkflow:

    def _make_config(self, base_url: str) -> PrismConfig:
        return PrismConfig(
            llm=LLMConfig(model_name="qwen-plus", api_key="test-key"),
            target=TargetConfig(base_url=base_url),
        )

    def test_full_workflow_with_mock_data(self):
        state = PrismState()

        state.code_analysis = CodeAnalysis(
            files=[CodeFile(path="OrderController.java", package="com.example.controller", raw_source=ORDER_CONTROLLER_CODE)],
            endpoints=[
                ApiEndpoint(
                    path="/api/orders",
                    method=HttpMethod.POST,
                    name="createOrder",
                    parameters=[
                        ApiParameter(name="customerId", param_type="String", required=True, location="body"),
                        ApiParameter(name="amount", param_type="BigDecimal", required=True, location="body"),
                    ],
                    business_rules=["Customer ID cannot be null", "Amount must be positive"],
                ),
                ApiEndpoint(
                    path="/api/orders/{orderId}",
                    method=HttpMethod.GET,
                    name="getOrder",
                    parameters=[
                        ApiParameter(name="orderId", param_type="String", required=True, location="path"),
                    ],
                    business_rules=["Order must exist"],
                ),
                ApiEndpoint(
                    path="/api/orders/{orderId}/confirm",
                    method=HttpMethod.POST,
                    name="confirmOrder",
                    parameters=[
                        ApiParameter(name="orderId", param_type="String", required=True, location="path"),
                    ],
                    business_rules=["Order must be in PENDING status"],
                ),
                ApiEndpoint(
                    path="/api/orders/{orderId}",
                    method=HttpMethod.DELETE,
                    name="cancelOrder",
                    parameters=[
                        ApiParameter(name="orderId", param_type="String", required=True, location="path"),
                        ApiParameter(name="reason", param_type="String", required=True, location="query"),
                    ],
                    business_rules=["Order must be cancellable", "Reason is required"],
                ),
            ],
            service_logic_map={
                "createOrder": "customerId != null; amount > 0",
                "confirmOrder": "status == PENDING",
                "cancelOrder": "canBeCancelled(); reason != null",
            },
        )

        config = self._make_config("http://localhost:9999")
        designer = TestDesignerAgent(config)
        state = designer.design(state)

        total_tests = sum(len(s.test_cases) for s in state.test_suites)
        assert total_tests > 0, "Should generate at least one test case"

        test_types = set()
        for suite in state.test_suites:
            for tc in suite.test_cases:
                test_types.add(tc.test_type)

        assert TestType.HAPPY_PATH in test_types, "Should generate happy path tests"
        assert TestType.ERROR_PATH in test_types or TestType.BOUNDARY_VALUE in test_types, "Should generate error path or boundary tests"

    def test_api_invoker_handles_connection_failure(self):
        config = self._make_config("http://localhost:99999")

        suite = TestSuite(
            target_api="POST /api/orders",
            test_cases=[
                TestCase(
                    id="TC_001",
                    name="test_create",
                    test_type=TestType.HAPPY_PATH,
                    target_endpoint="/api/orders",
                    description="Test",
                    steps=[
                        TestStep(
                            name="Create order",
                            method=HttpMethod.POST,
                            url="/api/orders",
                            body={"customerId": "C001", "amount": "99.99"},
                            expected_status=200,
                        ),
                    ],
                ),
            ],
        )

        invoker = ApiInvoker(config)
        report = invoker.execute_suite(suite)

        assert report.total == 1
        assert report.failed == 1
        assert not report.executions[0].passed

    def test_assertion_checker_finds_server_error(self):
        checker = AssertionChecker()

        execution = TestExecution(
            test_case_id="TC_001",
            test_case_name="test_create_with_null_amount",
            passed=False,
            request=HttpRequestLog(method="POST", url="/api/orders", body={"customerId": "C001", "amount": None}),
            response=HttpResponseLog(
                status_code=500,
                body={"error": "Internal Server Error", "exception": "NullPointerException", "trace": "at com.example..."},
            ),
        )

        issues = checker.check_execution(execution)
        assert len(issues) > 0

        has_server_error = any(i["type"] == "server_error" for i in issues)
        has_stack_trace = any(i["type"] == "stack_trace_exposed" for i in issues)
        assert has_server_error or has_stack_trace

    def test_assertion_checker_detects_business_logic_issue(self):
        checker = AssertionChecker()

        execution = TestExecution(
            test_case_id="TC_002",
            test_case_name="test_create_with_zero_amount",
            passed=False,
            request=HttpRequestLog(method="POST", url="/api/orders", body={"customerId": "C001", "amount": 0}),
            response=HttpResponseLog(
                status_code=500,
                body={"error": "Internal Server Error"},
            ),
        )

        issues = checker.check_execution(execution)
        server_issues = [i for i in issues if i["type"] == "server_error"]
        assert len(server_issues) > 0

        comparison = checker.compare_with_expected(execution, "Should return 400 Bad Request")
        assert comparison is not None
        assert "500" in comparison

    def test_bug_analyzer_from_test_results(self):
        config = self._make_config("http://localhost:9999")
        analyzer = BugAnalyzerAgent(config)

        state = PrismState(
            code_analysis=CodeAnalysis(
                endpoints=[
                    ApiEndpoint(
                        path="/api/orders",
                        method=HttpMethod.POST,
                        name="createOrder",
                        parameters=[
                            ApiParameter(name="customerId", param_type="String", required=True, location="body"),
                            ApiParameter(name="amount", param_type="BigDecimal", required=True, location="body"),
                        ],
                        business_rules=["Amount must be positive"],
                    ),
                ],
            ),
            test_reports=[
                TestReport(
                    suite_name="POST /api/orders",
                    executions=[
                        TestExecution(
                            test_case_id="TC_001",
                            test_case_name="test_create_happy_path",
                            passed=True,
                            response=HttpResponseLog(status_code=200, body={"orderId": "ORD-1"}),
                        ),
                        TestExecution(
                            test_case_id="TC_002",
                            test_case_name="test_create_zero_amount",
                            passed=False,
                            request=HttpRequestLog(method="POST", url="/api/orders", body={"customerId": "C001", "amount": 0}),
                            response=HttpResponseLog(status_code=500, body={"error": "Internal Server Error", "exception": "NullPointerException"}),
                            error_message="Expected 400 but got 500",
                        ),
                        TestExecution(
                            test_case_id="TC_003",
                            test_case_name="test_create_negative_amount",
                            passed=False,
                            request=HttpRequestLog(method="POST", url="/api/orders", body={"customerId": "C001", "amount": -100}),
                            response=HttpResponseLog(status_code=500, body={"error": "Internal Server Error"}),
                            error_message="Expected 400 but got 500",
                        ),
                    ],
                ),
            ],
        )
        state.test_reports[0].compute_summary()

        state = analyzer.analyze(state)

        assert len(state.bug_reports) > 0, "Should detect bugs from failed test results"

        any_bugs = [b for b in state.bug_reports if b.severity in (Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM)]
        assert len(any_bugs) > 0, "Should find bugs for 500 errors"

    def test_report_generation_full_cycle(self, tmp_path):
        state = PrismState(
            code_analysis=CodeAnalysis(
                files=[CodeFile(path="OrderController.java", package="com.example", raw_source="...")],
                endpoints=[ApiEndpoint(path="/api/orders", method=HttpMethod.POST, name="createOrder")],
            ),
            test_suites=[
                TestSuite(
                    target_api="POST /api/orders",
                    test_cases=[
                        TestCase(
                            id="TC_001",
                            name="test_happy_path",
                            test_type=TestType.HAPPY_PATH,
                            target_endpoint="/api/orders",
                            description="Happy path test",
                            steps=[TestStep(name="call", method=HttpMethod.POST, url="/api/orders")],
                        ),
                        TestCase(
                            id="TC_002",
                            name="test_zero_amount",
                            test_type=TestType.BOUNDARY_VALUE,
                            target_endpoint="/api/orders",
                            description="Zero amount boundary",
                            steps=[TestStep(name="call", method=HttpMethod.POST, url="/api/orders")],
                            boundaries_tested=[
                                BoundaryCondition(parameter_name="amount", boundary_type="zero", test_value="0", expected_behavior="Reject"),
                            ],
                        ),
                    ],
                ),
            ],
            test_reports=[
                TestReport(
                    suite_name="POST /api/orders",
                    executions=[
                        TestExecution(test_case_id="TC_001", test_case_name="test_happy_path", passed=True, response=HttpResponseLog(status_code=200, body={"orderId": "ORD-1"})),
                        TestExecution(
                            test_case_id="TC_002",
                            test_case_name="test_zero_amount",
                            passed=False,
                            response=HttpResponseLog(status_code=500, body={"error": "NPE"}),
                            error_message="Expected 400",
                        ),
                    ],
                ),
            ],
            bug_reports=[
                BugReport(
                    title="Zero amount causes 500 instead of 400",
                    severity=Severity.HIGH,
                    description="When amount is 0, server returns 500 instead of proper validation error",
                    api_endpoint="/api/orders",
                    expected_behavior="400 Bad Request with validation message",
                    actual_behavior="500 Internal Server Error",
                    suggested_fix="Add null/zero check for amount before processing",
                    confidence=0.95,
                ),
            ],
        )
        state.test_reports[0].compute_summary()

        gen = ReportGenerator()
        output = tmp_path / "report.md"
        report = gen.generate(state, output)

        assert output.exists()
        assert "主链路测试" in report
        assert "边界值测试" in report
        assert "HIGH" in report
        assert "Zero amount" in report
        assert "500" in report
