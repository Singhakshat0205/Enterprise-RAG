import os, asyncio
from dotenv import load_dotenv
from openai import AsyncOpenAI
from pydantic import BaseModel
from ragas.llms import llm_factory

load_dotenv()

class Out(BaseModel):
    statements: list[str]

PROMPT = "Split into short standalone statements: The sky is blue and grass is green."

async def main():
    client = AsyncOpenAI(
        api_key=os.getenv("JUDGE_GROQ") or os.getenv("GROQ_API_KEY"),
        base_url="https://api.groq.com/openai/v1",
    )
    combos = [
        ("openai/gpt-oss-20b", {}),
        ("openai/gpt-oss-20b", {"max_tokens": 2048}),
        ("openai/gpt-oss-120b", {"max_tokens": 2048}),
        ("llama-3.3-70b-versatile", {}),
    ]
    for model, kw in combos:
        try:
            llm = llm_factory(model, provider="openai", client=client, **kw)
            r = await llm.agenerate(PROMPT, Out)
            print("OK  ", model, kw, r.statements)
        except Exception as e:
            print("FAIL", model, kw, str(e)[:140])
        await asyncio.sleep(5)

asyncio.run(main())