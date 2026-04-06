import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

key = os.getenv("GEMINI_API_KEY")

client = OpenAI(
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    api_key=key,
)

try:
    response = client.chat.completions.create(
        extra_headers={
            "Referer": "http://localhost:3000",
            "HTTP-Referer": "http://localhost:3000"
        },
        model="gemini-2.5-flash",
        messages=[{"role": "user", "content": "Hello!"}],
        max_tokens=10
    )
    print("STATUS CODE GEMINI OPENAI:", "SUCCESS")
    print(response.choices[0].message.content)
except Exception as e:
    print("ERROR:", str(e))
