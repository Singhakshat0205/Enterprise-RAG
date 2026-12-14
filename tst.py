import os
import requests

url = "https://deepsearch.jina.ai/v1/chat/completions"
headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer jina_7fe3aed092c145eb889718e309d73b350aU5RUFCTr9L8a_-LFL9PU8O8NnT",
}

payload = {
    "model": "jina-deepsearch-v1",
    "messages": [
        {"role": "user", "content": "Hi!"},
        {"role": "assistant", "content": "Hi, how can I help you?"},
        {"role": "user", "content": "What's the latest blog post from Jina AI?"},
    ],
    "reasoning_effort": "low",  # "low", "medium", or "high"
    "stream": False,
}

response = requests.post(url, headers=headers, json=payload)
response.raise_for_status()
data = response.json()
print(data["choices"][0]["message"]["content"])
