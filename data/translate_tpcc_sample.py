"""Where the English TPCC sample comes from, and how to translate it again.

content/tpcc/translated_sample.yaml holds English translations of 214 sentences from TPCC (Hallmen et al.,
LREC 2026), a corpus of German teacher-parent counselling conversations annotated sentence by sentence:
154 teacher sentences (Verbalizing by subtype, Paraphrasing, Structuring, no technique) and 60 parent sentences,
12 from each phase, drawn at random (seed 7). The German text is not stored in this repository.

    python data/translate_tpcc_sample.py          # checks every sentence against gold_standard.csv
    python data/translate_tpcc_sample.py --llm    # translates the same sentences again with the language model
                                                  # from .env -> content/tpcc/translated_sample_new.yaml

The check downloads data/gold_standard.csv into data/raw/tpcc/ (like data/analyze_tpcc.py) and confirms that each
sentence exists in the corpus and that the speaker, the phase and the technique (with its subtype) are the ones
that the TPCC annotators gave.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "data"))

from analyze_tpcc import SPEAKER, load, with_speakers  # noqa: E402
from src.config import Settings  # noqa: E402
from src.llm import get_llm  # noqa: E402
from src.textutil import utf8_console  # noqa: E402

SAMPLE_PATH = ROOT / "content" / "tpcc" / "translated_sample.yaml"
NEW_PATH = SAMPLE_PATH.with_name("translated_sample_new.yaml")

TRANSLATE_SYSTEM = (
    "You translate single sentences from German teacher-parent counselling conversations into natural spoken "
    "English. Keep the meaning, the tone and small words such as 'well', 'okay' or 'mhm'. Keep the names of "
    "people. Do not add or explain anything. Answer with the English sentence only."
)


def gold_sentences(csv_path: Path | None) -> dict[str, dict]:
    """conversation_id-sentence_id -> speaker, phase, original sentence and the techniques the annotators marked."""
    data = load(csv_path)
    phases = with_speakers(data[data["type"] == "Phase"])
    gold = {f"{r.conversation_id}-{r.sentence_id}": {"speaker": r.speaker, "phase": r.label,
                                                     "sentence": str(r.sentence), "techniques": set()}
            for r in phases.itertuples()}
    for r in data[data["type"] == "Technique"].itertuples():
        key = f"{r.conversation_id}-{r.sentence_id}"
        if key in gold:
            gold[key]["techniques"].add((r.label, r.sublabel))
    return gold


def spoken_by(sentence: str, speaker: str) -> str:
    """The part of a TPCC sentence said by this speaker (a few sentences join two turns: 'P: ...' and 'T: ...')."""
    lines = [line for line in sentence.splitlines() if line.strip()]
    tag = "T" if speaker == "teacher" else "P"
    own = [SPEAKER.sub("", line).strip() for line in lines if (m := SPEAKER.match(line)) and m.group(1) == tag]
    return " ".join(own) if own else SPEAKER.sub("", " ".join(lines)).strip()


def check(items: list[dict], gold: dict[str, dict]) -> tuple[list[str], list[str]]:
    problems, notes = [], []
    for x in items:
        g = gold.get(x["id"])
        if g is None:
            problems.append(f"{x['id']}: nema te rečenice u korpusu")
            continue
        if g["speaker"] != x["speaker"]:
            if x["speaker"] == "teacher" and g["techniques"]:
                notes.append(f"{x['id']}: anotatori su je označili kao tehniku nastavnika, a u transkriptu je u "
                             f"replici roditelja (oznaka govornika nedostaje ili su dve replike spojene)")
            else:
                problems.append(f"{x['id']}: govornik je {g['speaker']}, a ne {x['speaker']}")
        if x["speaker"] == "parent":
            if g["phase"] != x["phase"]:
                problems.append(f"{x['id']}: faza je {g['phase']}, a ne {x['phase']}")
            continue
        labels = {label for label, _ in g["techniques"]}
        technique = x["technique"]
        if technique == "none":
            if labels:
                problems.append(f"{x['id']}: označena tehnika {sorted(labels)}, a ne 'none'")
        elif technique not in labels:
            problems.append(f"{x['id']}: tehnika je {sorted(labels) or 'none'}, a ne {technique}")
        elif x.get("subtype") and (technique, x["subtype"]) not in g["techniques"]:
            problems.append(f"{x['id']}: podtip nije {x['subtype']}")
    return problems, notes


def translate(llm, items: list[dict], gold: dict[str, dict]) -> list[dict]:
    out = []
    for i, x in enumerate(items, 1):
        german = spoken_by(gold[x["id"]]["sentence"], x["speaker"])
        reply = llm.complete(TRANSLATE_SYSTEM, [{"role": "user", "content": german}], max_tokens=200, temperature=0)
        out.append({**x, "en": reply.strip().strip('"').strip()})
        print(f"prevedeno {i}/{len(items)}", end="\r", flush=True)
    print()
    return out


def header(path: Path) -> str:
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        lines.append(line)
    return "\n".join(lines)


def main() -> None:
    utf8_console()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", type=Path, default=None, help="lokalna kopija gold_standard.csv")
    parser.add_argument("--llm", action="store_true", help="ponovo prevedi iste rečenice jezičkim modelom iz .env")
    args = parser.parse_args()

    items = yaml.safe_load(SAMPLE_PATH.read_text(encoding="utf-8"))["sentences"]
    gold = gold_sentences(args.csv)
    kinds = Counter(x.get("technique", "roditelj") for x in items)
    print(f"Uzorak: {len(items)} rečenica ({dict(kinds)})")
    problems, notes = check(items, gold)
    if problems:
        print(f"Ne slaže se sa oznakama iz TPCC-a: {len(problems)}")
        for p in problems:
            print("  " + p)
    else:
        print("Sve rečenice postoje u korpusu, a govornik, faza i tehnika slažu se sa oznakama iz TPCC-a.")
    for n in notes:
        print("  napomena: " + n)

    if args.llm:
        llm = get_llm(Settings.from_env())
        if llm is None:
            sys.exit("Nema jezičkog modela: podesite LLM_PROVIDER, LLM_MODEL i LLM_API_KEY u .env")
        new = translate(llm, [x for x in items if x["id"] in gold], gold)
        note = ("# Translated again by data/translate_tpcc_sample.py --llm; compare with translated_sample.yaml "
                "before replacing it.")
        body = yaml.safe_dump({"sentences": new}, allow_unicode=True, sort_keys=False, width=1000)
        NEW_PATH.write_text(f"{note}\n{header(SAMPLE_PATH)}\n\n{body}", encoding="utf-8")
        print(f"sačuvano: {NEW_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
