"""Anger in text, measured SENTENCE BY SENTENCE (0-10 per sentence).

The meter splits a turn into sentences and measures every sentence on its own. The anger of a turn is the anger of
its angriest sentence. It measures the teacher's sentences (layer 3) and checks every generated parent sentence
(step 3 of the generator).

Backends:
- LexiconAngerMeter (default, offline): anger lexicon + cues of anger in writing (exclamations, capitals,
  accusations, threats, demands, rhetorical questions) minus politeness markers. The weights are set by hand;
  data/calibrate_meter.py chooses the sentence scale with cross-validation on our vanilla -> harsh pairs.
- TrainedAngerMeter: a sentence classifier trained on GoEmotions (data/train_sentence_anger.py), mixed with the
  lexicon score.
- LLMAngerMeter: asks a language model to rate every sentence and falls back to the lexicon.
Only anger is measured.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import CONTENT_DIR, Settings
from .levels import level_for
from .llm import BaseLLM, parse_json
from .textutil import normalize, sentences

LEXICON_PATH = CONTENT_DIR / "lexicon" / "anger_seed_lexicon.tsv"
SENTENCE_SCALE = 2.25  # sentence score = 10 * (1 - exp(-raw / SENTENCE_SCALE)); chosen by data/calibrate_meter.py

# Emotion words: when they describe the OTHER person ("you must be angry") they are a reflection, not anger.
EMOTION_LABELS = {"angry", "upset", "frustrated", "annoyed", "mad", "furious", "irritated", "disappointed",
                  "worried", "unhappy", "frustrating", "upsetting", "livid", "outraged", "disappointing"}
FIRST_PERSON = {"i", "im", "me", "we", "ive", "my", "id", "ill"}
# Paraphrases and reflections ("so you feel the grade is unfair") repeat the other person's words; the part of the
# clause after such a frame is not counted as the speaker's anger. The scope ends at "but" / "however".
REFLECTION_FRAME = re.compile(
    r"\b(you (feel|felt|think|thought|believe|mean|said|say|are saying|were saying|must be|must feel|might be|"
    r"seem)|youre (saying|feeling)|sounds like|it sounds|it seems|i can (hear|see|imagine)|i hear|i see that|"
    r"i understand (that|why|how|you)|if i understand|in other words|what (i am|im) hearing)\b")
CLAUSE_SPLIT = re.compile(r"([.!?;]|\bbut\b|\bhowever\b)")
SECOND_PERSON = {"you", "youre", "your", "youve", "must", "sounds", "sound", "seem", "seems", "hear", "imagine"}

CUES = {
    "accusation": [r"\byou (never|always)\b", r"\byour (fault|job|responsibility)\b", r"\bwhat kind of\b",
                   r"\bhow (could|can|dare) you\b", r"\byou people\b", r"\bblame\b", r"\bthat is your job\b",
                   r"\byou kept\b", r"\bnobody (seems to|ever) care"],
    "threat": [r"\bprincipal\b", r"\blawyer\b", r"\breport (you|this)\b", r"\bministry\b", r"\binspector\b",
               r"\bor else\b", r"\bthis call is over\b", r"\byou will hear from\b", r"\bi mean it\b"],
    "demand": [r"\bi demand\b", r"\bright now\b", r"\bimmediately\b", r"\bi want (answers|a solution|an answer)\b",
               r"\banswer (me|my question)\b", r"\bexplain (it|this) to me\b", r"\byou need to\b", r"\btoday\b",
               r"\bfix this\b", r"\bnot next month\b", r"\bi expect\b"],
    "rhetorical": [r"\bdo you even\b", r"\bare you even\b", r"\bare you (kidding|serious)\b", r"\bhow is that\b",
                   r"\bwhat on earth\b", r"\bwhat is going on\b", r"\byou think\b[^.!]*\?", r"\bwhy (on earth|would)\b",
                   r"\bwhat kind of\b[^.!]*\?", r"\bthe day before\?"],
    "dismissal": [r"\bwaste of (my )?time\b", r"\bdont insult\b", r"\bbrush me off\b", r"\bstop (hiding|dodging)\b",
                  r"\bdont (you dare|try|change the subject|think)\b", r"\bi am done\b", r"\bim done\b",
                  r"\benough\b", r"\bnot enough\b", r"\bi have had enough\b"],
    "dissatisfaction": [r"\bfrankly\b", r"\bexpected better\b", r"\b(does not|doesnt) (add up|really help)\b",
                        r"\bleast you can do\b", r"\bnot how it should (work|be)\b", r"\bhope this is the last time\b",
                        r"\bi mean that\b", r"\bnot happy\b", r"\bstill (dont|do not) have an answer\b",
                        r"\bi need to (see|hear)\b", r"\breally bothers me\b", r"\bi will say it again\b",
                        r"\bsomething (is wrong|does not add up|doesnt add up)\b", r"\bi expected a call\b",
                        r"\bkeep your word\b", r"\bhold you to that\b", r"\bnot okay\b", r"\bnot over\b"],
    "opener": [r"^(listen|look|seriously|enough|no|stop right there|well)\b[,.!?]"],
    "imperative": [r"(^|[.!?] )(explain|fix|answer|stop|tell|give|show|listen) (me|this|it|my|to|the)\b"],
}
POLITENESS = [r"\bplease\b", r"\bthank you\b", r"\bthanks\b", r"\bi understand\b", r"\bi appreciate\b",
              r"\bcould you\b", r"\bwould you\b", r"\bwould it be possible\b", r"\bsorry\b",
              r"\bif you have a moment\b",
              r"\bi would like\b", r"\bthat sounds fair\b", r"\btogether\b", r"\bi wish\b", r"\bmay need\b",
              r"\bi am not sure\b", r"\ba bit\b"]
CAPS = {"lexicon": 3.0, "exclamation": 3, "caps": 2, "politeness": 3, "profanity": 1, "opener": 1}

WEIGHTS = {"lexicon": 2.2, "exclamation": 0.7, "caps": 1.4, "accusation": 1.4, "threat": 1.2,
           "demand": 0.9, "rhetorical": 1.4, "dismissal": 1.1, "dissatisfaction": 1.3, "opener": 1.0,
           "imperative": 0.9, "profanity": 3.0, "politeness": -0.9}
FEATURES = list(WEIGHTS)


@dataclass
class SentenceReading:
    text: str
    score: float
    level: int


@dataclass
class AngerReading:
    """Anger of a turn = anger of its angriest sentence; `sentences` keeps the reading of every sentence."""

    score: float
    level: int
    sentences: list[SentenceReading] = field(default_factory=list)
    features: dict = field(default_factory=dict)
    source: str = "lexicon"

    def sentence_dicts(self) -> list[dict]:
        return [{"text": s.text, "score": s.score, "level": s.level} for s in self.sentences]


def split_sentences(text: str) -> list[str]:
    return sentences(text) or ([text.strip()] if text and text.strip() else [])


def to_score(raw: float, scale: float = SENTENCE_SCALE) -> float:
    return round(10 * (1 - math.exp(-max(raw, 0.0) / scale)), 2)


def combine(readings: list[SentenceReading], source: str, features: dict | None = None) -> AngerReading:
    if not readings:
        return AngerReading(score=0.0, level=1, sentences=[], features=features or {}, source=source)
    top = max(readings, key=lambda r: r.score)
    return AngerReading(score=top.score, level=top.level, sentences=readings, features=features or {},
                        source=source)


def load_lexicon(path: str | Path = LEXICON_PATH) -> dict[str, float]:
    lexicon: dict[str, float] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            try:
                lexicon[normalize(parts[0])] = float(parts[1])
            except ValueError:
                continue
    return lexicon


class LexiconAngerMeter:
    name = "lexicon"

    def __init__(self, lexicon: dict[str, float] | None = None, scale: float = SENTENCE_SCALE):
        self.lexicon = dict(lexicon or load_lexicon())
        self.scale = scale
        self.phrase_patterns = [
            (re.compile(r"\b" + r"\s+".join(map(re.escape, p.split())) + r"\b"), p)
            for p in sorted((p for p in self.lexicon if " " in p), key=len, reverse=True)
        ]
        self.words = {w: v for w, v in self.lexicon.items() if " " not in w}
        self._cues = {k: [re.compile(p) for p in v] for k, v in CUES.items()}
        self._polite = [re.compile(p) for p in POLITENESS]
        try:
            from better_profanity import profanity  # optional
            profanity.load_censor_words()
            self._profanity = profanity
        except Exception:
            self._profanity = None

    @staticmethod
    def _is_reflection(words: list[str], i: int) -> bool:
        """'you must be angry' / 'how frustrated you are' describe the listener, not the speaker."""
        for w in reversed(words[max(0, i - 4):i]):
            if w in FIRST_PERSON:
                return False
            if w in SECOND_PERSON:
                return True
        following = words[i + 1:i + 3]
        return bool(following) and following[0] in {"you", "youre", "for"}

    def lexicon_score(self, norm: str) -> tuple[float, list[str]]:
        hits, total, text = [], 0.0, f" {norm} "
        for pattern, phrase in self.phrase_patterns:
            if pattern.search(text):
                total += self.lexicon[phrase]
                hits.append(phrase)
                text = pattern.sub(" ", text)
        words = re.findall(r"[a-z]+", text)
        for i, word in enumerate(words):
            value = self.words.get(word)
            if not value:
                continue
            if word in EMOTION_LABELS and self._is_reflection(words, i):
                continue
            if i > 0 and words[i - 1] in {"not", "no", "never", "dont"} and word in EMOTION_LABELS:
                continue
            total += value
            hits.append(word)
        return total, hits

    @staticmethod
    def strip_reflections(norm: str) -> str:
        parts = CLAUSE_SPLIT.split(norm)
        kept = []
        for part in parts:
            match = REFLECTION_FRAME.search(part)
            kept.append(part[:match.end()] if match else part)
        return "".join(kept)

    def features(self, sentence: str) -> dict:
        """Cues of anger in one sentence (a longer text is treated as one sentence)."""
        sentence = sentence or ""
        norm = self.strip_reflections(normalize(sentence))
        lex, hits = self.lexicon_score(norm)
        caps = [w for w in re.findall(r"\b[A-Z]{3,}\b", sentence) if w not in {"OK", "TV", "AI"}]
        feats = {"lexicon": lex, "lexicon_hits": hits, "exclamation": sentence.count("!"), "caps": len(caps),
                 "politeness": sum(1 for rx in self._polite if rx.search(norm)), "profanity": 0}
        for cue, patterns in self._cues.items():
            feats[cue] = sum(1 for rx in patterns if rx.search(norm))
        if self._profanity is not None and self._profanity.contains_profanity(sentence):
            feats["profanity"] = 1
        for key in FEATURES:
            feats[key] = min(feats.get(key, 0), CAPS.get(key, 2))
        return feats

    @staticmethod
    def raw_score(feats: dict) -> float:
        return max(sum(WEIGHTS[k] * feats.get(k, 0) for k in FEATURES), 0.0)

    def sentence_score(self, sentence: str) -> float:
        return to_score(self.raw_score(self.features(sentence)), self.scale)

    def measure(self, text: str) -> AngerReading:
        readings, top_feats = [], {}
        for s in split_sentences(text):
            feats = self.features(s)
            score = to_score(self.raw_score(feats), self.scale)
            readings.append(SentenceReading(s, score, level_for(score)))
            if not top_feats or score > top_feats["score"]:
                top_feats = dict(feats, score=score)
        return combine(readings, self.name, top_feats)


class TrainedAngerMeter:
    """Sentence classifier trained on GoEmotions (none / annoyance / anger), mixed with the lexicon score.

    The classifier gives P(annoyance) and P(anger) for every sentence; its anger score is
    10 * (0.5 * P(annoyance) + P(anger)). The final sentence score is the mean of that and the lexicon score."""

    name = "trained"

    def __init__(self, model_path: str | Path, lexicon_meter: LexiconAngerMeter | None = None, weight: float = 0.5):
        import joblib

        bundle = joblib.load(model_path)
        self.model, self.classes = bundle["model"], list(bundle["classes"])
        self.lexicon = lexicon_meter or LexiconAngerMeter()
        self.weight = weight

    def model_scores(self, texts: list[str]) -> list[float]:
        probs = self.model.predict_proba(texts)
        mild, strong = self.classes.index("annoyance"), self.classes.index("anger")
        return [10 * (0.5 * p[mild] + p[strong]) for p in probs]

    def measure(self, text: str) -> AngerReading:
        parts = split_sentences(text)
        if not parts:
            return combine([], self.name)
        model = self.model_scores(parts)
        readings = []
        for s, m in zip(parts, model):
            score = round((1 - self.weight) * self.lexicon.sentence_score(s) + self.weight * m, 2)
            readings.append(SentenceReading(s, score, level_for(score)))
        return combine(readings, self.name)


class LLMAngerMeter:
    name = "llm"
    system = ("Rate how ANGRY the speaker sounds in each numbered sentence, from 0 (calm, polite) to 10 (furious, "
              "about to hang up). Reply with a JSON list of numbers, one per sentence, nothing else.")

    def __init__(self, llm: BaseLLM, fallback: LexiconAngerMeter | None = None):
        self.llm, self.fallback = llm, fallback or LexiconAngerMeter()

    def measure(self, text: str) -> AngerReading:
        parts = split_sentences(text)
        if not parts:
            return combine([], self.name)
        numbered = "\n".join(f"{i}. {s}" for i, s in enumerate(parts, 1))
        try:
            values = parse_json(self.llm.complete(self.system, [{"role": "user", "content": numbered}],
                                                  max_tokens=60, temperature=0.0))
            if not isinstance(values, list) or len(values) != len(parts):
                raise ValueError("wrong number of ratings")
            readings = []
            for s, v in zip(parts, values):
                score = round(max(0.0, min(10.0, float(v))), 2)
                readings.append(SentenceReading(s, score, level_for(score)))
            return combine(readings, self.name)
        except Exception:
            return self.fallback.measure(text)


def get_meter(settings: Settings, llm: BaseLLM | None = None):
    backend = settings.meter_backend.lower()
    base = LexiconAngerMeter()
    if backend == "trained" and Path(settings.sentence_model_path).exists():
        try:
            return TrainedAngerMeter(settings.sentence_model_path, base)
        except Exception:
            return base
    if backend == "llm" and llm is not None:
        return LLMAngerMeter(llm, base)
    return base
