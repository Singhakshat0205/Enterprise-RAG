import os, asyncio
from dotenv import load_dotenv
from openai import AsyncOpenAI
from ragas.llms import llm_factory
from ragas.metrics.collections import Faithfulness
from evals.pipeline import load_golden_dataset

load_dotenv()

async def main():
    client = AsyncOpenAI(
        api_key=os.getenv("JUDGE_GROQ") or os.getenv("GROQ_API_KEY"),
        base_url="https://api.groq.com/openai/v1",
    )

    s = load_golden_dataset()["rag_samples"][0]
    print("Sample keys:", list(s.keys()))

    contexts = [c[:300] for c in (s.get("actual_contexts") or s.get("relevant_contexts") or [])[:2]]
    response = (s.get("actual_response") or s.get("reference") or "").strip()
    inp = {
        "user_input": s["question"],
        "response": response,
        "retrieved_contexts": contexts,
    }
    print("Sizes (chars):", len(inp["user_input"]), len(response), sum(len(c) for c in contexts))

    combos = [
        ("openai/gpt-oss-20b", {}),
        ("openai/gpt-oss-20b", {"max_tokens": 2048}),
        ("openai/gpt-oss-20b", {"max_tokens": 4096}),
        ("qwen/qwen3.8-27b", {"max_tokens": 2048}),
    ]
    for model, kw in combos:
        try:
            llm = llm_factory(model, provider="openai", client=client, **kw)
            r = await Faithfulness(llm=llm).abatch_score([inp])
            print("OK  ", model, kw, r[0].value)
        except Exception as e:
            print("FAIL", model, kw, str(e)[:160])
        await asyncio.sleep(30)  # stay under your TPM limit

asyncio.run(main())