import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from openai import OpenAI
from prism.models.config import PrismConfig
from pathlib import Path

config = PrismConfig()
cfg = config.llm
client = OpenAI(api_key=cfg.api_key, base_url=cfg.base_url, timeout=120.0)

prompt = """Analyze this test failure and find logic bugs.

Failed test:
- Balance restoration check: balance not restored to initial value: expected annualLeave=10, actual=8
- Request: GET /api/employees/E001/leave-balance
- Response: {"employeeId": "E001", "balance": {"annualLeave": 8, "sickLeave": 5}}

Return analysis as JSON array:
```json
[{"title": "...", "severity": "high", "description": "...", "suggested_fix": "...", "confidence": 0.8}]
```"""

print("Calling qwen3.6-flash directly...")
resp = client.chat.completions.create(
    model="qwen3.6-flash",
    messages=[
        {"role": "system", "content": "You are a professional backend code logic bug analyzer."},
        {"role": "user", "content": prompt},
    ],
    temperature=0.1,
    max_tokens=16384,
)

msg = resp.choices[0].message
print(f"Content: {repr(msg.content[:500] if msg.content else 'EMPTY')}")
print(f"Reasoning: {repr(msg.reasoning_content[:500] if msg.reasoning_content else 'EMPTY')}")
print(f"Finish reason: {resp.choices[0].finish_reason}")
print(f"Usage: {resp.usage}")

out_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/openai_direct_bug.txt")
out_path.parent.mkdir(parents=True, exist_ok=True)
content = msg.content or ""
reasoning = msg.reasoning_content or ""
out_path.write_text(f"=== Content ===\n{content}\n\n=== Reasoning ===\n{reasoning}\n\n=== Usage ===\n{resp.usage}\n", encoding="utf-8")
print(f"Saved to: {out_path}")
