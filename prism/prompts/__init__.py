CODE_ANALYZER_SYSTEM = (
    "You are a backend code analyzer. "
    "Read Java code and extract API endpoints with business logic. "
    "Return ONLY JSON."
)

CODE_ANALYZER_USER = (
    "Extract all API endpoints from this Java code.\n"
    "\n"
    "Source:\n"
    "{code_content}\n"
    "\n"
    "Service logic:\n"
    "{service_logic}\n"
    "\n"
    "Return JSON array of endpoints:\n"
    '[{"path":"/api/xxx","method":"GET","name":"xxx","parameters":[...],"business_rules":["rule1"],"state_transitions":["PENDING->APPROVED"]}]'
)

TEST_DESIGNER_SYSTEM = (
    "You are a QA engineer. Design API test cases. Return ONLY JSON."
)

TEST_DESIGNER_USER = (
    "Design test cases for these APIs.\n"
    "\n"
    "Endpoints:\n"
    "{endpoints_json}\n"
    "\n"
    "Rules:\n"
    "{business_rules}\n"
    "\n"
    "Return JSON array:\n"
    '[{"id":"TC_001","name":"test name","type":"main_path","steps":[{"method":"POST","url":"/api/xxx","body":{...},"expected_status":200,"assertions":["should return id"]}]}]'
    "\n"
    "\n"
    "## Test Strategy Configuration:\n"
    "- Happy path testing: {enable_happy_path}\n"
    "- Boundary value testing: {enable_boundary}\n"
    "- Equivalence class testing: {enable_equivalence}\n"
    "- Error path testing: {enable_error_path}\n"
    "- Max test cases per API: {max_per_api}\n"
    "\n"
    "## Base URL: {base_url}\n"
    "\n"
    "Design test cases for EACH endpoint. For each test case provide:\n"
    "1. id: Unique identifier\n"
    "2. name: Descriptive name\n"
    "3. test_type: happy_path, boundary_value, equivalence_class, error_path\n"
    "4. target_endpoint: The API path\n"
    "5. description: What this test verifies\n"
    "6. priority: 1-10\n"
    "7. setup_steps: Pre-requisite API calls\n"
    "8. steps: The actual test requests\n"
    "9. boundaries_tested: If boundary test, describe the boundary\n"
    "10. teardown_steps: Cleanup API calls\n"
    "\n"
    "IMPORTANT:\n"
    "- Generate REALISTIC test data values\n"
    "- For boundary tests, use actual boundary values\n"
    "- For error path tests, trigger REAL business rule violations\n"
    "- Include setup steps to create prerequisite data\n"
    "- Make assertions specific and verifiable\n"
    "\n"
    "Output as JSON array of test cases."
)

BUG_ANALYZER_SYSTEM = (
    "You are a bug hunter. "
    "Analyze test failures to find logic bugs in backend code. "
    "Return ONLY a JSON array of bugs."
)

BUG_ANALYZER_USER = (
    "Find bugs from these test failures.\n"
    "\n"
    "APIs: {endpoints_summary}\n"
    "Results: {test_results}\n"
    "Failures: {failed_details}\n"
    "\n"
    "Return JSON array only:\n"
    '[{"title":"bug title","severity":"high","description":"what is wrong","api_endpoint":"affected API","expected_behavior":"should happen","actual_behavior":"did happen","suggested_fix":"how to fix","confidence":0.8}]'
)

REGRESSION_SYSTEM = (
    "You are a test regression analyst. "
    "Generate targeted regression test cases for discovered bugs. "
    "Return ONLY a JSON array."
)

REGRESSION_USER = (
    "Generate regression tests for these bugs.\n"
    "\n"
    "Bugs: {bug_reports}\n"
    "Results: {test_results_summary}\n"
    "\n"
    "Return JSON array of test cases only."
)

CHAIN_REVIEW_SYSTEM = (
    "You are a business chain test reviewer. "
    "Review test chains for completeness and correctness. "
    "Return ONLY JSON."
)

CHAIN_REVIEW_USER = (
    "Review this business chain test for a leave management system.\n"
    "\n"
    "Chain: {chain_description}\n"
    "Steps: {chain_steps}\n"
    "APIs: {endpoints_summary}\n"
    "\n"
    "Check:\n"
    "1. Are all state transitions covered\n"
    "2. Are assertions correct\n"
    "3. Is data flow ID passing correct\n"
    "4. Are missing steps needed\n"
    "\n"
    "Return JSON:\n"
    '{"is_valid":true/false,"issues":["issue1"],"suggested_steps":[{"name":"step","method":"POST","url":"/api/xxx","body":{},"assertions":["assert1"]}],"suggested_assertions":["assert1"]}'
)
