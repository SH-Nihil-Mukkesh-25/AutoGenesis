from __future__ import annotations

import logging
from io import BytesIO

from PyPDF2 import PdfReader

LOGGER = logging.getLogger("autogenesis.ingestion.pdf")

def extract_pdf_text(file_bytes: bytes) -> str:
    """Extract raw text from a PDF file."""
    try:
        reader = PdfReader(BytesIO(file_bytes))
        text_pages = []
        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text:
                text_pages.append(text)
        
        full_text = "\n\n".join(text_pages)
        LOGGER.info("Extracted %d characters from PDF (%d pages)", len(full_text), len(reader.pages))
        return full_text
    except Exception as e:
        LOGGER.error("Failed to extract PDF text: %s", e)
        raise ValueError(f"Could not parse PDF file: {e}")
