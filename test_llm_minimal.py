import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from langchain_openai import ChatOpenAI
from pathlib import Path

llm = ChatOpenAI(
    model="qwen3.6-plus",
    api_key="sk-sp-djI.guUrgYOEVsaR9-8sxv459pEHvtOCJcZclJOP06wPTh0sId0tzSIsMo3m4f6Xqj--29K1gy0HwD06LQrR4MfTD2mIv0trQjRoZh8BlekHgLkCTFWjhWg9SCMCe86MU_9e.MEUCIQC_EE2ZRDagF_p8NNVyh4wfCjYhuG0JKVaxtI25aHrvpAIgcjdpC-bEy95-5YJsPzAMjK2bKtj-ybZn2SHKykvXGVI",
    base_url="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
    temperature=0.1,
    max_tokens=200,
)

print("STEP 1: Simple invoke")
resp = llm.invoke("Hello, say hi in one sentence")
print(f"STEP 1 DONE: type={type(resp)}, content={repr(resp.content[:100])}")

out_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/llm_test.txt")
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(f"Response: {resp.content}\n", encoding="utf-8")
print(f"STEP 2: File written to {out_path}")
