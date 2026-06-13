from prism.models.config import PrismConfig
from prism.models.schemas import PrismState
from prism.tools.api_invoker import ApiInvoker
from prism.tools.assertion_checker import AssertionChecker


class TestRunnerAgent:

    def __init__(self, config: PrismConfig):
        self.config = config
        self.invoker = ApiInvoker(config)
        self.checker = AssertionChecker()

    def run(self, state: PrismState) -> PrismState:
        if self.config.verbose:
            print("\n" + "=" * 60)
            print("Phase 3: 通过接口调用执行测试")
            print("=" * 60)

        if not state.test_suites:
            state.errors.append("TestRunner: No test suites to execute")
            return state

        if self.config.verbose:
            healthy = self.invoker.health_check()
            if healthy:
                print(f"  目标服务 {self.config.target.base_url} - 可达")
            else:
                print(f"  目标服务 {self.config.target.base_url} - 不可达 (将继续尝试)")

        reports = []
        for suite in state.test_suites:
            if self.config.verbose:
                print(f"\n  执行测试套件: {suite.target_api}")
                print(f"  测试用例数: {len(suite.test_cases)}")

            report = self.invoker.execute_suite(suite)

            for execution in report.executions:
                issues = self.checker.check_execution(execution)
                for issue in issues:
                    if not execution.error_message:
                        execution.error_message = issue.get("message", "")

            reports.append(report)

            if self.config.verbose:
                print(f"  结果: {report.passed} 通过, {report.failed} 失败")

        state.test_reports = reports
        state.current_phase = "test_execution_complete"

        total = sum(r.total for r in reports)
        passed = sum(r.passed for r in reports)
        failed = sum(r.failed for r in reports)

        if self.config.verbose:
            print(f"\n  总计: {total} 测试, {passed} 通过, {failed} 失败")

        return state
