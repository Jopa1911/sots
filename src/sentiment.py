"""Sentiment of a sentence for step 3 of the generator (VADER; Hutto and Gilbert, 2014).

VADER gives every text a compound sentiment from -1 (negative) to +1 (positive). The generator records it for every
candidate; with SENTIMENT_CHECK=true it also rejects a harsh rewrite that sounds more positive than the vanilla
sentence. The check is off by default: sentiment is not anger, and VADER reads phrases of an angry parent such as
"Do you even care about your students?" or "I expected better" as positive (DNEVNIK.md, section 9).
Without the vaderSentiment package the sentiment is not recorded.
"""

from __future__ import annotations

TOLERANCE = 0.05


class SentimentCheck:
    def __init__(self):
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

            self._analyzer = SentimentIntensityAnalyzer()
        except Exception:
            self._analyzer = None

    @property
    def available(self) -> bool:
        return self._analyzer is not None

    def compound(self, text: str) -> float | None:
        if self._analyzer is None:
            return None
        return round(self._analyzer.polarity_scores(text or "")["compound"], 3)

    @staticmethod
    def direction_ok(harsh: float | None, vanilla: float | None) -> bool:
        if harsh is None or vanilla is None:
            return True
        return harsh <= vanilla + TOLERANCE
