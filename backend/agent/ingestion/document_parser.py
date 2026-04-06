from __future__ import annotations

import json
import logging

from agent.agent import run_agent

LOGGER = logging.getLogger("autogenesis.ingestion.parser")

def parse_document(cleaned_text: str, filename: str) -> tuple[dict, float]:
    """
    Send raw text to LLM to extract structured data and compute a confidence score.
    Returns:
        tuple: (structured_json_dict, confidence_score_float)
    """
    prompt = f"""You are a document intelligence AI. Analyze this extracted text and convert it into a structured JSON representation of an app/project idea or context.

FILENAME: {filename}

RAW TEXT:
---
{cleaned_text[:8000]} # Truncated if extremely long to save context
---

Generate a JSON object containing:
1. "title": A short inferred title for this document.
2. "type": What kind of document is this? (e.g. "resume", "design specs", "brainstorm", "code snippet")
3. "summary": 2-3 sentence summary of the core intent or content.
4. "key_entities": List of important terms, skills, or features mentioned.
5. "potential_prompt": If this were turned into a prompt for a code generator, what would the ideal prompt be?
6. "confidence": A number from 0.0 to 1.0 indicating how confident you are that this text was parsed correctly and contains coherent information. (e.g. 0.9 for a clear resume, 0.2 for random OCR garbage).

Return ONLY valid JSON. Nothing else."""

    try:
        LOGGER.info("Sending %d chars to LLM for structural parsing", len(cleaned_text))
        result = run_agent(prompt, mode="plan")
        
        response_text = result.get("response", "") if isinstance(result, dict) else str(result)
        
        # Extract JSON block
        json_str = response_text
        if "```json" in response_text:
            json_str = response_text.split("```json")[1].split("```")[0].strip()
        elif "```" in response_text:
            json_str = response_text.split("```")[1].split("```")[0].strip()
            
        structured_data = json.loads(json_str)
        
        confidence = float(structured_data.get("confidence", 0.5))
        
        # Clamp confidence
        confidence = max(0.0, min(1.0, confidence))
        
        return structured_data, confidence
        
    except Exception as e:
        LOGGER.error("Failed to parse document with LLM: %s", e)
        # Fallback to a basic structure
        fallback = {
            "title": filename,
            "type": "unknown document",
            "summary": "Failed to extract structured meaning from this document.",
            "key_entities": [],
            "potential_prompt": cleaned_text[:500] + ("..." if len(cleaned_text) > 500 else ""),
            "error": str(e)
        }
        return fallback, 0.1
