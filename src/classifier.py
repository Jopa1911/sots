"""Recognising the teacher's strategies in a turn (several labels per turn are possible).

Backends:
- RuleClassifier: weighted regular expressions (content/classifier_patterns.yaml). Offline, always available.
- MLClassifier: TF-IDF + logistic regression trained on ESConv (data/train_strategy_classifier.py), S1-S8 only.
- LLMClassifier: one call per teacher turn labels every sentence (strategies, TPCC technique) and says which
  complaints the teacher acknowledged or answered with a proposal; escalating behaviours (A1-A3) found by the
  rules are always kept. Few-shot examples come from ESConv, our school sentences and the English TPCC sample.
- HybridClassifier: rules first; the ESConv model decides when the rules find no strategy.
"auto" = the language model when one is configured (.env), otherwise rules + the ESConv model.
"""

from __future__ import annotations

import re
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .config import CONTENT_DIR, Settings
from .llm import BaseLLM, parse_json
from .strategies import ESCALATING, SUPPORT, load_cards
from .textutil import normalize, sentences

TECHNIQUES = ["Verbalizing", "Paraphrasing", "Structuring"]
TPCC_SAMPLE_PATH = CONTENT_DIR / "tpcc" / "translated_sample.yaml"

PATTERNS_PATH = CONTENT_DIR / "classifier_patterns.yaml"
SUPPORT_THRESHOLD = 2.0
# "How about...?" is a suggestion phrased as a question: it counts as S6, not as S1.
SUGGESTION_QUESTION = re.compile(r"^(how about|what if|shall we|could we|can we|why dont we|would you like|"
                                 r"would it help if|what do you think about|do you want to)\b")


@dataclass
class Classification:
    labels: list[str]
    primary: str
    scores: dict[str, float] = field(default_factory=dict)
    source: str = "rules"
    technique: str = ""                                       # TPCC technique (language model only)
    complaints: dict[str, str] = field(default_factory=dict)  # complaint id -> "acknowledged" | "proposal"

    @property
    def escalating(self) -> bool:
        return any(label in ESCALATING for label in self.labels)


class RuleClassifier:
    name = "rules"

    def __init__(self, path: str | Path | None = None):
        data = yaml.safe_load(Path(path or PATTERNS_PATH).read_text(encoding="utf-8"))
        self.anti_threshold = float(data.get("anti_threshold", 2.5))
        self.priority = list(data.get("priority", SUPPORT))
        self.patterns = {
            label: [(re.compile(p), float(w)) for p, w in pats]
            for label, pats in data["patterns"].items()
        }

    def sentence_scores(self, sentence: str) -> dict[str, float]:
        norm = normalize(sentence)
        scores = {label: sum(w for rx, w in pats if rx.search(norm)) for label, pats in self.patterns.items()}
        if SUGGESTION_QUESTION.search(norm) and scores.get("S6", 0) > 0:
            scores["S6"] = max(scores["S6"], SUPPORT_THRESHOLD)
            scores["S1"] = 0.0
        return scores

    def scores(self, text: str) -> dict[str, float]:
        """Maximum score of each label over the sentences of the turn."""
        total = {label: 0.0 for label in self.patterns}
        for sentence in sentences(text) or [text]:
            for label, score in self.sentence_scores(sentence).items():
                total[label] = max(total[label], score)
        return total

    def classify(self, text: str) -> Classification:
        scores = self.scores(text)
        anti = [a for a in ESCALATING if scores.get(a, 0) >= self.anti_threshold]
        support = [s for s in self.priority if s != "S8" and scores.get(s, 0) >= SUPPORT_THRESHOLD]
        if not anti and not support and scores.get("S8", 0) > 0:
            support = ["S8"]
        labels = anti + support or ["S8"]
        return Classification(labels=labels, primary=labels[0], scores=scores, source=self.name)


class MLClassifier:
    """Wraps the model saved by data/train_strategy_classifier.py (a dict with a sklearn pipeline)."""

    name = "esconv-ml"

    def __init__(self, path: str | Path):
        import joblib  # optional dependency, imported only when the model is used

        bundle = joblib.load(path)
        self.pipeline = bundle["pipeline"]
        self.labels = list(bundle["labels"])
        self.metrics = bundle.get("metrics", {})

    def proba(self, text: str) -> dict[str, float]:
        probs = self.pipeline.predict_proba([text])[0]
        classes = list(self.pipeline.classes_)
        return {str(c): float(p) for c, p in zip(classes, probs)}

    def classify(self, text: str) -> Classification:
        probs = self.proba(text)
        best = max(probs, key=probs.get)
        return Classification(labels=[best], primary=best, scores=probs, source=self.name)


class HybridClassifier:
    """Rules for escalating behaviours and clear strategies; the ESConv model when the rules are unsure."""

    name = "rules+ml"

    def __init__(self, rules: RuleClassifier, ml: MLClassifier | None = None, min_prob: float = 0.5):
        self.rules, self.ml, self.min_prob = rules, ml, min_prob

    def classify(self, text: str) -> Classification:
        result = self.rules.classify(text)
        if self.ml is None or result.labels != ["S8"] or len(text.split()) < 4:
            return result
        probs = self.ml.proba(text)
        best = max(probs, key=probs.get)
        if best != "S8" and probs[best] >= self.min_prob:
            scores = dict(result.scores)
            scores[f"ml:{best}"] = probs[best]
            return Classification(labels=[best], primary=best, scores=scores, source=self.name)
        return result


