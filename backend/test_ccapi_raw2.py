import os
import requests
from dotenv import load_dotenv

load_dotenv()

key = os.getenv("CCAPI_API_KEY")

headers = {
    "Authorization": f"Bearer {key}",
    "Content-Type": "application/json"
}
data = {
    "model": "minimax/MiniMax-M2.5",
    "messages": [{"role": "user", "content": "Hello!"}],
    "max_tokens": 10
}

try:
    response = requests.post("https://api.ccapi.ai/chat/completions", headers=headers, json=data)
    print("STATUS CODE /chat/completions:", response.status_code)
except Exception as e:
    print("ERROR:", str(e))

try:
    response = requests.post("https://ccapi.ai/v1/chat/completions", headers=headers, json=data)
    print("STATUS CODE /v1/chat/completions:", response.status_code)
except Exception as e:
    pass
