"""Pure validation and canonicalization for user-approved visual memories."""
import hashlib
import json
import unicodedata

MAX_DESCRIPTION = 4000
MAX_OBJECTS = 20
MAX_FACT_FIELD = 240


class VisualMemoryError(ValueError):
    def __init__(self, code, message, status=400):
        self.code, self.message, self.status = code, message, status
        super().__init__(message)


def _text(value, label, maximum, allow_empty=False):
    if not isinstance(value, str):
        raise VisualMemoryError('visual_invalid', f'{label} must be text.')
    value = unicodedata.normalize('NFC', value).strip()
    if (not allow_empty and not value) or len(value.encode('utf-8')) > maximum:
        raise VisualMemoryError('visual_invalid', f'{label} is empty or exceeds its size limit.')
    if any(ord(char) < 32 and char not in '\n\t\r' for char in value):
        raise VisualMemoryError('visual_invalid', f'{label} contains unsupported control characters.')
    return value


def canonical_visual(description, objects):
    description = _text(description, 'Scene description', MAX_DESCRIPTION)
    if not isinstance(objects, list) or len(objects) > MAX_OBJECTS:
        raise VisualMemoryError('visual_invalid', 'Visual observations must contain at most 20 objects.')
    cleaned, seen = [], set()
    for item in objects:
        if not isinstance(item, dict) or set(item) != {'object', 'location', 'evidence'}:
            raise VisualMemoryError('visual_invalid', 'Each visual object needs object, location, and evidence fields.')
        fact = {key: _text(item[key], key, MAX_FACT_FIELD, allow_empty=(key == 'location')) for key in ('object', 'location', 'evidence')}
        key = tuple(unicodedata.normalize('NFKC', fact[name]).casefold() for name in ('object', 'location'))
        if key not in seen:
            seen.add(key)
            cleaned.append(fact)
    encoded = json.dumps({'description': description, 'objects': cleaned}, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return description, cleaned, hashlib.sha256(encoded.encode('utf-8')).hexdigest()


def semantic_observation_text(row):
    """Stable text used only for local embeddings; no query is retained."""
    parts = []
    for key in ('raw_ocr_text', 'scene_description'):
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            parts.append(value if key == 'raw_ocr_text' else value.strip())
    objects = row.get('visual_objects') or []
    if isinstance(objects, str):
        try:
            objects = json.loads(objects)
        except (ValueError, TypeError):
            objects = []
    if isinstance(objects, list):
        for item in objects:
            if isinstance(item, dict):
                phrase = ' '.join(item.get(key, '').strip() for key in ('object', 'location', 'evidence') if isinstance(item.get(key), str) and item[key].strip())
                if phrase:
                    parts.append(phrase)
    return '\n'.join(parts)

