from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class HttpMethod(str, Enum):
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    DELETE = "DELETE"
    PATCH = "PATCH"


class TestType(str, Enum):
    HAPPY_PATH = "happy_path"
    BOUNDARY_VALUE = "boundary_value"
    EQUIVALENCE_CLASS = "equivalence_class"
    ERROR_PATH = "error_path"
    CONCURRENCY = "concurrency"


class ApiParameter(BaseModel):
    name: str
    location: str = Field(default="body", description="path, query, header, body")
    param_type: str = Field(default="string", description="Java type: String, Integer, BigDecimal, etc.")
    required: bool = True
    description: str = ""
    default_value: str | None = None
    constraints: list[str] = Field(default_factory=list, description="e.g. 'not null', 'positive', 'max 100'")


class ApiResponse(BaseModel):
    status_code: int = 200
    body_schema: dict = Field(default_factory=dict)
    description: str = ""


class ApiEndpoint(BaseModel):
    path: str
    method: HttpMethod
    name: str = ""
    description: str = ""
    controller_class: str = ""
    parameters: list[ApiParameter] = Field(default_factory=list)
    request_body_type: str = ""
    success_response: ApiResponse = Field(default_factory=ApiResponse)
    error_responses: list[ApiResponse] = Field(default_factory=list)
    business_rules: list[str] = Field(default_factory=list, description="Extracted business rules")
    source_code: str = ""


class CodeFile(BaseModel):
    path: str
    package: str
    imports: list[str] = Field(default_factory=list)
    raw_source: str = ""


class ServiceCallChain(BaseModel):
    entry_method: str = Field(description="entry point, e.g. LeaveController.createLeave")
    calls: list[str] = Field(default_factory=list, description="ordered list of internal calls")
    cross_module_calls: list[str] = Field(default_factory=list, description="calls to other modules")
    dao_calls: list[str] = Field(default_factory=list, description="DAO/repository calls")


class ModuleInfo(BaseModel):
    name: str = Field(description="module name, e.g. leave, order, notification")
    controllers: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    endpoints: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)


class SecurityInfo(BaseModel):
    auth_type: str = Field(default="none", description="Detected auth type: none, basic, bearer, api_key, oauth2")
    auth_annotations: list[str] = Field(default_factory=list, description="Security annotations found, e.g. @PreAuthorize, @Secured")
    roles_required: list[str] = Field(default_factory=list, description="Roles required, e.g. OWNER_ADMIN, VET_ADMIN")
    security_config_class: str = Field(default="", description="Security configuration class name")
    login_endpoint: str = Field(default="", description="Login endpoint if detected")


class CodeAnalysis(BaseModel):
    files: list[CodeFile] = Field(default_factory=list)
    endpoints: list[ApiEndpoint] = Field(default_factory=list)
    service_logic_map: dict[str, str] = Field(default_factory=dict, description="method -> logic summary")
    call_chains: list[ServiceCallChain] = Field(default_factory=list, description="internal service call chains")
    modules: dict[str, ModuleInfo] = Field(default_factory=dict, description="module name -> module info")
    dto_registry: dict[str, dict] = Field(default_factory=dict, description="DTO class name -> field definitions")
    enum_registry: dict[str, list[str]] = Field(default_factory=dict, description="enum class name -> values")
    security_info: SecurityInfo = Field(default_factory=SecurityInfo, description="Security/authentication info")


class BoundaryCondition(BaseModel):
    parameter_name: str
    boundary_type: str = Field(description="min, max, empty, null, zero, negative, overflow, type_mismatch")
    test_value: str
    expected_behavior: str = ""
    rationale: str = ""


class TestStep(BaseModel):
    name: str
    method: HttpMethod
    url: str
    headers: dict = Field(default_factory=dict)
    body: dict | None = None
    query_params: dict = Field(default_factory=dict)
    preconditions: list[str] = Field(default_factory=list)
    expected_status: int = 200
    expected_body_contains: list[str] = Field(default_factory=list)
    expected_body_not_contains: list[str] = Field(default_factory=list)
    assertions: list[str] = Field(default_factory=list, description="Natural language assertions")


