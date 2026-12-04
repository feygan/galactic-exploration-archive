"""Turn a scoped report's reconstruction into a bounded illustration brief."""

from collections.abc import Mapping
import re

from report_fiction import RECONSTRUCTION_TITLE


def scene_paragraphs(document):
    if not isinstance(document, Mapping) or not isinstance(document.get("sections"), list):
        return []
    candidates = [item for item in document["sections"]
                  if isinstance(item, Mapping) and item.get("kind") == "fiction"]
    part = next((item for item in candidates if item.get("title") == RECONSTRUCTION_TITLE),
                candidates[0] if candidates else {})
    lines = part.get("paragraphs")
    if not isinstance(lines, list):
        return []
    paragraphs = [re.sub(r"\s+", " ", line.replace("\0", "")).strip() for line in lines if isinstance(line, str)]
    return [line for line in paragraphs if line]


def scene_direction(document, *, limit=760, staging=""):
    paragraphs = scene_paragraphs(document)
    if not paragraphs or limit <= 0:
        return ""
    if sum(map(len, paragraphs)) + len(paragraphs) - 1 <= limit:
        excerpt = " ".join(paragraphs)
    elif limit < 180:
        excerpt = shortened(paragraphs[len(paragraphs) // 2], limit)
    else:
        # Keep the set-up, the choice and its effect in the brief when the whole scene will not fit.
        beats = [paragraphs[0], paragraphs[len(paragraphs) // 2], paragraphs[-1]] if len(paragraphs) > 2 else paragraphs
        allowance = max(1, (limit - len(beats) + 1) // len(beats))
        excerpt = " ".join(shortened(beat, allowance) for beat in beats)
    return " ".join(filter(None, (
        "Illustrate one visible turning point in the report’s subject. Show the person or place affected "
        "during the change or its immediate effect. Use the excerpt as fictional staging "
        "and preserve the recorded date, outcome and physical conditions.",
        staging,
        "Fictional scene: " + excerpt,
    )))


def shortened(value, limit):
    if len(value) <= limit:
        return value
    words = value[:max(1, limit - 1)].rsplit(" ", 1)
    return words[0] + "…"


def append_scene(prompt, document, *, staging="", maximum=3900):
    direction = scene_direction(document, limit=min(760, maximum - len(prompt) - len(staging) - 300), staging=staging)
    return prompt + "\n\n" + direction if direction and len(prompt) + len(direction) + 2 <= maximum else prompt
