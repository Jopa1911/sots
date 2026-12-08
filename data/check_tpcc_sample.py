"""Checks on the English translations of TPCC sentences (content/tpcc/translated_sample.yaml).

1. Teacher techniques: does the per-sentence recogniser of src/teacher_skills.py find the technique that the TPCC
   annotators marked (Verbalizing, Paraphrasing, Structuring, none)? Rules only, so the result does not depend on
   trained models or a language model. Some patterns were added after looking at the misses in conversations with
   odd ids only; conversations with even ids are the held-out half (before the new patterns: 42% correct).
   TPCC also counts short attention signals ("Mhm.", "Okay.") as Verbalizing; our evaluator does not count them
   as a technique, so the main score treats them as "none" and the strict TPCC score is reported too.
2. The parent's anger by phase: the anger meter (per sentence) on parent sentences from all five phases.

    python data/check_tpcc_sample.py          # rules (the numbers in DNEVNIK.md)
    python data/check_tpcc_sample.py --llm    # the language model from .env labels the teacher sentences

Output: content/tpcc/sample_check.json (with --llm: sample_check_llm.json).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.anger_meter import LexiconAngerMeter  # noqa: E402
from src.classifier import LLMClassifier, RuleClassifier  # noqa: E402
from src.config import Settings  # noqa: E402
from src.llm import get_llm  # noqa: E402
from src.teacher_skills import PHASES, TeacherSkills  # noqa: E402
from src.textutil import utf8_console  # noqa: E402

SAMPLE_PATH = ROOT / "content" / "tpcc" / "translated_sample.yaml"
OUT_PATH = ROOT / "content" / "tpcc" / "sample_check.json"
CLASSES = ["Verbalizing", "Paraphrasing", "Structuring", "none"]


def load() -> list[dict]:
    return yaml.safe_load(SAMPLE_PATH.read_text(encoding="utf-8"))["sentences"]


def scores(gold: list[str], pred: list[str]) -> dict:
    per_class = {}
    for c in CLASSES:
        tp = sum(g == c and p == c for g, p in zip(gold, pred))
        fp = sum(g != c and p == c for g, p in zip(gold, pred))
        fn = sum(g == c and p != c for g, p in zip(gold, pred))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[c] = {"precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3),
                        "n": sum(g == c for g in gold)}
    return {"accuracy": round(sum(g == p for g, p in zip(gold, pred)) / len(gold), 3),
            "macro_f1": round(statistics.mean(v["f1"] for v in per_class.values()), 3),
            "per_class": per_class,
            "confusion": {g: dict(Counter(p for gg, p in zip(gold, pred) if gg == g)) for g in CLASSES}}


def techniques(items: list[dict], meter: LexiconAngerMeter, classifier=None) -> dict:
    skills = TeacherSkills(classifier or RuleClassifier())
    teacher = [s for s in items if s["speaker"] == "teacher"]
    pred = [next((t for t in (skills.sentence(r).technique for r in meter.measure(s["en"]).sentences) if t), "none")
            for s in teacher]
    strict = [s["technique"] for s in teacher]
    ours = ["none" if s.get("subtype") == "Undefined attention reaction" else s["technique"] for s in teacher]
    by_subtype = {}
    for sub in ["Statement", "Clarifying question", "Further question", "Undefined attention reaction"]:
        idx = [i for i, s in enumerate(teacher) if s.get("subtype") == sub]
        by_subtype[sub] = {"n": len(idx), "found_as_verbalizing": sum(pred[i] == "Verbalizing" for i in idx)}
    test = [i for i, s in enumerate(teacher) if int(s["id"].split("-")[0]) % 2 == 0]
    return {"sentences": len(teacher), "main": scores(ours, pred), "strict_tpcc": scores(strict, pred),
            "held_out": {"note": "conversations with even ids; new patterns were written only from the odd ones",
                         **scores([ours[i] for i in test], [pred[i] for i in test])},
            "verbalizing_by_subtype": by_subtype,
            "misses": [{"id": s["id"], "gold": g, "predicted": p, "en": s["en"]}
                       for s, g, p in zip(teacher, ours, pred) if g != p]}


def parent_anger(items: list[dict], meter: LexiconAngerMeter) -> dict:
    out = {}
    for phase in PHASES:
        readings = [meter.measure(s["en"]) for s in items if s["speaker"] == "parent" and s["phase"] == phase]
        out[phase] = {"sentences": len(readings), "mean_anger": round(statistics.mean(r.score for r in readings), 2),
                      "max_anger": round(max(r.score for r in readings), 2),
                      "levels": dict(sorted(Counter(r.level for r in readings).items()))}
    return out


def main() -> None:
    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--llm", action="store_true", help="rečenice nastavnika označava jezički model iz .env")
    args = parser.parse_args()
    classifier, out_path = None, OUT_PATH
    if args.llm:
        llm = get_llm(Settings.from_env())
        if llm is None:
            sys.exit("Nema jezičkog modela: podesite LLM_PROVIDER, LLM_MODEL i LLM_API_KEY u .env")
        classifier, out_path = LLMClassifier(llm, RuleClassifier()), OUT_PATH.with_name("sample_check_llm.json")
    items = load()
    meter = LexiconAngerMeter()
    report = {"source": "TPCC (Hallmen et al., 2026), sample translated into English",
              "classifier": "language model" if args.llm else "rules",
              "techniques": techniques(items, meter, classifier), "parent_anger_by_phase": parent_anger(items, meter)}
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    t = report["techniques"]
    held = t["held_out"]
    print(f"Izdvojena polovina ({sum(v['n'] for v in held['per_class'].values())} rečenica): "
          f"tačnost {held['accuracy']:.0%}, makro-F1 {held['macro_f1']:.2f}")
    print(f"Tehnike nastavnika ({t['sentences']} rečenica): tačnost {t['main']['accuracy']:.0%}, "
          f"makro-F1 {t['main']['macro_f1']:.2f} (strogo po TPCC: {t['strict_tpcc']['accuracy']:.0%}, "
          f"{t['strict_tpcc']['macro_f1']:.2f})")
    for c, v in t["main"]["per_class"].items():
        print(f"  {c:13s} P {v['precision']:.2f}  R {v['recall']:.2f}  F1 {v['f1']:.2f}  n={v['n']}")
    for sub, v in t["verbalizing_by_subtype"].items():
        print(f"  Verbalizing / {sub}: {v['found_as_verbalizing']}/{v['n']}")
    print("Ljutnja roditelja po fazama (merač po rečenici):")
    for phase, v in report["parent_anger_by_phase"].items():
        print(f"  {phase:16s} prosek {v['mean_anger']:.2f}  najviše {v['max_anger']:.2f}  nivoi {v['levels']}")
    print(f"Upisano: {out_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
