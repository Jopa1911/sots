"""Phases and teacher techniques in real teacher-parent counselling talks (TPCC, Hallmen et al., LREC 2026).

TPCC has 59 simulated German teacher-parent counselling conversations, annotated SENTENCE BY SENTENCE with the
conversational phase (Beginning, Informational, Argumentative, Decision-Making, Concluding) and, for teacher
sentences, the communication technique (Verbalizing, Paraphrasing, Structuring). The language does not matter
for these counts: they show how such a talk usually flows and which techniques teachers use where. The evaluator
scores the teacher's flow by the same phases (src/teacher_skills.py).

    python data/analyze_tpcc.py              # downloads data/gold_standard.csv into data/raw/tpcc/
    python data/analyze_tpcc.py --csv PATH   # a local copy of gold_standard.csv

Output: content/tpcc/stats.json. The corpus is CC BY-NC-SA 4.0 and is not stored in this repository.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.textutil import utf8_console  # noqa: E402

URL = "https://raw.githubusercontent.com/saveli/tpcc/main/data/gold_standard.csv"
RAW_PATH = ROOT / "data" / "raw" / "tpcc" / "gold_standard.csv"
OUT_PATH = ROOT / "content" / "tpcc" / "stats.json"
PHASES = ["Beginning", "Informational", "Argumentative", "Decision-Making", "Concluding"]
SPEAKER = re.compile(r"^\s*(T|P)\s*(\(simul\.\))?\s*:")


def load(csv_path: Path | None) -> pd.DataFrame:
    path = csv_path or RAW_PATH
    if csv_path is None and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print("preuzimam gold_standard.csv ...")
        urllib.request.urlretrieve(URL, path)
    return pd.read_csv(path, dtype={"conversation_id": str})


def with_speakers(phases: pd.DataFrame) -> pd.DataFrame:
    """Only the first sentence of a turn carries 'T:' or 'P:'; the following sentences belong to the same speaker."""
    rows = []
    for _, conv in phases.sort_values(["conversation_id", "sentence_id"]).groupby("conversation_id"):
        speaker = None
        for _, r in conv.iterrows():
            m = SPEAKER.match(str(r["sentence"]))
            if m:
                speaker = "teacher" if m.group(1) == "T" else "parent"
            rows.append({**r.to_dict(), "speaker": speaker})
    return pd.DataFrame(rows)


def phase_stats(phases: pd.DataFrame) -> dict:
    per_conv, canonical, monotonic, first_pos = [], 0, 0, {p: [] for p in PHASES}
    transitions = Counter()
    for _, conv in phases.groupby("conversation_id"):
        labels = [x for x in conv.sort_values("sentence_id")["label"] if x in PHASES]
        if not labels:
            continue
        runs = [labels[0]] + [b for a, b in zip(labels, labels[1:]) if a != b]
        transitions.update(f"{a} -> {b}" for a, b in zip(runs, runs[1:]))
        firsts = {p: labels.index(p) for p in PHASES if p in labels}
        for p, i in firsts.items():
            first_pos[p].append(i / max(1, len(labels) - 1))
        order = [p for p in PHASES if p in firsts]
        canonical += [firsts[p] for p in order] == sorted(firsts[p] for p in order)
        index = [PHASES.index(x) for x in runs]
        monotonic += index == sorted(index)
        per_conv.append(len(labels))
    n = len(per_conv)
    share = phases["label"].value_counts(normalize=True)
    return {
        "conversations": n,
        "sentences": int(sum(per_conv)),
        "sentences_per_conversation": round(sum(per_conv) / n, 1),
        "share_of_sentences": {p: round(float(share.get(p, 0)), 3) for p in PHASES},
        "present_in_conversations": {p: round(len(first_pos[p]) / n, 3) for p in PHASES},
        "mean_first_position": {p: round(sum(v) / len(v), 3) for p, v in first_pos.items() if v},
        "first_occurrence_in_canonical_order": round(canonical / n, 3),
        "never_returns_to_an_earlier_phase": round(monotonic / n, 3),
        "top_transitions": dict(transitions.most_common(8)),
    }


def technique_stats(techniques: pd.DataFrame, phases: pd.DataFrame) -> dict:
    merged = techniques.merge(phases[["conversation_id", "sentence_id", "label"]],
                              on=["conversation_id", "sentence_id"], how="left", suffixes=("", "_phase"))
    teacher_sentences = int((phases["speaker"] == "teacher").sum())
    n_conv = phases["conversation_id"].nunique()
    by_phase = {}
    for tech, grp in merged.groupby("label"):
        counts = grp["label_phase"].value_counts(normalize=True)
        by_phase[tech] = {p: round(float(counts.get(p, 0)), 3) for p in PHASES}
    return {
        "counts": techniques["label"].value_counts().to_dict(),
        "sublabels": techniques["sublabel"].value_counts().to_dict(),
        "per_conversation": {k: round(v / n_conv, 1) for k, v in techniques["label"].value_counts().items()},
        "share_of_teacher_sentences": round(len(techniques) / max(1, teacher_sentences), 3),
        "phase_of_technique": by_phase,
    }


def main() -> None:
    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", type=Path, default=None, help="lokalna kopija gold_standard.csv")
    args = parser.parse_args()
    data = load(args.csv)
    phases = with_speakers(data[data["type"] == "Phase"])
    techniques = data[data["type"] == "Technique"]
    speakers = phases["speaker"].value_counts().to_dict()
    stats = {"source": "TPCC (Hallmen et al., LREC 2026), gold_standard.csv", "speakers": speakers,
             "phases": phase_stats(phases), "techniques": technique_stats(techniques, phases)}

    p, t = stats["phases"], stats["techniques"]
    print(f"{p['conversations']} razgovora, {p['sentences']} rečenica "
          f"({p['sentences_per_conversation']} po razgovoru); govornici: {speakers}")
    print("udeo rečenica po fazama:", p["share_of_sentences"])
    print("faza se javlja u razgovora:", p["present_in_conversations"])
    print("prosečan prvi položaj faze (0 = početak, 1 = kraj):", p["mean_first_position"])
    print(f"faze se prvi put javljaju kanonskim redom: {p['first_occurrence_in_canonical_order']:.0%}; "
          f"razgovor se nikad ne vraća na raniju fazu: {p['never_returns_to_an_earlier_phase']:.0%}")
    print("najčešći prelazi:", p["top_transitions"])
    print("tehnike:", t["counts"], "| po razgovoru:", t["per_conversation"],
          f"| udeo rečenica nastavnika sa tehnikom: {t['share_of_teacher_sentences']:.0%}")
    print("u kojoj fazi se koristi tehnika:", json.dumps(t["phase_of_technique"]))
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"sačuvano: {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