LLM_SYSTEM = """You analyse what a TEACHER says to an angry PARENT on the phone, sentence by sentence.
For every numbered sentence give "labels": every label that applies (S8 when nothing else applies), and
"technique": "Verbalizing" (naming or asking about the parent's feelings), "Paraphrasing" (the parent's point in
other words), "Structuring" (framing, ordering or summing up the conversation) or "".
Labels:
{definitions}
Examples:
{examples}
For the whole turn give "complaints": for each complaint of the parent that the teacher deals with, "acknowledged"
(the teacher shows they understood it) or "proposal" (a concrete proposal that solves it).
Complaints: {complaints}
Reply with JSON only, for example:
{{"sentences": [{{"n": 1, "labels": ["S3"], "technique": "Verbalizing"}},
               {{"n": 2, "labels": ["S6"], "technique": ""}}],
 "complaints": {{"unfair_grade": "acknowledged"}}}}"""


def _examples(cards) -> str:
    """ESConv and school examples per label, plus English TPCC examples per technique."""
    lines = []
    for sid in SUPPORT + ESCALATING:
        card = cards[sid]
        if card.school_example:
            lines.append(f'"{card.school_example}" -> {sid}')
        if card.esconv_example.get("text"):
            lines.append(f'"{card.esconv_example["text"]}" -> {sid}')
    if TPCC_SAMPLE_PATH.exists():
        sample = yaml.safe_load(TPCC_SAMPLE_PATH.read_text(encoding="utf-8"))["sentences"]
        for tech in TECHNIQUES:
            picked = [x["en"] for x in sample if x.get("technique") == tech and x.get("subtype", "Statement")
                      == "Statement" and len(x["en"].split()) >= 5][:2]
            lines += [f'"{text}" -> technique {tech}' for text in picked]
    return "\n".join(lines)


class LLMClassifier:
    """Labels every sentence of a teacher turn with one model call; falls back to the offline classifier."""

    name = "llm"

    def __init__(self, llm: BaseLLM, rules: RuleClassifier, fallback=None):
        self.llm, self.rules = llm, rules
        self.fallback = fallback or rules
        self.complaints: list[tuple[str, str]] = []
        cards = load_cards()
        self.definitions = "\n".join(f"{sid}: {cards[sid].name} - {cards[sid].definition}"
                                      for sid in SUPPORT + ESCALATING)
        self.examples = _examples(cards)
        self._cache: OrderedDict[str, Classification] = OrderedDict()

    def set_complaints(self, complaints) -> None:
        self.complaints = [(c.id, c.text) for c in complaints]

    def _order(self, labels) -> list[str]:
        ordered = [x for x in ESCALATING if x in labels] + [x for x in self.rules.priority if x in labels]
        ordered = list(dict.fromkeys(ordered))
        return [x for x in ordered if x != "S8"] or ["S8"]

    def _remember(self, text: str, result: Classification) -> Classification:
        self._cache[text] = result
        while len(self._cache) > 64:
            self._cache.popitem(last=False)
        return result

    def analyse(self, text: str) -> list[Classification]:
        """One call: a Classification for every sentence; the turn result is cached under the whole text."""
        parts = sentences(text) or [text]
        system = LLM_SYSTEM.format(definitions=self.definitions, examples=self.examples,
                                   complaints="; ".join(f"{cid}: {ctext}" for cid, ctext in self.complaints) or "-")
        numbered = "\n".join(f"{i}. {p}" for i, p in enumerate(parts, 1))
        reply = parse_json(self.llm.complete(system, [{"role": "user", "content": f"Teacher:\n{numbered}"}],
                                             max_tokens=60 + 40 * len(parts), temperature=0.0))
        by_n = {int(x.get("n", i + 1)): x for i, x in enumerate(reply.get("sentences", [])) if isinstance(x, dict)}
        mentions = {str(k): str(v) for k, v in (reply.get("complaints") or {}).items()
                    if str(v) in {"acknowledged", "proposal"} and str(k) in {c for c, _ in self.complaints}}
        results = []
        for i, part in enumerate(parts, 1):
            item = by_n.get(i, {})
            labels = [str(x).upper() for x in item.get("labels", []) if str(x).upper() in SUPPORT + ESCALATING]
            labels += [a for a in self.rules.classify(part).labels if a in ESCALATING]   # the rules keep A1-A3
            labels = self._order(labels or ["S8"])
            technique = str(item.get("technique") or "")
            results.append(self._remember(part, Classification(
                labels=labels, primary=labels[0], source=self.name,
                technique=technique if technique in TECHNIQUES else "")))
        turn_labels = self._order([x for r in results for x in r.labels])
        self._remember(text, Classification(labels=turn_labels, primary=turn_labels[0], source=self.name,
                                            complaints=mentions))
        return results

    def classify(self, text: str) -> Classification:
        if text in self._cache:
            return self._cache[text]
        try:
            self.analyse(text)
        except Exception:
            return self.fallback.classify(text)
        return self._cache[text]


def get_classifier(settings: Settings, llm: BaseLLM | None = None):
    rules = RuleClassifier()
    backend = settings.classifier_backend.lower()
    model_path = Path(settings.classifier_model_path)
    if backend == "rules":
        return rules
    offline = rules
    if backend in {"ml", "auto", "llm"} and model_path.exists():
        try:
            ml = MLClassifier(model_path)
        except Exception:
            ml = None
        if ml is not None:
            if backend == "ml":
                return ml
            offline = HybridClassifier(rules, ml)
    if backend in {"llm", "auto"} and llm is not None:
        return LLMClassifier(llm, rules, fallback=offline)
    return offline
