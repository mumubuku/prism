import json
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from prism.models.config import PrismConfig
from prism.models.schemas import PrismState, CodeAnalysis, ApiEndpoint, ApiParameter, HttpMethod
from prism.tools.code_reader import JavaCodeReader
from prism.prompts import CODE_ANALYZER_SYSTEM, CODE_ANALYZER_USER


class CodeAnalyzerAgent:

    def __init__(self, config: PrismConfig, llm: ChatOpenAI | None = None):
        self.config = config
        self.llm = llm
        if llm is None and config.llm.api_key:
            self.llm = self._create_llm()
        self.code_reader = JavaCodeReader()

    def _create_llm(self) -> ChatOpenAI:
        cfg = self.config.llm
        return ChatOpenAI(
            model=cfg.model_name,
            api_key=cfg.api_key,
            base_url=cfg.base_url,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
        )

    def analyze(self, state: PrismState) -> PrismState:
        if self.config.verbose:
            print("\n" + "=" * 60)
            print("Phase 1: 代码读取与API接口分析")
            print("=" * 60)

        code_analysis = self.code_reader.read_project(
            self.config.target.project_path,
            self.config.target.source_dirs,
        )

        if self.config.verbose:
            print(f"  解析文件: {len(code_analysis.files)}")
            print(f"  发现API端点: {len(code_analysis.endpoints)}")
            print(f"  服务层逻辑: {len(code_analysis.service_logic_map)} 条")

        if code_analysis.endpoints:
            code_analysis = self._enhance_with_llm(code_analysis)

        state.code_analysis = code_analysis
        state.current_phase = "code_analysis_complete"

        if self.config.verbose:
            for ep in code_analysis.endpoints:
                print(f"  [{ep.method.value}] {ep.path} - {ep.name}")
                for rule in ep.business_rules[:3]:
                    print(f"    - {rule}")

        return state

    def _enhance_with_llm(self, analysis: CodeAnalysis) -> CodeAnalysis:
        code_content = self._format_code(analysis)
        service_logic = json.dumps(analysis.service_logic_map, ensure_ascii=False, indent=2)

        prompt = CODE_ANALYZER_USER.replace("{code_content}", code_content[:8000]).replace("{service_logic}", service_logic[:3000])

        try:
            response = self.llm.invoke([
                SystemMessage(content=CODE_ANALYZER_SYSTEM),
                HumanMessage(content=prompt),
            ])

            enhanced = self._parse_llm_response(response.content, analysis)
            if enhanced:
                return enhanced
        except Exception as e:
            if self.config.verbose:
                print(f"  [CodeAnalyzer] LLM enhancement failed: {e}, using static analysis")

        return analysis

    def _format_code(self, analysis: CodeAnalysis) -> str:
        parts = []
        for f in analysis.files[:15]:
            parts.append(f"--- {f.path} (package: {f.package}) ---")
            parts.append(f.raw_source[:2000])
            parts.append("")
        return "\n".join(parts)

    def _parse_llm_response(self, response: str, original: CodeAnalysis) -> CodeAnalysis | None:
        try:
            json_match = response
            if "```json" in response:
                json_match = response.split("```json")[1].split("```")[0]
            elif "```" in response:
                json_match = response.split("```")[1].split("```")[0]

            data = json.loads(json_match.strip())

            if isinstance(data, list):
                endpoints = []
                for ep_data in data:
                    try:
                        params = []
                        for p in ep_data.get("parameters", []):
                            params.append(ApiParameter(
                                name=p.get("name", ""),
                                location=p.get("location", "body"),
                                param_type=p.get("param_type", "String"),
                                required=p.get("required", True),
                                description=p.get("description", ""),
                                constraints=p.get("constraints", []),
                            ))

                        endpoints.append(ApiEndpoint(
                            path=ep_data.get("path", ""),
                            method=HttpMethod(ep_data.get("method", "GET").upper()),
                            name=ep_data.get("name", ""),
                            description=ep_data.get("description", ""),
                            controller_class=ep_data.get("controller_class", ""),
                            parameters=params,
                            business_rules=ep_data.get("business_rules", []),
                            source_code=ep_data.get("source_code", ""),
                        ))
                    except Exception:
                        continue

                if endpoints:
                    original.endpoints = endpoints

        except (json.JSONDecodeError, KeyError, IndexError):
            pass

        return original
