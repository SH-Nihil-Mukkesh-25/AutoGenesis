import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

key = os.getenv("CCAPI_API_KEY")

client = OpenAI(
    base_url="https://api.ccapi.ai/api/v1",
    api_key=key,
)

try:
    response = client.chat.completions.create(
        model="minimax/minimax-m2.5",
        messages=[{"role": "user", "content": "Tell me a joke"}],
        max_tokens=50
    )
    print("SUCCESS RAW:", response.model_dump_json(indent=2))
except Exception as e:
    print("ERROR:", str(e))
