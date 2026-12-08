"""Calibrate the sentence scale of the anger meter on our vanilla -> harsh pairs (content/rewriting/seed_pairs.yaml).

The meter scores every sentence: score = 10 * (1 - exp(-raw / scale)); a reply is as angry as its angriest
sentence. Each reply in the pairs has an intended anger level (vanilla = level 1). The scale is chosen with
leave-one-pair-out cross-validation: for every pair, the scale is selected on the other pairs and tested on the
held-out pair (all versions of one sentence are held out together). For comparison, the earlier method (the whole
reply scored as one text, scale 4.0) is reported too.

    python data/calibrate_meter.py

Result (see DNEVNIK.md): the per-sentence meter is at least as good as scoring the whole reply.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.anger_meter import SENTENCE_SCALE, LexiconAngerMeter, split_sentences, to_score  # noqa: E402
from src.levels import level_for  # noqa: E402
from src.textutil import utf8_console  # noqa: E402

PAIRS_PATH = ROOT / "content" / "rewriting" / "seed_pairs.yaml"
REPORT_PATH = ROOT / "content" / "lexicon" / "meter_report.json"
SCALES = [float(round(x, 2)) for x in np.arange(1.5, 4.51, 0.25)]
WHOLE_REPLY_SCALE = 4.0


def load_examples() -> list[tuple[int, str, int]]:
    pairs = yaml.safe_load(PAIRS_PATH.read_text(encoding="utf-8"))["pairs"]
    rows = []
    for group, pair in enumerate(pairs):
        rows.append((group, pair["vanilla"], 1))
        for level, text in pair["levels"].items():
            rows.append((group, text, int(level)))
    return rows


def metrics(gold: np.ndarray, score: np.ndarray) -> dict:
    pred = np.array([level_for(s) for s in score])
    return {"exact": round(float(np.mean(gold == pred)), 3),
            "within1": round(float(np.mean(np.abs(gold - pred) <= 1)), 3),
            "spearman": round(float(spearmanr(gold, score).correlation), 3)}


def key(m: dict) -> tuple:
    return (m["exact"], m["within1"], m["spearman"])


def main() -> None:
    utf8_console()
    meter = LexiconAngerMeter()
    rows = load_examples()
    groups = np.array([g for g, _, _ in rows])
    gold = np.array([lvl for _, _, lvl in rows])
    # raw score of every sentence of every reply, and of the whole reply as one text
    raws = [[meter.raw_score(meter.features(s)) for s in split_sentences(text)] for _, text, _ in rows]
    whole = np.array([to_score(meter.raw_score(meter.features(text)), WHOLE_REPLY_SCALE) for _, text, _ in rows])

    def scores(scale: float, idx=slice(None)) -> np.ndarray:
        return np.array([max(to_score(r, scale) for r in rs) for rs in np.array(raws, dtype=object)[idx]])

    print(f"{len(rows)} rečenica u {len(set(groups))} parova\n")
    old = metrics(gold, whole)
    print(f"cela replika kao jedan tekst (ranije, skala {WHOLE_REPLY_SCALE}): {old}")
    used = metrics(gold, scores(SENTENCE_SCALE))
    print(f"po rečenici, skala {SENTENCE_SCALE} (sve rečenice, optimistično): {used}")

    cv_score = np.zeros(len(rows))
    chosen = []
    for g in sorted(set(groups)):
        test = groups == g
        train = ~test
        best = max(SCALES, key=lambda sc: key(metrics(gold[train], scores(sc, train))))
        chosen.append(best)
        cv_score[test] = scores(best, test)
    cv = metrics(gold, cv_score)
    print(f"po rečenici, skala izabrana unakrsnom proverom po parovima: {cv}")
    print(f"izabrane skale po foldovima: {sorted(set(chosen))}")

    confusion = np.zeros((5, 5), dtype=int)
    for g_, s_ in zip(gold, cv_score):
        confusion[g_ - 1, level_for(s_) - 1] += 1
    print("\nmatrica konfuzije, unakrsna provera (red = zadati nivo 1-5, kolona = izmereni nivo 1-5):")
    for i, row in enumerate(confusion, 1):
        print(f"  {i}: {' '.join(f'{v:3d}' for v in row)}")

    REPORT_PATH.write_text(json.dumps({
        "n_sentences": len(rows), "unit": "sentence; a reply = its angriest sentence",
        "sentence_scale": SENTENCE_SCALE, "scales_chosen_in_cv": sorted(set(chosen)),
        "metrics": {"whole_reply_scale_4": old, "per_sentence_all": used, "per_sentence_cv": cv},
        "confusion_cv": confusion.tolist(),
    }, indent=2), encoding="utf-8")
    print(f"\nsačuvano: {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
