import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from prism.utils.llm_caller import LLMCaller
from prism.models.config import PrismConfig
from pathlib import Path

config = PrismConfig()
caller = LLMCaller(config)

print("Testing LLMCaller with qwen3.6-flash...")
result = caller.invoke(
    "You are a professional backend code logic bug analyzer.",
    "Analyze this test failure: Balance not restored after leave cancellation. Expected annualLeave=10, actual=8. Return a brief analysis in 2-3 sentences."
)
print(f"Result length: {len(result)}")
print(f"Result: {result[:500]}")

out_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/llm_caller_test.txt")
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(result, encoding="utf-8")
print(f"Saved to: {out_path}")
