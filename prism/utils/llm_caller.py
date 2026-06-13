from openai import OpenAI

from prism.models.config import PrismConfig


class LLMCaller:
    def __init__(self, config: PrismConfig):
        self.config = config
        cfg = config.llm
        self.client = OpenAI(
            api_key=cfg.api_key,
            base_url=cfg.base_url,
            timeout=180.0,
        )
        self.model = cfg.model_name
        self.max_tokens = cfg.max_tokens
        self.temperature = cfg.temperature

    def invoke(self, system_prompt: str, user_prompt: str) -> str:
        if self.config.verbose:
            print(f"  [LLM] Calling {self.model}...")

        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )

        msg = resp.choices[0].message
        content = msg.content or ""
        reasoning = msg.reasoning_content or ""

        if self.config.verbose:
            usage = resp.usage
            print(f"  [LLM] Response received: content_len={len(content)}, reasoning_len={len(reasoning)}, tokens={usage}")

        if content:
            return content
        if reasoning:
            return reasoning

        return ""
