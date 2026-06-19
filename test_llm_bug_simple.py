import json
import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from prism.agents.bug_analyzer import BugAnalyzerAgent
from prism.models.config import PrismConfig
from prism.models.schemas import PrismState, TestReport, TestExecution, HttpRequestLog, HttpResponseLog

config = PrismConfig()
analyzer = BugAnalyzerAgent(config)
print(f"LLM created: {analyzer.llm is not None}")

state = PrismState()
failed = TestExecution(
    test_case_id="TEST_001",
    test_case_name="余额恢复检查",
    passed=False,
    request=HttpRequestLog(method="GET", url="http://localhost:18081/api/employees/E001/leave-balance"),
    response=HttpResponseLog(status_code=200, body={"employeeId": "E001", "balance": {"annualLeave": 8, "sickLeave": 5}}),
    error_message="余额未恢复到初始值: 期望annualLeave=10, 实际=8",
)
report = TestReport(suite_name="链路测试", executions=[failed])
report.compute_summary()
state.test_reports.append(report)

print("Calling LLM for bug analysis...")
state = analyzer.analyze(state)

result_path = "c:\\Users\\Administrator\\Documents\\trae_projects\\11\\output\\llm_bug_result.txt"
from pathlib import Path
Path(result_path).parent.mkdir(parents=True, exist_ok=True)

lines = []
lines.append(f"Bug reports: {len(state.bug_reports)}")
for b in state.bug_reports:
    lines.append(f"  [{b.severity.value}] {b.title}")
    lines.append(f"  描述: {b.description}")
    if b.suggested_fix:
        lines.append(f"  修复建议: {b.suggested_fix}")
    lines.append(f"  置信度: {b.confidence}")
    lines.append("")

Path(result_path).write_text("\n".join(lines), encoding="utf-8")
print(f"Result saved to: {result_path}")
print("\n".join(lines))
