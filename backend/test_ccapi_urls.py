import requests

key = "sk-fae2541f3604e8626f71454c65ab513c-6287ee10bccc4a30af2495e17e4cd9421600122411d79f4ff242311d2a45f912"
headers = {
    "Authorization": f"Bearer {key}",
    "Content-Type": "application/json"
}
data = {
    "model": "minimax/MiniMax-M2.5",
    "messages": [{"role": "user", "content": "Hello!"}],
    "max_tokens": 10
}

url = "https://api.ccapi.ai/api/v1/chat/completions"

try:
    response = requests.post(url, headers=headers, json=data, timeout=5)
    print(f"{url} -> {response.status_code}")
    print(response.text)
except Exception as e:
    print(f"{url} -> Error: {e}")
