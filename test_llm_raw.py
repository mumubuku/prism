import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

llm = ChatOpenAI(
    model="qwen3.6-plus",
    api_key="sk-sp-djI.guUrgYOEVsaR9-8sxv459pEHvtOCJcZclJOP06wPTh0sId0tzSIsMo3m4f6Xqj--29K1gy0HwD06LQrR4MfTD2mIv0trQjRoZh8BlekHgLkCTFWjhWg9SCMCe86MU_9e.MEUCIQC_EE2ZRDagF_p8NNVyh4wfCjYhuG0JKVaxtI25aHrvpAIgcjdpC-bEy95-5YJsPzAMjK2bKtj-ybZn2SHKykvXGVI",
    base_url="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
    temperature=0.1,
    max_tokens=500,
)

prompt = """分析以下测试失败结果，找出后端代码中的逻辑缺陷。

失败测试:
- 余额恢复检查: 余额未恢复到初始值: 期望annualLeave=10, 实际=8
- 请求: GET /api/employees/E001/leave-balance
- 响应: {"employeeId": "E001", "balance": {"annualLeave": 8, "sickLeave": 5}}

请以JSON格式返回分析结果:
```json
[
  {
    "title": "问题标题",
    "severity": "high",
    "description": "问题描述",
    "api_endpoint": "相关接口",
    "expected_behavior": "期望行为",
    "actual_behavior": "实际行为",
    "suggested_fix": "修复建议",
    "confidence": 0.8
  }
]
```"""

print("Calling LLM...")
resp = llm.invoke([
    SystemMessage(content="你是一个专业的后端代码逻辑缺陷分析专家。"),
    HumanMessage(content=prompt),
])
print(f"LLM response received!")
print(f"Content: {resp.content[:500]}")

result_path = "c:\\Users\\Administrator\\Documents\\trae_projects\\11\\output\\llm_raw_response.txt"
from pathlib import Path
Path(result_path).parent.mkdir(parents=True, exist_ok=True)
Path(result_path).write_text(resp.content, encoding="utf-8")
print(f"Saved to: {result_path}")
