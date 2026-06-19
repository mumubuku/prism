import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pathlib import Path

llm = ChatOpenAI(
    model="qwen3.6-plus",
    api_key="sk-sp-djI.guUrgYOEVsaR9-8sxv459pEHvtOCJcZclJOP06wPTh0sId0tzSIsMo3m4f6Xqj--29K1gy0HwD06LQrR4MfTD2mIv0trQjRoZh8BlekHgLkCTFWjhWg9SCMCe86MU_9e.MEUCIQC_EE2ZRDagF_p8NNVyh4wfCjYhuG0JKVaxtI25aHrvpAIgcjdpC-bEy95-5YJsPzAMjK2bKtj-ybZn2SHKykvXGVI",
    base_url="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
    temperature=0.1,
    max_tokens=500,
)

prompt = """Analyze the following test failure and find logic bugs in the backend code.

Failed test:
- Balance restoration check: balance not restored to initial value: expected annualLeave=10, actual=8
- Request: GET /api/employees/E001/leave-balance
- Response: {"employeeId": "E001", "balance": {"annualLeave": 8, "sickLeave": 5}}

Return analysis in JSON format:
```json
[
  {
    "title": "bug title",
    "severity": "high",
    "description": "bug description",
    "api_endpoint": "related endpoint",
    "expected_behavior": "expected behavior",
    "actual_behavior": "actual behavior",
    "suggested_fix": "fix suggestion",
    "confidence": 0.8
  }
]
```"""

print("Calling LLM...")
try:
    resp = llm.invoke([
        SystemMessage(content="You are a professional backend code logic bug analyzer."),
        HumanMessage(content=prompt),
    ])
    print("LLM response received!")
    content = resp.content
    print(f"Content length: {len(content)}")
    print(f"Content preview: {content[:300]}")

    result_path = "c:\\Users\\Administrator\\Documents\\trae_projects\\11\\output\\llm_raw_response.txt"
    Path(result_path).parent.mkdir(parents=True, exist_ok=True)
    Path(result_path).write_text(content, encoding="utf-8")
    print(f"Saved to: {result_path}")
except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()
