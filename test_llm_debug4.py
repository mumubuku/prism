import sys
import traceback
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from prism.utils.llm_caller import LLMCaller
from prism.models.config import PrismConfig
from prism.prompts import BUG_ANALYZER_SYSTEM, BUG_ANALYZER_USER
from pathlib import Path

config = PrismConfig()
caller = LLMCaller(config)

endpoints_summary = "- [GET] /api/employees/E001/leave-balance: Get employee leave balance"
test_results = "Suite: 链路测试 - Total: 1, Passed: 0, Failed: 1\n  [FAIL] 余额恢复检查\n    HTTP 200"
failed_details = "Test: 余额恢复检查\n  Request: GET http://localhost:18081/api/employees/E001/leave-balance\n  Response: HTTP 200\n  Body: {\"employeeId\": \"E001\", \"balance\": {\"annualLeave\": 8, \"sickLeave\": 5}}\n  Error: 余额未恢复到初始值: 期望annualLeave=10, 实际=8"

prompt = BUG_ANALYZER_USER.replace("{endpoints_summary}", endpoints_summary).replace("{test_results}", test_results).replace("{failed_details}", failed_details)

print("STEP 1: Calling LLM...")
try:
    result = caller.invoke(BUG_ANALYZER_SYSTEM, prompt)
    print(f"STEP 2: Result received, length={len(result)}")
    print(f"STEP 3: Result preview: {result[:300]}")
    
    out_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/llm_bug_raw2.txt")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(result, encoding="utf-8")
    print(f"STEP 4: Saved to {out_path}")
except Exception as e:
    print(f"ERROR: {e}")
    traceback.print_exc()
