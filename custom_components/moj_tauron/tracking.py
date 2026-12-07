"""Pure helpers for local persistent document discovery."""
from hashlib import sha256

def document_key(number):
    if not isinstance(number, str) or not number.strip():
        raise ValueError("missing document identifier")
    return sha256(number.strip().encode("utf-8")).hexdigest()

def observe(previous, documents):
    """First complete read is a baseline. Never forget already seen documents."""
    keys = {row[0] for row in documents}
    if previous is None:
        return sorted(keys), []
    seen = set(previous)
    new = [row for row in documents if row[0] not in seen]
    combined = sorted(seen | keys)
    if len(combined) > 10000:
        raise ValueError("document tracking limit")
    return combined, new
