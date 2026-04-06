import json
from unittest.mock import patch
from fastapi.testclient import TestClient
from api import app

client = TestClient(app)

@patch("agent.ingestion.document_parser.run_agent")
def test_ingest_document_txt(mock_run_agent):
    # Mock LLM structure parse response to return valid JSON
    mock_run_agent.return_value = {
        "response": '```json\n{"title": "Test Doc", "type": "Mock", "summary": "A mock summary", "key_entities": [], "potential_prompt": "Build me a test app", "confidence": 0.99}\n```'
    }
    
    file_content = b"This is a dummy test document for testing document ingestion. My name is Test User and I know Python."
    
    response = client.post("/ingest", files={"file": ("test.txt", file_content, "text/plain")})
    assert response.status_code == 200
    content = response.content.decode("utf-8")
        
    lines = content.split("\n\n")
    events = []
    for line in lines:
        if line.startswith("data: "):
            data = json.loads(line[6:])
            events.append(data)
            
    assert len(events) >= 3
    assert events[0]["step"] == "file_detected"
    assert events[1]["step"] == "extracting_text"
    assert events[-1]["step"] == "processing_complete"
    
    structured = events[-1]["data"]["structured"]
    assert "title" in structured
    assert "summary" in structured
    assert structured["title"] == "Test Doc"