class TestCase(BaseModel):
    id: str
    name: str
    test_type: TestType
    target_endpoint: str
    description: str
    priority: int = Field(default=5, description="1-10")
    steps: list[TestStep] = Field(default_factory=list)
    boundaries_tested: list[BoundaryCondition] = Field(default_factory=list)
    setup_steps: list[TestStep] = Field(default_factory=list, description="Pre-requisite API calls")
    teardown_steps: list[TestStep] = Field(default_factory=list)


class TestSuite(BaseModel):
    target_api: str
    test_cases: list[TestCase] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.now)


class HttpRequestLog(BaseModel):
    method: str
    url: str
    headers: dict = Field(default_factory=dict)
    body: dict | None = None
    query_params: dict = Field(default_factory=dict)


class HttpResponseLog(BaseModel):
    status_code: int
    headers: dict = Field(default_factory=dict)
    body: dict | str | None = None
    elapsed_ms: float = 0


class TestExecution(BaseModel):
    test_case_id: str
    test_case_name: str
    passed: bool
    request: HttpRequestLog | None = None
    response: HttpResponseLog | None = None
    assertion_results: list[dict] = Field(default_factory=list, description="[{assertion, passed, detail}]")
    error_message: str | None = None
    execution_time_ms: float = 0


class TestReport(BaseModel):
    suite_name: str
    executions: list[TestExecution] = Field(default_factory=list)
    total: int = 0
    passed: int = 0
    failed: int = 0
    created_at: datetime = Field(default_factory=datetime.now)

    def compute_summary(self):
        self.total = len(self.executions)
        self.passed = sum(1 for e in self.executions if e.passed)
        self.failed = self.total - self.passed


class BugReport(BaseModel):
    title: str
    severity: Severity
    description: str
    api_endpoint: str = ""
    request_detail: str = ""
    expected_behavior: str = ""
    actual_behavior: str = ""
    response_detail: str = ""
    suggested_fix: str | None = None
    confidence: float = 0.5
    related_test_id: str = ""


class ChainStep(BaseModel):
    step_order: int = Field(description="步骤序号，从1开始")
    name: str = Field(description="步骤名称，如'创建请假'")
    method: HttpMethod
    url: str
    headers: dict = Field(default_factory=dict)
    body: dict | None = None
    query_params: dict = Field(default_factory=dict)
    expected_status: int = 200
    save_fields: dict[str, str] = Field(default_factory=dict, description="从响应中保存字段，如 {'leaveId': 'leaveId'} 供后续步骤引用")
    assertions: list[str] = Field(default_factory=list, description="本步骤完成后应满足的断言")


class ChainLink(BaseModel):
    id: str
    name: str = Field(description="链路名称，如'请假-审批-取消链路'")
    description: str = Field(description="链路业务描述")
    business_flow: str = Field(description="业务流程文字描述，如'员工提交请假→余额扣减→审批→取消→余额恢复'")
    steps: list[ChainStep] = Field(default_factory=list)
    state_assertions: list[str] = Field(default_factory=list, description="跨步骤状态断言，如'取消后余额应恢复到初始值'")
    priority: int = Field(default=10, description="1-10, 10=最关键")


class ChainExecution(BaseModel):
    chain_id: str
    chain_name: str
    passed: bool
    step_results: list[TestExecution] = Field(default_factory=list)
    state_assertion_results: list[dict] = Field(default_factory=list)
    context: dict = Field(default_factory=dict, description="步骤间传递的上下文数据")
    error_message: str | None = None


class PrismState(BaseModel):
    current_phase: str = "init"
    code_analysis: CodeAnalysis | None = None
    test_suites: list[TestSuite] = Field(default_factory=list)
    chain_links: list[ChainLink] = Field(default_factory=list)
    chain_executions: list[ChainExecution] = Field(default_factory=list)
    test_reports: list[TestReport] = Field(default_factory=list)
    bug_reports: list[BugReport] = Field(default_factory=list)
    iteration: int = 0
    messages: list[dict] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
