from __future__ import annotations

import re

def clean_extracted_text(raw_text: str) -> str:
    """
    Clean OCR or PDF extracted text.
    Removes null bytes, normalizes whitespace, and strips non-printable characters
    while preserving newlines and basic formatting.
    """
    if not raw_text:
        return ""
        
    # Remove null bytes
    text = raw_text.replace('\x00', '')
    
    # Replace weird unicode spaces with standard space
    text = re.sub(r'[\xa0\u2002-\u200b\u202f\u205f\u3000]', ' ', text)
    
    # Collapse 3+ newlines into 2
    text = re.sub(r'\n{3,}', '\n\n', text)
    
    # Replace multiple spaces with a single space
    text = re.sub(r'[ ]{2,}', ' ', text)
    
    # Remove non-printable characters except standard whitespace
    text = "".join(c for c in text if c.isprintable() or c in ('\n', '\r', '\t'))
    
    return text.strip()
