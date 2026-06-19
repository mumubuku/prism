import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from openai import OpenAI
from pathlib import Path

client = OpenAI(
    api_key="sk-sp-djI.guUrgYOEVsaR9-8sxv459pEHvtOCJcZclJOP06wPTh0sId0tzSIsMo3m4f6Xqj--29K1gy0HwD06LQrR4MfTD2mIv0trQjRoZh8BlekHgLkCTFWjhWg9SCMCe86MU_9e.MEUCIQC_EE2ZRDagF_p8NNVyh4wfCjYhuG0JKVaxtI25aHrvpAIgcjdpC-bEy95-5YJsPzAMjK2bKtj-ybZn2SHKykvXGVI",
    base_url="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
)

print("Testing qwen3.6-flash with OpenAI SDK...")
resp = client.chat.completions.create(
    model="qwen3.6-flash",
    messages=[{"role": "user", "content": "Hello, say hi in one sentence"}],
    max_tokens=500,
)

print(f"Response ID: {resp.id}")
print(f"Model: {resp.model}")
print(f"Choices count: {len(resp.choices)}")

for choice in resp.choices:
    msg = choice.message
    print(f"  Finish reason: {choice.finish_reason}")
    print(f"  Content: {repr(msg.content)}")
    print(f"  Role: {msg.role}")
    print(f"  All attrs: {dir(msg)}")
    if hasattr(msg, 'reasoning_content'):
        print(f"  Reasoning content: {repr(msg.reasoning_content[:200])}")
    print(f"  Model dump: {msg.model_dump()}")

out_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/openai_sdk_test.txt")
out_path.parent.mkdir(parents=True, exist_ok=True)
dump = resp.model_dump_json(indent=2)
out_path.write_text(dump, encoding="utf-8")
print(f"Full response saved to: {out_path}")
