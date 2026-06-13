from pathlib import Path

from prism.models.config import PrismConfig
from prism.models.schemas import PrismState
from prism.tools.code_reader import JavaCodeReader
from prism.tools.chain_builder import ChainBuilder
from prism.tools.chain_executor import ChainExecutor
from prism.agents.test_designer import TestDesignerAgent
from prism.agents.test_runner import TestRunnerAgent
from prism.agents.bug_analyzer import BugAnalyzerAgent
from prism.utils.report import ReportGenerator
from prism.utils.chain_doc import generate_chain_doc_to_file


class PrismPipeline:

    def __init__(self, config: PrismConfig):
        self.config = config
        self.report_generator = ReportGenerator()

    def run(self) -> PrismState:
        state = self._analyze_code()
        state = self._build_and_execute_chains(state)
        state = self._design_and_execute_tests(state)
        state = self._analyze_bugs(state)
        return state

    def scan_only(self) -> PrismState:
        state = self._analyze_code()
        state = self._design_tests(state)
        return state

    def chain_only(self) -> PrismState:
        state = self._analyze_code()
        state = self._build_and_execute_chains(state)
        state = self._analyze_bugs(state)
        self.generate_report(state)
        return state

    def _analyze_code(self) -> PrismState:
        if self.config.verbose:
            print("\n" + "=" * 60)
            print("  Prism - 后端代码逻辑问题发现")
            print("=" * 60)
            print(f"  项目: {self.config.target.project_path}")
            print(f"  服务: {self.config.target.base_url}")
            print(f"  模块过滤: {self.config.target.module_filter or '全部'}")
            print("=" * 60)
            print("\n[Phase 1] 代码分析...")

        reader = JavaCodeReader()
        analysis = reader.read_project(
            self.config.target.project_path,
            self.config.target.source_dirs,
            module_filter=self.config.target.module_filter,
            exclude_modules=self.config.target.exclude_modules,
        )

        if self.config.verbose:
            print(f"  端点: {len(analysis.endpoints)}")
            print(f"  调用链: {len(analysis.call_chains)}")
            print(f"  模块: {len(analysis.modules)}")
            for mod_name, mod_info in analysis.modules.items():
                print(f"    {mod_name}: {len(mod_info.controllers)}C, {len(mod_info.services)}S, {len(mod_info.endpoints)}E")
            for cc in analysis.call_chains[:10]:
                print(f"    {cc.entry_method} -> {', '.join(cc.calls[:5])}")

        return PrismState(code_analysis=analysis)

    def _build_and_execute_chains(self, state: PrismState) -> PrismState:
        if self.config.verbose:
            print("\n[Phase 2] 链路构建与执行...")

        if not state.code_analysis or not state.code_analysis.endpoints:
            if self.config.verbose:
                print("  无端点数据，跳过链路构建")
            return state

        builder = ChainBuilder(self.config)
        chains = builder.build_chains(state.code_analysis, self.config.target.base_url)
        state.chain_links = chains

        if self.config.verbose:
            print(f"  识别到 {len(chains)} 条业务链路")
            for chain in chains:
                print(f"    {chain.name}: {chain.business_flow}")

        if not chains:
            return state

        executor = ChainExecutor(self.config.target.base_url, timeout=10.0, auth=self.config.target.auth)
        for chain in chains:
            execution = executor.execute_chain(chain)
            state.chain_executions.append(execution)
            if self.config.verbose:
                status = "✅" if execution.passed else "❌"
                print(f"  链路 {chain.name}: {status}")
                for sr in execution.step_results:
                    step_status = "✅" if sr.passed else "❌"
                    http_code = sr.response.status_code if sr.response else "N/A"
                    print(f"    {step_status} {sr.test_case_name} [HTTP {http_code}]")

        return state

    def _design_tests(self, state: PrismState) -> PrismState:
        if self.config.verbose:
            print("\n[Phase 3] 测试设计...")

        designer = TestDesignerAgent(self.config)
        state = designer.design(state)
        return state

    def _design_and_execute_tests(self, state: PrismState) -> PrismState:
        state = self._design_tests(state)

        if self.config.verbose:
            print("\n[Phase 4] 测试执行...")

        runner = TestRunnerAgent(self.config)
        state = runner.run(state)
        return state

    def _analyze_bugs(self, state: PrismState) -> PrismState:
        if self.config.verbose:
            print("\n[Phase 5] 问题分析...")

        analyzer = BugAnalyzerAgent(self.config)
        state = analyzer.analyze(state)

        if self.config.verbose:
            print(f"  发现 {len(state.bug_reports)} 个问题")
            for b in state.bug_reports:
                icon = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢", "info": "ℹ️"}.get(b.severity.value, "❓")
                print(f"    {icon} [{b.severity.value}] {b.title}")

        return state

    def generate_report(self, state: PrismState, output_path: str | Path | None = None) -> str:
        if not output_path:
            output_path = Path(self.config.output_dir) / "prism_report.md"

        report = self.report_generator.generate(state, output_path)

        doc_path = Path(self.config.output_dir) / "chain_doc.md"
        generate_chain_doc_to_file(state, str(doc_path))

        if self.config.verbose:
            print(f"\n报告已保存: {output_path}")
            print(f"链路文档: {doc_path}")

        return report
