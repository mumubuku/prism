import sys
sys.path.insert(0, "c:\\Users\\Administrator\\Documents\\trae_projects\\11")

from openai import OpenAI
from prism.models.config import PrismConfig
from pathlib import Path
import json

config = PrismConfig()
cfg = config.llm
client = OpenAI(api_key=cfg.api_key, base_url=cfg.base_url, timeout=60.0)

prompt = "A leave balance test failed: expected annualLeave=10 after cancellation, but got 8. What logic bug could cause this? Reply in 2 sentences only."

print("STEP 1: Calling qwen3.6-flash with short prompt...")
try:
    resp = client.chat.completions.create(
        model="qwen3.6-flash",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1024,
    )
    msg = resp.choices[0].message
    print(f"STEP 2: content={repr(msg.content[:200] if msg.content else 'EMPTY')}")
    print(f"STEP 3: reasoning={repr(msg.reasoning_content[:200] if msg.reasoning_content else 'EMPTY')}")
    print(f"STEP 4: finish_reason={resp.choices[0].finish_reason}")
    print(f"STEP 5: usage={resp.usage}")
    
    out_path = Path("c:/Users/Administrator/Documents/trae_projects/11/output/short_prompt_test.txt")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(f"content={msg.content}\nreasoning={msg.reasoning_content}\nusage={resp.usage}\n", encoding="utf-8")
    print(f"STEP 6: Saved to {out_path}")
except Exception as e:
    print(f"ERROR: {e}")
    import traceback
    traceback.print_exc()
