import os
import requests
from dotenv import load_dotenv

load_dotenv()

key = os.getenv("CCAPI_API_KEY")

headers = {
    "Authorization": f"Bearer {key}",
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
}
data = {
    "model": "minimax/MiniMax-M2.5",
    "messages": [{"role": "user", "content": "Hello!"}],
    "max_tokens": 10
}

try:
    response = requests.post("https://api.ccapi.ai/v1/chat/completions", headers=headers, json=data)
    print("STATUS CODE /v1/chat/completions:", response.status_code)
    print(response.text)
except Exception as e:
    print("ERROR:", str(e))
