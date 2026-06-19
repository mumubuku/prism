from prism.models.schemas import (
    PrismState, ApiEndpoint, ApiParameter, HttpMethod,
    TestCase, TestStep, TestType, TestReport, TestExecution,
    BugReport, Severity, BoundaryCondition,
)


class TestPrismState:

    def test_initial_state(self):
        state = PrismState()
        assert state.current_phase == "init"
        assert state.code_analysis is None
        assert state.test_suites == []
        assert state.bug_reports == []


class TestApiEndpoint:

    def test_create_endpoint(self):
        ep = ApiEndpoint(
            path="/api/orders",
            method=HttpMethod.POST,
            name="createOrder",
            parameters=[
                ApiParameter(name="customerId", param_type="String", required=True),
                ApiParameter(name="amount", param_type="BigDecimal", required=True),
            ],
            business_rules=["Customer ID cannot be null", "Amount must be positive"],
        )
        assert ep.method == HttpMethod.POST
        assert len(ep.parameters) == 2
        assert len(ep.business_rules) == 2


class TestTestCase:

    def test_create_happy_path(self):
        tc = TestCase(
            id="TC_001",
            name="test_createOrder_happy_path",
            test_type=TestType.HAPPY_PATH,
            target_endpoint="/api/orders",
            description="Test creating an order with valid data",
            priority=10,
            steps=[
                TestStep(
                    name="Create order",
                    method=HttpMethod.POST,
                    url="/api/orders",
                    body={"customerId": "C001", "amount": "99.99"},
                    expected_status=200,
                ),
            ],
        )
        assert tc.test_type == TestType.HAPPY_PATH
        assert len(tc.steps) == 1

    def test_create_boundary_test(self):
        tc = TestCase(
            id="TC_002",
            name="test_createOrder_boundary_zero_amount",
            test_type=TestType.BOUNDARY_VALUE,
            target_endpoint="/api/orders",
            description="Test creating order with zero amount",
            priority=8,
            steps=[
                TestStep(
                    name="Create order with zero amount",
                    method=HttpMethod.POST,
                    url="/api/orders",
                    body={"customerId": "C001", "amount": "0"},
                    expected_status=400,
                ),
            ],
            boundaries_tested=[
                BoundaryCondition(
                    parameter_name="amount",
                    boundary_type="zero",
                    test_value="0",
                    expected_behavior="Should reject zero amount",
                ),
            ],
        )
        assert tc.test_type == TestType.BOUNDARY_VALUE
        assert len(tc.boundaries_tested) == 1

    def test_create_error_path(self):
        tc = TestCase(
            id="TC_003",
            name="test_createOrder_missing_customerId",
            test_type=TestType.ERROR_PATH,
            target_endpoint="/api/orders",
            description="Test creating order without customer ID",
            priority=8,
            steps=[
                TestStep(
                    name="Create order without customerId",
                    method=HttpMethod.POST,
                    url="/api/orders",
                    body={"amount": "99.99"},
                    expected_status=400,
                    assertions=["Should return error for missing customerId"],
                ),
            ],
        )
        assert tc.test_type == TestType.ERROR_PATH


class TestTestReport:

    def test_compute_summary(self):
        report = TestReport(
            suite_name="test",
            executions=[
                TestExecution(test_case_id="1", test_case_name="t1", passed=True),
                TestExecution(test_case_id="2", test_case_name="t2", passed=False),
            ],
        )
        report.compute_summary()
        assert report.total == 2
        assert report.passed == 1
        assert report.failed == 1


class TestBugReport:

    def test_bug_report(self):
        bug = BugReport(
            title="Null pointer in createOrder",
            severity=Severity.HIGH,
            description="createOrder throws NPE when amount is null",
            api_endpoint="/api/orders",
            expected_behavior="Should return 400 error",
            actual_behavior="Returns 500 with stack trace",
            suggested_fix="Add null check for amount parameter",
            confidence=0.9,
        )
        assert bug.severity == Severity.HIGH
        assert bug.confidence == 0.9
