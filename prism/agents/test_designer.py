import json

from prism.models.config import PrismConfig
from prism.models.schemas import (
    PrismState, ApiEndpoint, TestSuite, TestCase, TestStep,
    TestType, HttpMethod, BoundaryCondition,
)
from prism.prompts import TEST_DESIGNER_SYSTEM, TEST_DESIGNER_USER
from prism.utils.llm_caller import LLMCaller


class TestDesignerAgent:

    def __init__(self, config: PrismConfig, llm_caller: LLMCaller | None = None):
        self.config = config
        self.llm_caller = llm_caller
        if llm_caller is None and config.llm.api_key:
            self.llm_caller = LLMCaller(config)

    def design(self, state: PrismState) -> PrismState:
        if self.config.verbose:
            print("\n" + "=" * 60)
            print("Phase 2: 基于测试理论设计测试用例")
            print("=" * 60)

        if not state.code_analysis or not state.code_analysis.endpoints:
            state.errors.append("TestDesigner: No API endpoints found")
            return state

        suites = []
        for endpoint in state.code_analysis.endpoints:
            if self.config.verbose:
                print(f"  设计测试: [{endpoint.method.value}] {endpoint.path}")

            suite = self._design_for_endpoint(endpoint)
            if suite.test_cases:
                suites.append(suite)

        state.test_suites = suites
        state.current_phase = "test_design_complete"

        total = sum(len(s.test_cases) for s in suites)
        by_type = {}
        for s in suites:
            for tc in s.test_cases:
                by_type[tc.test_type.value] = by_type.get(tc.test_type.value, 0) + 1

        if self.config.verbose:
            print(f"\n  总计测试用例: {total}")
            for t, c in sorted(by_type.items()):
                print(f"    - {t}: {c}")

        return state

    def _design_for_endpoint(self, endpoint: ApiEndpoint) -> TestSuite:
        endpoints_json = json.dumps(
            [endpoint.model_dump()], ensure_ascii=False, indent=2
        )

        business_rules = "\n".join(f"- {r}" for r in endpoint.business_rules) if endpoint.business_rules else "- Standard CRUD operations"

        prompt = TEST_DESIGNER_USER.replace("{endpoints_json}", endpoints_json).replace("{business_rules}", business_rules).replace("{enable_happy_path}", str(self.config.strategy.enable_happy_path)).replace("{enable_boundary}", str(self.config.strategy.enable_boundary)).replace("{enable_equivalence}", str(self.config.strategy.enable_equivalence)).replace("{enable_error_path}", str(self.config.strategy.enable_error_path)).replace("{max_per_api}", str(self.config.strategy.max_test_cases_per_api)).replace("{base_url}", self.config.target.base_url)

        try:
            response = self.llm_caller.invoke(TEST_DESIGNER_SYSTEM, prompt)
            test_cases = self._parse_test_cases(response, endpoint)
        except Exception as e:
            if self.config.verbose:
                print(f"  [TestDesigner] LLM failed, generating basic tests: {e}")
            test_cases = self._generate_basic_tests(endpoint)

        return TestSuite(target_api=f"{endpoint.method.value} {endpoint.path}", test_cases=test_cases)

    def _parse_test_cases(self, response: str, endpoint: ApiEndpoint) -> list[TestCase]:
        try:
            json_str = response
            if "```json" in response:
                json_str = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                json_str = response.split("```")[1].split("```")[0]

            data = json.loads(json_str.strip())
            if not isinstance(data, list):
                data = [data]

            test_cases = []
            for i, tc_data in enumerate(data):
                try:
                    tc = self._parse_single_tc(tc_data, endpoint, i)
                    if tc:
                        test_cases.append(tc)
                except Exception:
                    continue

            return test_cases

        except (json.JSONDecodeError, KeyError):
            return self._generate_basic_tests(endpoint)

    def _parse_single_tc(self, data: dict, endpoint: ApiEndpoint, index: int) -> TestCase | None:
        test_type_str = data.get("test_type", "happy_path")
        try:
            test_type = TestType(test_type_str)
        except ValueError:
            test_type = TestType.HAPPY_PATH

        steps = []
        for s in data.get("steps", []):
            method_str = s.get("method", endpoint.method.value).upper()
            try:
                method = HttpMethod(method_str)
            except ValueError:
                method = endpoint.method

            steps.append(TestStep(
                name=s.get("name", f"Step for {data.get('name', 'test')}"),
                method=method,
                url=s.get("url", endpoint.path),
                headers=s.get("headers", {"Content-Type": "application/json"}),
                body=s.get("body"),
                query_params=s.get("query_params", {}),
                expected_status=s.get("expected_status", 200),
                expected_body_contains=s.get("expected_body_contains", []),
                expected_body_not_contains=s.get("expected_body_not_contains", []),
                assertions=s.get("assertions", []),
            ))

        if not steps:
            steps = [TestStep(
                name=f"Call {endpoint.method.value} {endpoint.path}",
                method=endpoint.method,
                url=endpoint.path,
                headers={"Content-Type": "application/json"},
                body=self._build_default_body(endpoint),
                expected_status=200,
            )]

        setup_steps = []
        for s in data.get("setup_steps", []):
            method_str = s.get("method", "POST").upper()
            try:
                method = HttpMethod(method_str)
            except ValueError:
                method = HttpMethod.POST
            setup_steps.append(TestStep(
                name=s.get("name", "Setup"),
                method=method,
                url=s.get("url", ""),
                headers=s.get("headers", {"Content-Type": "application/json"}),
                body=s.get("body"),
                expected_status=s.get("expected_status", 200),
            ))

        teardown_steps = []
        for s in data.get("teardown_steps", []):
            method_str = s.get("method", "DELETE").upper()
            try:
                method = HttpMethod(method_str)
            except ValueError:
                method = HttpMethod.DELETE
            teardown_steps.append(TestStep(
                name=s.get("name", "Teardown"),
                method=method,
                url=s.get("url", ""),
                headers=s.get("headers", {"Content-Type": "application/json"}),
                expected_status=s.get("expected_status", 200),
            ))

        boundaries = []
        for b in data.get("boundaries_tested", []):
            boundaries.append(BoundaryCondition(
                parameter_name=b.get("parameter_name", ""),
                boundary_type=b.get("boundary_type", ""),
                test_value=str(b.get("test_value", "")),
                expected_behavior=b.get("expected_behavior", ""),
                rationale=b.get("rationale", ""),
            ))

        return TestCase(
            id=data.get("id", f"TC_{endpoint.name}_{index:03d}"),
            name=data.get("name", f"test_{endpoint.name}_{index}"),
            test_type=test_type,
            target_endpoint=endpoint.path,
            description=data.get("description", ""),
            priority=data.get("priority", 5),
            steps=steps,
            boundaries_tested=boundaries,
            setup_steps=setup_steps,
            teardown_steps=teardown_steps,
        )

    def _generate_basic_tests(self, endpoint: ApiEndpoint) -> list[TestCase]:
        cases = []

        cases.append(TestCase(
            id=f"TC_{endpoint.name}_001",
            name=f"test_{endpoint.name}_happy_path",
            test_type=TestType.HAPPY_PATH,
            target_endpoint=endpoint.path,
            description=f"Happy path test for {endpoint.method.value} {endpoint.path}",
            priority=10,
            steps=[TestStep(
                name=f"Call {endpoint.method.value} {endpoint.path}",
                method=endpoint.method,
                url=endpoint.path,
                headers={"Content-Type": "application/json"},
                body=self._build_default_body(endpoint),
                expected_status=200,
                assertions=["Response status should be 200"],
            )],
        ))

        for param in endpoint.parameters:
            if param.required:
                cases.append(TestCase(
                    id=f"TC_{endpoint.name}_ERR_{param.name}",
                    name=f"test_{endpoint.name}_missing_{param.name}",
                    test_type=TestType.ERROR_PATH,
                    target_endpoint=endpoint.path,
                    description=f"Missing required parameter: {param.name}",
                    priority=8,
                    steps=[TestStep(
                        name=f"Call without {param.name}",
                        method=endpoint.method,
                        url=endpoint.path,
                        headers={"Content-Type": "application/json"},
                        body=self._build_body_without(endpoint, param.name),
                        expected_status=400,
                        assertions=["Should return error for missing parameter"],
                    )],
                ))

        if self.config.strategy.enable_boundary:
            for param in endpoint.parameters:
                if param.location == "body":
                    numeric_types = {"Integer", "int", "Long", "long", "Double", "double", "Float", "float", "BigDecimal", "Number"}
                    if param.param_type in numeric_types:
                        for bv, btype in [("0", "zero"), ("-1", "negative"), ("999999999", "overflow")]:
                            body = self._build_default_body(endpoint)
                            if body is not None:
                                body[param.name] = bv
                                cases.append(TestCase(
                                    id=f"TC_{endpoint.name}_BV_{param.name}_{btype}",
                                    name=f"test_{endpoint.name}_{param.name}_{btype}",
                                    test_type=TestType.BOUNDARY_VALUE,
                                    target_endpoint=endpoint.path,
                                    description=f"Boundary test: {param.name} = {bv} ({btype})",
                                    priority=7,
                                    steps=[TestStep(
                                        name=f"Call with {param.name}={bv}",
                                        method=endpoint.method,
                                        url=endpoint.path,
                                        headers={"Content-Type": "application/json"},
                                        body=body,
                                        expected_status=400,
                                        assertions=[f"Should reject {btype} value for {param.name}"],
                                    )],
                                    boundaries_tested=[BoundaryCondition(
                                        parameter_name=param.name,
                                        boundary_type=btype,
                                        test_value=bv,
                                        expected_behavior=f"Should reject {btype} value",
                                    )],
                                ))
                    elif param.param_type == "String":
                        for bv, btype in [("", "empty"), ("   ", "whitespace")]:
                            body = self._build_default_body(endpoint)
                            if body is not None:
                                body[param.name] = bv
                                cases.append(TestCase(
                                    id=f"TC_{endpoint.name}_BV_{param.name}_{btype}",
                                    name=f"test_{endpoint.name}_{param.name}_{btype}",
                                    test_type=TestType.BOUNDARY_VALUE,
                                    target_endpoint=endpoint.path,
                                    description=f"Boundary test: {param.name} = '{bv}' ({btype})",
                                    priority=7,
                                    steps=[TestStep(
                                        name=f"Call with {param.name}='{bv}'",
                                        method=endpoint.method,
                                        url=endpoint.path,
                                        headers={"Content-Type": "application/json"},
                                        body=body,
                                        expected_status=400,
                                        assertions=[f"Should reject {btype} value for {param.name}"],
                                    )],
                                    boundaries_tested=[BoundaryCondition(
                                        parameter_name=param.name,
                                        boundary_type=btype,
                                        test_value=bv,
                                        expected_behavior=f"Should reject {btype} value",
                                    )],
                                ))

        if self.config.strategy.enable_error_path:
            cases.append(TestCase(
                id=f"TC_{endpoint.name}_ERR_NOTFOUND",
                name=f"test_{endpoint.name}_resource_not_found",
                test_type=TestType.ERROR_PATH,
                target_endpoint=endpoint.path,
                description="Request non-existent resource",
                priority=6,
                steps=[TestStep(
                    name="Call with non-existent ID",
                    method=endpoint.method,
                    url=endpoint.path.replace("{orderId}", "NONEXISTENT-999").replace("{customerId}", "NONEXISTENT-999"),
                    headers={"Content-Type": "application/json"},
                    expected_status=404,
                    assertions=["Should return 404 for non-existent resource"],
                )],
            ))

        return cases

    def _build_default_body(self, endpoint: ApiEndpoint) -> dict | None:
        if endpoint.method in (HttpMethod.GET, HttpMethod.DELETE):
            return None

        body = {}
        for p in endpoint.parameters:
            if p.location == "body":
                body[p.name] = self._default_value(p.param_type)
        return body if body else None

    def _build_body_without(self, endpoint: ApiEndpoint, exclude_param: str) -> dict | None:
        if endpoint.method in (HttpMethod.GET, HttpMethod.DELETE):
            return None

        body = {}
        for p in endpoint.parameters:
            if p.location == "body" and p.name != exclude_param:
                body[p.name] = self._default_value(p.param_type)
        return body if body else None

    def _default_value(self, param_type: str) -> str | int | float | bool:
        defaults = {
            "String": "test_value",
            "Integer": 1,
            "int": 1,
            "Long": 1,
            "long": 1,
            "Double": 1.0,
            "double": 1.0,
            "Float": 1.0,
            "float": 1.0,
            "BigDecimal": "99.99",
            "Boolean": True,
            "boolean": True,
        }
        return defaults.get(param_type, "test_value")
