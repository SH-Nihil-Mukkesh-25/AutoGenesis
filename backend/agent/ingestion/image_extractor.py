from __future__ import annotations

import logging
from io import BytesIO

from PIL import Image
import pytesseract

LOGGER = logging.getLogger("autogenesis.ingestion.image")

def extract_image_text(file_bytes: bytes) -> str:
    """Extract raw text from an image file using OCR."""
    try:
        image = Image.open(BytesIO(file_bytes))
        
        # Convert to RGB if necessary (e.g. for PNG with alpha channel)
        if image.mode in ("RGBA", "P"):
            image = image.convert("RGB")
            
        text = pytesseract.image_to_string(image)
        LOGGER.info("Extracted %d characters from image using OCR", len(text))
        return text
    except Exception as e:
        LOGGER.error("Failed to extract image text: %s", e)
        raise ValueError(f"Could not parse Image file: {e}")
