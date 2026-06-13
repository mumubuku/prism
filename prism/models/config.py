from pydantic import BaseModel, Field
from pathlib import Path


class LLMConfig(BaseModel):
    provider: str = Field(default="openai", description="LLM provider")
    model_name: str = Field(default="qwen3.6-flash", description="Model name")
    api_key: str = Field(default="", description="API key (set via DASHSCOPE_API_KEY env var)")
    base_url: str = Field(default="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1", description="API base URL")
    temperature: float = Field(default=0.1, description="Temperature")
    max_tokens: int = Field(default=16384, description="Max tokens per request")


class AuthConfig(BaseModel):
    auth_type: str = Field(default="none", description="Authentication type: none, basic, bearer, api_key")
    username: str = Field(default="", description="Username for basic auth")
    password: str = Field(default="", description="Password for basic auth")
    token: str = Field(default="", description="Bearer token for bearer auth")
    api_key_name: str = Field(default="", description="API key header/query name")
    api_key_value: str = Field(default="", description="API key value")
    api_key_location: str = Field(default="header", description="API key location: header or query")
    login_url: str = Field(default="", description="Login endpoint URL for dynamic token acquisition")
    login_body: dict = Field(default_factory=dict, description="Login request body")
    login_token_field: str = Field(default="token", description="Field name in login response containing auth token")


class TargetConfig(BaseModel):
    project_path: Path = Field(default=Path("."), description="Target project path")
    language: str = Field(default="java", description="Programming language")
    base_url: str = Field(default="http://localhost:8080", description="Backend API base URL")
    source_dirs: list[str] = Field(default=["src/main/java"], description="Source directories")
    entry_packages: list[str] = Field(default=[], description="Entry packages to focus on")
    module_filter: list[str] = Field(default=[], description="Only analyze these modules, e.g. ['leave', 'order']")
    exclude_modules: list[str] = Field(default=["common", "util", "config", "core"], description="Modules to skip")
    auth: AuthConfig = Field(default_factory=AuthConfig, description="Authentication configuration")


class TestStrategyConfig(BaseModel):
    enable_happy_path: bool = Field(default=True, description="Generate main path tests")
    enable_boundary: bool = Field(default=True, description="Generate boundary value tests")
    enable_equivalence: bool = Field(default=True, description="Generate equivalence class tests")
    enable_error_path: bool = Field(default=True, description="Generate error/exception path tests")
    enable_concurrency: bool = Field(default=False, description="Generate concurrency tests")
    enable_llm_chain_review: bool = Field(default=False, description="Use LLM to review generated chains")
    boundary_sample_count: int = Field(default=3, description="Samples per boundary")
    max_test_cases_per_api: int = Field(default=15, description="Max test cases per API endpoint")
    request_timeout_seconds: float = Field(default=30.0, description="HTTP request timeout")
    retry_on_failure: int = Field(default=1, description="Retry count for failed requests")


class PrismConfig(BaseModel):
    llm: LLMConfig = Field(default_factory=LLMConfig)
    target: TargetConfig = Field(default_factory=TargetConfig)
    strategy: TestStrategyConfig = Field(default_factory=TestStrategyConfig)
    verbose: bool = Field(default=True)
    max_iterations: int = Field(default=3, description="Max verify-and-fix iterations")
    output_dir: str = Field(default="./prism_reports", description="Report output directory")
