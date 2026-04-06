import requests

key = "sk-fae2541f3604e8626f71454c65ab513c-6287ee10bccc4a30af2495e17e4cd9421600122411d79f4ff242311d2a45f912"
headers = {
    "Authorization": f"Bearer {key}",
    "Content-Type": "application/json"
}

url = "https://api.ccapi.ai/api/v1/models"

try:
    response = requests.get(url, headers=headers, timeout=5)
    print(f"{url} -> {response.status_code}")
    
    if response.status_code == 200:
        models = response.json().get('data', [])
        for m in models:
            if 'minimax' in m['id'].lower() or 'mini' in m['id'].lower() or 'm2.5' in m['id'].lower():
                print("FOUND MATCH:", m['id'])
            if 'deepseek' in m['id'].lower():
                pass
        
        # also print first 5
        print("First 5:", [m['id'] for m in models[:5]])
except Exception as e:
    print(f"{url} -> Error: {e}")
