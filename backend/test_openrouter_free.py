import os
import requests

key = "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"

headers = {
    "Authorization": f"Bearer {key}",
    "Content-Type": "application/json",
    "HTTP-Referer": "http://localhost:3000",
    "X-Title": "AutoGenesis"
}
data = {
    "model": "meta-llama/llama-3.3-70b-instruct:free",
    "messages": [{"role": "user", "content": "Hello!"}],
    "max_tokens": 10
}

try:
    response = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=data)
    print("STATUS CODE OpenRouter:", response.status_code)
    print("OpenRouter Text:", response.text)
except Exception as e:
    print("OpenRouter ERROR:", str(e))
