import sys
import traceback
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from prism.agents.bug_analyzer import BugAnalyzerAgent
from prism.models.config import PrismConfig
from prism.models.schemas import PrismState, TestReport, TestExecution, HttpRequestLog, HttpResponseLog
from pathlib import Path

config = PrismConfig(verbose=True)
analyzer = BugAnalyzerAgent(config)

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

print("Starting analysis...")
try:
    state = analyzer.analyze(state)
    print(f"Done! Bug reports: {len(state.bug_reports)}")
    for b in state.bug_reports:
        print(f"  [{b.severity.value}] {b.title}")
        print(f"  描述: {b.description[:200]}")
        if b.suggested_fix:
            print(f"  修复: {b.suggested_fix[:200]}")
except Exception as e:
    print(f"ERROR: {e}")
    traceback.print_exc()

result_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/bug_analyzer_result.txt")
result_path.parent.mkdir(parents=True, exist_ok=True)
lines = [f"Bug reports: {len(state.bug_reports)}"]
for b in state.bug_reports:
    lines.append(f"  [{b.severity.value}] {b.title}")
    lines.append(f"  描述: {b.description}")
    if b.suggested_fix:
        lines.append(f"  修复: {b.suggested_fix}")
    lines.append(f"  置信度: {b.confidence}")
result_path.write_text("\n".join(lines), encoding="utf-8")
print(f"Saved to: {result_path}")
