from __future__ import annotations

import json
import logging

from fastapi import UploadFile

from .image_extractor import extract_image_text
from .pdf_extractor import extract_pdf_text
from .text_cleaner import clean_extracted_text
from .document_parser import parse_document

LOGGER = logging.getLogger("autogenesis.ingestion.loader")

async def ingest_stream(content: bytes, filename: str):
    """
    Orchestrate the ingestion of a document and yield SSE events.
    """
    filename = filename or "unknown"
    ext = filename.split(".")[-1].lower() if "." in filename else ""
    
    yield {"step": "file_detected", "message": f"Detected {ext.upper()} file: {filename}"}
    
    try:
        yield {"step": "extracting_text", "message": "Extracting text..."}
        
        # 1. Extract raw text
        raw_text = ""
        if ext == "pdf":
            raw_text = extract_pdf_text(content)
        elif ext in ("png", "jpg", "jpeg", "bmp", "webp"):
            raw_text = extract_image_text(content)
        elif ext in ("txt", "md", "csv", "json"):
            # Decode text directly
            raw_text = content.decode("utf-8", errors="replace")
        else:
            raise ValueError(f"Unsupported file format: {ext}")
            
        if not raw_text or not raw_text.strip():
            raise ValueError("No text could be extracted from this file.")
            
        # 2. Clean text
        cleaned_text = clean_extracted_text(raw_text)
        
        yield {"step": "parsing_document", "message": "Analyzing text structure..."}
        
        # 3. LLM Parsing
        structured_data, confidence = parse_document(cleaned_text, filename)
        
        yield {
            "step": "processing_complete",
            "message": "Document parsed successfully",
            "data": {
                "raw_text": cleaned_text,
                "structured": structured_data,
                "confidence": confidence,
            }
        }
        
    except Exception as e:
        LOGGER.exception("Ingestion failed")
        yield {
            "step": "error",
            "message": f"Failed to process document: {e}",
            "data": {}
        }
