import re

# Arabic script Unicode blocks: Arabic, Arabic Supplement, Arabic Extended-A,
# Arabic Presentation Forms-A/B (the latter two show up when text is
# extracted from PDFs using certain Arabic font encodings).
_ARABIC_RE = re.compile(
    "[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿]"
)


def detect_language(text: str) -> str:
    """Cheap script-based detector: 'ar' if the text is majority Arabic-script
    characters, 'en' otherwise (default for Latin script and everything else).

    This is a heuristic, not a language-ID model — it doesn't distinguish
    Arabic from Persian/Urdu script, and it won't catch Franco-Arabic
    (Arabic typed in Latin letters, e.g. "leh mesh shaghala"). Good enough
    to steer which language Claude replies in; swap for langdetect or
    fasttext if you start seeing those edge cases in practice.
    """
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return "en"
    arabic_count = sum(1 for c in letters if _ARABIC_RE.match(c))
    return "ar" if arabic_count / len(letters) > 0.5 else "en"


LANGUAGE_NAMES = {"ar": "Arabic", "en": "English"}
