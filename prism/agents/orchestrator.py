from pathlib import Path
from deepagents import create_deep_agent
from deepagents.middleware.subagents import SubAgent
from langchain.chat_models import init_chat_model

from prism.models.config import PrismConfig
from prism.models.schemas import PrismState
from prism.tools.prism_tools import (
    read_code_tool,
    analyze_api_tool,
    design_tests_tool,
    execute_tests_tool,
    build_chain_links_tool,
    execute_chain_links_tool,
    analyze_bugs_tool,
)
from prism.utils.report import ReportGenerator


PRISM_SYSTEM_PROMPT = """# Prism - 后端代码逻辑问题发现Agent

你是一个专业的后端代码逻辑测试Agent，名为Prism（棱镜）。你的使命是通过接口调用发现后端代码中的逻辑缺陷。

## 工作流程

你必须严格按照以下流程执行任务：

### Phase 1: 代码分析
1. 使用 `read_code_tool` 读取目标项目的Java源码
2. 使用 `analyze_api_tool` 分析提取的API端点和业务规则

### Phase 2: 链路测试设计（核心功能）
3. 使用 `build_chain_links_tool` 根据API端点自动识别业务链路
   - 这会生成跨接口的业务流程测试，如：请假→扣减→审批→取消
   - 链路测试是发现逻辑缺陷的最有效方式
4. 仔细审查生成的链路，确保覆盖关键业务场景

### Phase 3: 执行链路测试
5. 使用 `execute_chain_links_tool` 执行链路测试（优先执行）

### Phase 4: 单接口测试
6. 使用 `design_tests_tool` 为每个API端点设计测试用例
7. 使用 `execute_tests_tool` 执行单接口测试

### Phase 5: 问题分析
8. 使用 `analyze_bugs_tool` 分析测试结果，发现逻辑问题
9. 如果发现高级别问题（critical/high），重新设计针对性测试并再次执行

## 关键原则

- **链路测试优先**: 跨接口的业务流程测试比单接口测试更能发现逻辑缺陷
- **闭环验证**: 生成→执行→分析→迭代，直到没有新的高级别问题
- **数据依赖**: 链路测试中步骤间有数据传递（如创建请假返回leaveId，后续步骤使用该ID）
- **余额/状态断言**: 特别关注余额扣减和恢复、状态转换的正确性
"""


CODE_ANALYZER_SUBAGENT = SubAgent(
    name="code-analyzer",
    description="专门负责读取和分析Java后端源码，提取API端点定义和业务规则。当需要理解代码逻辑时使用。",
    system_prompt="""你是一个专业的Java后端代码分析专家。

你的任务：
1. 使用 read_code_tool 读取项目源码
2. 使用 analyze_api_tool 分析提取的端点和业务规则

重点关注：
- REST API端点的完整定义（路径、方法、参数、约束）
- 业务规则和验证逻辑
- 状态转换条件
- 余额/库存相关的扣减和恢复逻辑
""",
)

CHAIN_TEST_SUBAGENT = SubAgent(
    name="chain-tester",
    description="专门负责业务链路测试。构建跨接口的业务流程测试（如请假→扣减→审批→取消），执行链路并验证状态和余额断言。这是发现逻辑缺陷的核心能力。",
    system_prompt="""你是一个专业的业务链路测试专家。链路测试是发现后端逻辑缺陷的最有效方式。

你的任务：
1. 使用 build_chain_links_tool 根据API端点构建业务链路
2. 仔细审查每个链路的步骤和断言
3. 使用 execute_chain_links_tool 执行链路测试

重点关注：
- 步骤间的数据传递（如创建返回的ID供后续步骤使用）
- 余额扣减和恢复的正确性
- 状态转换的完整性
- 取消/拒绝后余额是否正确恢复
""",
)

BUG_ANALYZER_SUBAGENT = SubAgent(
    name="bug-analyzer",
    description="专门负责分析测试执行结果，发现后端代码中的逻辑问题。当有测试失败结果需要分析时使用。",
    system_prompt="""你是一个专业的逻辑缺陷分析专家。

你的任务：
1. 使用 analyze_bugs_tool 分析测试执行结果
2. 识别逻辑错误的根本原因
3. 提出具体的修复建议

重点关注：
- 余额扣减/恢复不一致
- 状态转换逻辑错误
- 边界条件处理不当
- 缺失的验证检查
""",
)


class PrismOrchestrator:

    def __init__(self, config: PrismConfig):
        self.config = config
        self.report_generator = ReportGenerator()
        self._prism_state = PrismState()
        self.agent = self._build_agent()

    def _build_agent(self):
        tools = [
            read_code_tool,
            analyze_api_tool,
            design_tests_tool,
            execute_tests_tool,
            build_chain_links_tool,
            execute_chain_links_tool,
            analyze_bugs_tool,
        ]

        subagents = [
            CODE_ANALYZER_SUBAGENT,
            CHAIN_TEST_SUBAGENT,
            BUG_ANALYZER_SUBAGENT,
        ]

        if self.config.llm.api_key:
            model = init_chat_model(
                model=f"openai:{self.config.llm.model_name}",
                api_key=self.config.llm.api_key,
                base_url=self.config.llm.base_url,
                temperature=self.config.llm.temperature,
                max_tokens=self.config.llm.max_tokens,
            )
        else:
            model = init_chat_model(model="openai:gpt-4o-mini")

        agent = create_deep_agent(
            tools=tools,
            system_prompt=PRISM_SYSTEM_PROMPT,
            subagents=subagents,
            model=model,
        )

        return agent

    def run(self, project_path: str | Path | None = None) -> PrismState:
        if project_path:
            self.config.target.project_path = Path(project_path)

        if self.config.verbose:
            print("\n" + "=" * 60)
            print("  Prism - 后端代码逻辑问题发现Agent (DeepAgents)")
            print("  棱镜折射，照见隐藏的逻辑缺陷")
            print("=" * 60)
            print(f"  项目路径: {self.config.target.project_path}")
            print(f"  目标服务: {self.config.target.base_url}")
            print(f"  LLM模型: {self.config.llm.model_name}")
            print("=" * 60)

        task_message = (
            f"请分析以下后端项目，通过接口调用发现逻辑问题。\n\n"
            f"项目路径: {self.config.target.project_path}\n"
            f"目标服务URL: {self.config.target.base_url}\n\n"
            f"请按照工作流程执行：\n"
            f"1. 读取并分析代码\n"
            f"2. 构建业务链路测试\n"
            f"3. 设计单接口测试\n"
            f"4. 执行所有测试\n"
            f"5. 分析发现的逻辑问题\n"
        )

        result = self.agent.invoke({
            "messages": [{"role": "user", "content": task_message}]
        })

        if self.config.verbose:
            self._print_deep_agent_result(result)

        return self._prism_state

    def _print_deep_agent_result(self, result: dict) -> None:
        print("\n" + "=" * 60)
        print("  Prism DeepAgent 分析完成")
        print("=" * 60)

        messages = result.get("messages", [])
        if messages:
            final_msg = messages[-1]
            if hasattr(final_msg, "content"):
                content = final_msg.content
                if content:
                    print("\n  最终分析结果:\n")
                    for line in content.split("\n")[:50]:
                        print(f"  {line}")

        tool_calls_count = 0
        for msg in messages:
            if hasattr(msg, "tool_calls") and msg.tool_calls:
                tool_calls_count += len(msg.tool_calls)

        print(f"\n  工具调用次数: {tool_calls_count}")
        print("=" * 60)

    def generate_report(self, state: PrismState, output_path: str | Path | None = None) -> str:
        return self.report_generator.generate(state, output_path)
