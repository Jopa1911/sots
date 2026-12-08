"""How much does each support strategy calm the person? Checking the deltas of the anger model on ESConv.

The anger model (src/anger_model.py) changes the parent's anger by a delta for every strategy the teacher uses.
The first deltas came from theory (Helping Skills, the order of strategies in ESConv). ESConv also records how
the help-seeker felt: the intensity of the negative emotion before and after the talk (1-5) and, every few turns,
a rating of how helpful the supporter was (1-5). This script estimates from these scores how strongly each
strategy is linked to emotional relief and blends the result with the theory values.

    python data/calibrate_anger_model.py        # reads data/raw/esconv/ESConv.json (python data/download_esconv.py)

1. Talk level (1,150 talks with both scores): relief = intensity before - intensity after, regressed on the share
   of each strategy among the supporter's turns (Others = baseline, controlled for the length of the talk);
   95% intervals from 1,000 bootstrap samples.
2. Turn level (7,678 helpfulness ratings): the rating regressed on the strategies used since the previous rating,
   within each talk (talk fixed effects) and controlled for the position in the talk.
3. Data delta = -1.5 * effect / effect of Reflection of feelings (the strongest strategy keeps -1.5, as in theory);
   used delta = mean of the theory delta and the data delta, rounded to 0.25. The escalating behaviours A1-A3 do
   not occur in ESConv, so their deltas stay as in theory; the rule "suggestion while anger > 5 -> +0.5" too.

Output: content/esconv/strategy_effects.json. The cards (content/cards/strategies.yaml) use the blended deltas.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.textutil import utf8_console  # noqa: E402

ESCONV_PATH = ROOT / "data" / "raw" / "esconv" / "ESConv.json"
OUT_PATH = ROOT / "content" / "esconv" / "strategy_effects.json"
STRATEGIES = {"S1": "Question", "S2": "Restatement or Paraphrasing", "S3": "Reflection of feelings",
              "S4": "Self-disclosure", "S5": "Affirmation and Reassurance", "S6": "Providing Suggestions",
              "S7": "Information", "S8": "Others"}
THEORY = {"S1": -0.5, "S2": -1.0, "S3": -1.5, "S4": 0.0, "S5": -1.0, "S6": -1.0, "S7": -0.5, "S8": 0.0}
TESTED = ["S1", "S2", "S3", "S4", "S5", "S6", "S7"]          # S8 (Others) is the baseline
BOOTSTRAP = 1000
SEED = 7


def ols(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    return np.linalg.lstsq(x, y, rcond=None)[0]


def talk_level(talks: list[dict]) -> dict:
    rows = []
    for talk in talks:
        seeker = talk.get("survey_score", {}).get("seeker", {})
        try:
            relief = float(seeker["initial_emotion_intensity"]) - float(seeker["final_emotion_intensity"])
        except (KeyError, TypeError, ValueError):
            continue
        used = [t["annotation"].get("strategy") for t in talk["dialog"] if t["speaker"] == "supporter"]
        if not used:
            continue
        shares = [used.count(STRATEGIES[s]) / len(used) for s in TESTED]
        rows.append((shares + [len(used) / 30.0], relief))
    x = np.array([[1.0] + r for r, _ in rows])
    y = np.array([v for _, v in rows])
    beta = ols(x, y)
    rng = np.random.default_rng(SEED)
    boots = []
    for _ in range(BOOTSTRAP):
        idx = rng.integers(0, len(y), len(y))
        boots.append(ols(x[idx], y[idx]))
    low, high = np.percentile(np.array(boots), [2.5, 97.5], axis=0)
    effects = {s: {"effect": round(float(beta[i + 1]), 3), "ci95": [round(float(low[i + 1]), 3),
                                                                    round(float(high[i + 1]), 3)]}
               for i, s in enumerate(TESTED)}
    return {"talks": len(y), "mean_relief": round(float(y.mean()), 2), "effects": effects}


def turn_level(talks: list[dict]) -> dict:
    rows = []
    for i, talk in enumerate(talks):
        window: list[str] = []
        n_sup = sum(t["speaker"] == "supporter" for t in talk["dialog"]) or 1
        seen = 0
        for t in talk["dialog"]:
            if t["speaker"] == "supporter":
                window.append(t["annotation"].get("strategy"))
                seen += 1
            elif t.get("annotation", {}).get("feedback") and window:
                rows.append((i, seen / n_sup, set(window), float(t["annotation"]["feedback"])))
                window = []
    talk_ids = np.array([r[0] for r in rows])
    x = np.array([[1.0 if STRATEGIES[s] in r[2] else 0.0 for s in STRATEGIES] + [r[1]] for r in rows])
    y = np.array([r[3] for r in rows])
    for tid in np.unique(talk_ids):                     # talk fixed effects: compare turns within one talk
        m = talk_ids == tid
        x[m] -= x[m].mean(axis=0)
        y[m] -= y[m].mean()
    beta = ols(x, y)
    names = list(STRATEGIES) + ["position"]
    return {"ratings": len(y), "effects": {n: round(float(b), 3) for n, b in zip(names, beta)}}


def blend(effects: dict) -> dict:
    ref = effects["S3"]["effect"]
    out = {}
    for s in STRATEGIES:
        data = -1.5 * effects[s]["effect"] / ref if s in effects else 0.0
        used = THEORY[s] if s == "S8" else round(4 * (THEORY[s] + data) / 2) / 4
        out[s] = {"theory": THEORY[s], "data": round(data, 2), "used": used}
    return out


def main() -> None:
    utf8_console()
    if not ESCONV_PATH.exists():
        sys.exit("Nema ESConv.json; prvo: python data/download_esconv.py")
    talks = json.loads(ESCONV_PATH.read_text(encoding="utf-8"))
    talk = talk_level(talks)
    turn = turn_level(talks)
    deltas = blend(talk["effects"])
    report = {
        "source": "ESConv (Liu et al., 2021), survey scores and helpfulness ratings of the help-seekers",
        "talk_level": talk,
        "turn_level": turn,
        "deltas": deltas,
        "kept_from_theory": {"S6 while anger > 5": 0.5, "A1": 1.0, "A2": 1.5, "A3": 2.0},
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Razgovori: {talk['talks']}, prosečno olakšanje {talk['mean_relief']} (skala 1-5)")
    print(f"{'':4} {'efekat':>7} {'95% interval':>17} {'ocena':>7} {'Δ teorija':>10} {'Δ podaci':>9} {'Δ koristi':>10}")
    for s in STRATEGIES:
        e = talk["effects"].get(s)
        eff = f"{e['effect']:+.2f}" if e else "  0 (osnova)"
        ci = f"[{e['ci95'][0]:+.2f}, {e['ci95'][1]:+.2f}]" if e else ""
        d = deltas[s]
        print(f"{s:4} {eff:>7} {ci:>17} {turn['effects'][s]:+7.3f} {d['theory']:+10.2f} {d['data']:+9.2f} "
              f"{d['used']:+10.2f}")
    print(f"Ocena pomoći raste kroz razgovor: {turn['effects']['position']:+.2f} od početka do kraja")
    print(f"Upisano: {OUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
