"""Train a SENTENCE-level anger classifier on GoEmotions and check it, together with the lexicon meter.

GoEmotions (Demszky et al., 2020) has 58k English Reddit comments, each labelled by people with one or more of 27
emotions. Most comments are one sentence. Following the dataset's own Ekman grouping (anger = anger, annoyance,
disapproval), every comment gets one of three classes:
    anger      the comment has the label "anger"
    annoyance  it has "annoyance" or "disapproval" (milder anger), but not "anger"
    none       everything else
Model: TF-IDF (words, 1-2 grams) + logistic regression; C is chosen on the dev split, the test split is used once.

The script also checks the lexicon meter on the same human labels (it was never tuned on GoEmotions, so this is an
independent check) and both meters on our school sentences (content/rewriting/seed_pairs.yaml).

    python data/train_sentence_anger.py              # downloads GoEmotions into data/raw/goemotions/
    python data/train_sentence_anger.py --dir PATH   # a folder with train.tsv, dev.tsv, test.tsv

Output: models/sentence_anger.joblib (METER_BACKEND=trained) and content/goemotions/sentence_anger_report.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.pipeline import make_pipeline

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.anger_meter import LexiconAngerMeter, TrainedAngerMeter, split_sentences  # noqa: E402
from src.levels import level_for  # noqa: E402
from src.textutil import utf8_console  # noqa: E402

URL = "https://raw.githubusercontent.com/google-research/google-research/master/goemotions/data/{split}.tsv"
RAW_DIR = ROOT / "data" / "raw" / "goemotions"
MODEL_PATH = ROOT / "models" / "sentence_anger.joblib"
REPORT_PATH = ROOT / "content" / "goemotions" / "sentence_anger_report.json"
PAIRS_PATH = ROOT / "content" / "rewriting" / "seed_pairs.yaml"
CLASSES = ["none", "annoyance", "anger"]
ANGER, ANNOYANCE, DISAPPROVAL = 2, 3, 10  # label ids in GoEmotions (emotions.txt)


def download(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for split in ("train", "dev", "test"):
        target = folder / f"{split}.tsv"
        if not target.exists():
            print(f"preuzimam {split}.tsv ...")
            urllib.request.urlretrieve(URL.format(split=split), target)


def to_class(label_ids: str) -> str:
    ids = {int(x) for x in str(label_ids).split(",") if x.strip()}
    if ANGER in ids:
        return "anger"
    if ids & {ANNOYANCE, DISAPPROVAL}:
        return "annoyance"
    return "none"


def load_split(folder: Path, split: str) -> pd.DataFrame:
    df = pd.read_csv(folder / f"{split}.tsv", sep="\t", header=None, names=["text", "labels", "id"],
                     quoting=3, dtype=str, keep_default_na=False)
    df["cls"] = df["labels"].map(to_class)
    return df


def ordinal(cls: pd.Series) -> np.ndarray:
    return cls.map({"none": 0, "annoyance": 1, "anger": 2}).to_numpy()


def school_sentences() -> tuple[list[str], np.ndarray]:
    pairs = yaml.safe_load(PAIRS_PATH.read_text(encoding="utf-8"))["pairs"]
    texts, levels = [], []
    for pair in pairs:
        texts.append(pair["vanilla"])
        levels.append(1)
        for level, text in pair["levels"].items():
            texts.append(text)
            levels.append(int(level))
    return texts, np.array(levels)


def check(name: str, y: np.ndarray, score: np.ndarray) -> dict:
    out = {"auc_anger": round(float(roc_auc_score(y == 2, score)), 3),
           "auc_any_anger": round(float(roc_auc_score(y >= 1, score)), 3),
           "spearman": round(float(spearmanr(y, score).correlation), 3)}
    print(f"  {name:<34} AUC ljutnja={out['auc_anger']:.3f}  AUC bilo koja ljutnja={out['auc_any_anger']:.3f}  "
          f"Spearman={out['spearman']:.3f}")
    return out


def main() -> None:
    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", type=Path, default=None, help="folder sa train.tsv, dev.tsv, test.tsv")
    args = parser.parse_args()
    folder = args.dir or RAW_DIR
    if args.dir is None:
        download(folder)
    train, dev, test = (load_split(folder, s) for s in ("train", "dev", "test"))
    counts = {s: d["cls"].value_counts().to_dict() for s, d in (("train", train), ("dev", dev), ("test", test))}
    print("klase:", counts)

    best = None
    for c in (0.25, 0.5, 1.0, 2.0, 4.0):
        model = make_pipeline(TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True),
                              LogisticRegression(C=c, class_weight="balanced", max_iter=3000))
        model.fit(train["text"], train["cls"])
        f1 = f1_score(dev["cls"], model.predict(dev["text"]), average="macro")
        print(f"  C={c:<5} dev makro-F1={f1:.3f}")
        if best is None or f1 > best[0]:
            best = (f1, c, model)
    _, c, model = best
    pred = model.predict(test["text"])
    per_class = f1_score(test["cls"], pred, average=None, labels=CLASSES)
    result = {"C": c, "test_accuracy": round(float(accuracy_score(test["cls"], pred)), 3),
              "test_macro_f1": round(float(f1_score(test["cls"], pred, average="macro")), 3),
              "test_f1": {k: round(float(v), 3) for k, v in zip(CLASSES, per_class)}}
    majority = test["cls"].value_counts().idxmax()
    result["majority_macro_f1"] = round(float(f1_score(test["cls"], [majority] * len(test), average="macro")), 3)
    print(f"\nmodel (C={c}): tačnost={result['test_accuracy']}, makro-F1={result['test_macro_f1']} "
          f"(većinska klasa {result['majority_macro_f1']}), F1 po klasama={result['test_f1']}")

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "classes": list(model.classes_), "trained_on": "GoEmotions train", "C": c},
                MODEL_PATH)
    lexicon = LexiconAngerMeter()
    trained = TrainedAngerMeter(MODEL_PATH, lexicon)

    y = ordinal(test["cls"])
    print("\nGoEmotions test (ljudske oznake, po rečenici):")
    lex_scores = np.array([lexicon.sentence_score(t) for t in test["text"]])
    model_scores = np.array(trained.model_scores(list(test["text"])))
    mixed_scores = 0.5 * lex_scores + 0.5 * model_scores
    goemotions = {"lexicon": check("leksikon (bez učenja na GoEmotions)", y, lex_scores),
                  "model": check("model obučen po rečenici", y, model_scores),
                  "mixed": check("leksikon + model (METER_BACKEND=trained)", y, mixed_scores)}

    texts, levels = school_sentences()
    print(f"\nnaše školske rečenice ({len(texts)}, zadati nivoi 1-5):")
    school = {}
    for name, meter in (("lexicon", lexicon), ("mixed", trained)):
        scores = np.array([meter.measure(t).score for t in texts])
        pred_levels = np.array([level_for(s) for s in scores])
        school[name] = {"exact": round(float(np.mean(pred_levels == levels)), 3),
                        "within1": round(float(np.mean(np.abs(pred_levels - levels) <= 1)), 3),
                        "spearman": round(float(spearmanr(levels, scores).correlation), 3)}
        print(f"  {name:<8} {school[name]}")
    model_only = np.array([max(trained.model_scores(split_sentences(t))) for t in texts])
    school["model_only_spearman"] = round(float(spearmanr(levels, model_only).correlation), 3)
    print(f"  samo model: Spearman={school['model_only_spearman']}")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps({
        "dataset": "GoEmotions (Demszky et al., 2020), one comment = one unit, classes none/annoyance/anger",
        "class_counts": counts, "model": result, "goemotions_test": goemotions, "school_sentences": school,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nsačuvano: {MODEL_PATH.relative_to(ROOT)} i {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
