import json
from pathlib import Path
from langchain_core.tools import tool

from prism.tools.code_reader import JavaCodeReader
from prism.tools.api_invoker import ApiInvoker
from prism.tools.chain_builder import ChainBuilder
from prism.tools.chain_executor import ChainExecutor
from prism.models.config import PrismConfig
from prism.models.schemas import (
    CodeAnalysis, ApiEndpoint, TestSuite, ChainLink,
)


def _get_config() -> PrismConfig:
    return PrismConfig()


@tool
def read_code_tool(project_path: str) -> str:
    """Read and parse Java backend source code from a project directory. Extracts API endpoints, business rules, and service logic from Controller and Service classes.

    Args:
        project_path: Absolute path to the Java project root directory
    """
    config = _get_config()
    reader = JavaCodeReader()
    analysis = reader.read_project(Path(project_path), config.target.source_dirs)
    return json.dumps(analysis.model_dump(), ensure_ascii=False, indent=2)


@tool
def analyze_api_tool(code_analysis_json: str) -> str:
    """Analyze extracted code data to identify API endpoints and business rules. Enhances the raw code analysis with structured endpoint summaries.

    Args:
        code_analysis_json: JSON string from read_code_tool output
    """
    try:
        data = json.loads(code_analysis_json)
        analysis = CodeAnalysis(**data)
        endpoints_summary = []
        for ep in analysis.endpoints:
            endpoints_summary.append({
                "method": ep.method.value,
                "path": ep.path,
                "name": ep.name,
                "parameters": [{"name": p.name, "type": p.param_type, "required": p.required} for p in ep.parameters],
                "business_rules": ep.business_rules,
            })
        return json.dumps(endpoints_summary, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@tool
def design_tests_tool(endpoints_json: str, base_url: str = "http://localhost:8080") -> str:
    """Design test cases for API endpoints based on testing theory. Generates happy path, boundary value, equivalence class, and error path tests.

    Args:
        endpoints_json: JSON string containing API endpoint definitions
        base_url: Base URL of the target backend service
    """
    config = _get_config()
    config.target.base_url = base_url

    from prism.agents.test_designer import TestDesignerAgent
    designer = TestDesignerAgent(config)

    try:
        endpoints_data = json.loads(endpoints_json)
        endpoints = []
        for ep_data in endpoints_data if isinstance(endpoints_data, list) else [endpoints_data]:
            try:
                endpoints.append(ApiEndpoint(**ep_data))
            except Exception:
                continue

        if not endpoints:
            return json.dumps({"error": "No valid endpoints found in input"})

        analysis = CodeAnalysis(endpoints=endpoints)
        from prism.models.schemas import PrismState
        state = PrismState(code_analysis=analysis)
        state = designer.design(state)

        result = []
        for suite in state.test_suites:
            result.append(suite.model_dump())
        return json.dumps(result, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@tool
def execute_tests_tool(test_suites_json: str, base_url: str = "http://localhost:8080") -> str:
    """Execute test cases by making actual HTTP API calls. Sends real requests to the target backend and records responses.

    Args:
        test_suites_json: JSON string containing test suites with test cases
        base_url: Base URL of the target backend service
    """
    config = _get_config()
    config.target.base_url = base_url

    invoker = ApiInvoker(config)

    try:
        suites_data = json.loads(test_suites_json)
        if not isinstance(suites_data, list):
            suites_data = [suites_data]

        results = []
        for suite_data in suites_data:
            suite = TestSuite(**suite_data)
            report = invoker.execute_suite(suite)
            results.append(report.model_dump())

        return json.dumps(results, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@tool
def build_chain_links_tool(endpoints_json: str, base_url: str = "http://localhost:8080") -> str:
    """Build business chain links from API endpoints. Automatically identifies state transitions and balance-related endpoints to create cross-API business flow tests. For example: create leave -> check balance deduction -> approve -> check balance -> cancel -> check balance restoration.

    Args:
        endpoints_json: JSON string containing API endpoint definitions from analyze_api_tool
        base_url: Base URL of the target backend service
    """
    try:
        endpoints_data = json.loads(endpoints_json)
        endpoints = []
        for ep_data in endpoints_data if isinstance(endpoints_data, list) else [endpoints_data]:
            try:
                endpoints.append(ApiEndpoint(**ep_data))
            except Exception:
                continue

        if not endpoints:
            return json.dumps({"error": "No valid endpoints found in input"})

        analysis = CodeAnalysis(endpoints=endpoints)
        builder = ChainBuilder()
        chains = builder.build_chains(analysis, base_url)

        result = []
        for chain in chains:
            result.append(chain.model_dump())

        if not result:
            return json.dumps({"warning": "No business chains could be identified from the endpoints", "endpoints_count": len(endpoints)}, ensure_ascii=False)

        return json.dumps(result, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@tool
def execute_chain_links_tool(chains_json: str, base_url: str = "http://localhost:8080") -> str:
    """Execute business chain link tests by making sequential HTTP API calls with data passing between steps. Each step can reference data from previous steps (e.g. using leaveId returned by create step in approve step). Also validates state assertions and balance restoration.

    Args:
        chains_json: JSON string containing chain links from build_chain_links_tool
        base_url: Base URL of the target backend service
    """
    try:
        chains_data = json.loads(chains_json)
        if not isinstance(chains_data, list):
            chains_data = [chains_data]

        config = _get_config()
        executor = ChainExecutor(base_url, auth=config.target.auth)
        results = []

        for chain_data in chains_data:
            chain = ChainLink(**chain_data)
            execution = executor.execute_chain(chain)
            results.append(execution.model_dump())

        return json.dumps(results, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})


@tool
def analyze_bugs_tool(test_results_json: str, endpoints_json: str = "[]") -> str:
    """Analyze test execution results to find logic bugs in the backend code. Identifies logic errors, missing validations, state machine bugs, data integrity issues, and suggests fixes.

    Args:
        test_results_json: JSON string containing test execution results
        endpoints_json: JSON string containing API endpoint definitions for context
    """
    config = _get_config()

    from prism.agents.bug_analyzer import BugAnalyzerAgent
    analyzer = BugAnalyzerAgent(config)

    try:
        results_data = json.loads(test_results_json)

        from prism.models.schemas import PrismState, TestReport
        state = PrismState()

        if isinstance(results_data, list):
            for r in results_data:
                try:
                    state.test_reports.append(TestReport(**r))
                except Exception:
                    continue

        state = analyzer.analyze(state)

        bugs = [b.model_dump() for b in state.bug_reports]
        return json.dumps(bugs, ensure_ascii=False, indent=2)
    except Exception as e:
        return json.dumps({"error": str(e)})
