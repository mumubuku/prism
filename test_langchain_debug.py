import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from langchain_openai import ChatOpenAI
from langchain_core.messages import AIMessage
from pathlib import Path

llm = ChatOpenAI(
    model="qwen3.6-flash",
    api_key="sk-sp-djI.guUrgYOEVsaR9-8sxv459pEHvtOCJcZclJOP06wPTh0sId0tzSIsMo3m4f6Xqj--29K1gy0HwD06LQrR4MfTD2mIv0trQjRoZh8BlekHgLkCTFWjhWg9SCMCe86MU_9e.MEUCIQC_EE2ZRDagF_p8NNVyh4wfCjYhuG0JKVaxtI25aHrvpAIgcjdpC-bEy95-5YJsPzAMjK2bKtj-ybZn2SHKykvXGVI",
    base_url="https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
    temperature=0.1,
    max_tokens=4096,
)

print("Testing LangChain ChatOpenAI with qwen3.6-flash...")
resp = llm.invoke("Hello, say hi in one sentence")
print(f"Type: {type(resp)}")
print(f"Content: {repr(resp.content)}")
print(f"Additional kwargs keys: {list(resp.additional_kwargs.keys())}")
print(f"Additional kwargs: {resp.additional_kwargs}")

out_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/langchain_debug.txt")
out_path.parent.mkdir(parents=True, exist_ok=True)
debug_info = f"content={repr(resp.content)}\nadditional_kwargs={resp.additional_kwargs}\nresponse_metadata={resp.response_metadata}\n"
out_path.write_text(debug_info, encoding="utf-8")
print(f"Saved to: {out_path}")
