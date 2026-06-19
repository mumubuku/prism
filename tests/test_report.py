from prism.utils.report import ReportGenerator
from prism.models.schemas import (
    PrismState, CodeAnalysis, CodeFile, ApiEndpoint, HttpMethod,
    TestSuite, TestCase, TestStep, TestType,
    TestReport, TestExecution, BugReport, Severity,
)


class TestReportGenerator:

    def test_generate_empty_report(self):
        state = PrismState()
        gen = ReportGenerator()
        report = gen.generate(state)
        assert "Prism" in report

    def test_generate_report_with_bugs(self):
        state = PrismState(
            bug_reports=[
                BugReport(
                    title="NPE in createOrder",
                    severity=Severity.HIGH,
                    description="Null pointer when amount is null",
                    api_endpoint="/api/orders",
                    expected_behavior="400 Bad Request",
                    actual_behavior="500 Internal Server Error",
                    suggested_fix="Add null check for amount",
                    confidence=0.9,
                ),
            ]
        )
        gen = ReportGenerator()
        report = gen.generate(state)
        assert "NPE in createOrder" in report
        assert "HIGH" in report

    def test_save_report_to_file(self, tmp_path):
        state = PrismState()
        gen = ReportGenerator()
        output = tmp_path / "report.md"
        gen.generate(state, output)
        assert output.exists()

    def test_report_with_test_results(self):
        state = PrismState(
            code_analysis=CodeAnalysis(
                files=[CodeFile(path="Test.java", package="com.example", raw_source="")],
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
                            description="Happy path",
                            steps=[TestStep(name="call", method=HttpMethod.POST, url="/api/orders")],
                        ),
                    ],
                ),
            ],
            test_reports=[
                TestReport(
                    suite_name="POST /api/orders",
                    executions=[
                        TestExecution(test_case_id="TC_001", test_case_name="test_happy_path", passed=True),
                    ],
                ),
            ],
        )
        state.test_reports[0].compute_summary()

        gen = ReportGenerator()
        report = gen.generate(state)
        assert "主链路测试" in report
        assert "PASS" in report
