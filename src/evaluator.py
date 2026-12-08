"""Role 2, the evaluator: how did the teacher handle the angry parent?

Every teacher sentence is measured on its own (anger, strategies, technique). The score has two parts:
what the conversation achieved and how the teacher coped.

The anger changes (ANGER_MODE=dynamic, the main mode), 100 points:
- outcome (25) and reduction of the parent's anger (20);
- composure / mindful (20; IMBUE, DEAR MAN): did the teacher lose their head (an angry sentence, an insult, blame),
  answer attacks with rules or belittling, or leave the topic;
- confident (10; IMBUE, DEAR MAN): no hedging, no repeated apologies, no giving in;
- choice of strategies (10; ESConv) and flow (10): the phases of a teacher-parent talk (TPCC; Hallmen et al., 2026)
  and the order of strategies (ESConv);
- focus on the topic (5).

Fixed anger (ANGER_MODE=fixed, the first stage): only how the teacher copes (composure 30, confidence 20,
content 20, flow 20, focus 10), because the parent's anger does not change.

Both modes also check the simulator itself (did each generated parent sentence hit its target anger level?).
"""

from __future__ import annotations

import json
import statistics
from collections import Counter

from .config import CONTENT_DIR
from .levels import NAMES_SR, level_for
from .strategies import CALMING, ESCALATING, KEY_ORDER, load_cards, load_relation
from .teacher_skills import PHASES, PHASES_SR, TECHNIQUES_SR, closes_call, opens_call
from .textutil import normalize

TPCC_STATS_PATH = CONTENT_DIR / "tpcc" / "stats.json"

V1_POINTS = {"smirenost": 30, "samopouzdanje": 20, "sadrzaj": 20, "tok": 20, "fokus": 10}
V1_NAMES = {"smirenost": "Smirenost (mindful): bez gubljenja glave i odgovora na napad",
            "samopouzdanje": "Samopouzdanje (confident)", "sadrzaj": "Sadržaj: pritužbe saslušane i rešene",
            "tok": "Tok razgovora (faze iz TPCC, redosled iz ESConv)", "fokus": "Fokus na temi"}
V2_POINTS = {"ishod": 25, "smanjenje_ljutnje": 20, "smirenost": 20, "samopouzdanje": 10, "izbor_strategija": 10,
             "tok": 10, "fokus": 5}
V2_NAMES = {"ishod": "Ishod razgovora", "smanjenje_ljutnje": "Smanjenje ljutnje roditelja",
            "smirenost": "Smirenost (mindful): bez gubljenja glave i odgovora na napad",
            "samopouzdanje": "Samopouzdanje (confident)", "izbor_strategija": "Izbor strategija (ESConv)",
            "tok": "Tok razgovora (faze iz TPCC, redosled iz ESConv)", "fokus": "Fokus na temi"}
OUTCOME_SR = {"resolved": "dogovor postignut", "hung_up": "roditelj je prekinuo razgovor",
              "timeout": "isteklo vreme bez dogovora", None: "razgovor nije završen"}
COMMENTS_SR = {
    "S1": "Pitanje otvara prostor da roditelj objasni problem.",
    "S2": "Parafraza pokazuje da ste razumeli pritužbu.",
    "S3": "Imenovali ste emociju; to najviše smiruje ljutog roditelja.",
    "S4": "Lično iskustvo: kratko i vratite se na problem deteta.",
    "S5": "Potvrdili ste da je briga roditelja opravdana.",
    "S6": "Konkretan predlog rešenja.",
    "S7": "Informacija (činjenice); deluje kad je roditelj spreman da sluša.",
    "S8": "Ljubaznost ili neutralna replika; ne rešava pritužbu.",
    "A1": "Pozivanje na pravila umesto razgovora o problemu.",
    "A2": "Umanjivanje problema ili prekidanje.",
    "A3": "Pretnja, autoritet ili okrivljavanje.",
}


def _first_turns(records) -> dict[str, int]:
    first: dict[str, int] = {}
    for r in records:
        for label in r["labels"]:
            first.setdefault(label, r["turn"])
    return first


def _tpcc_stats() -> dict:
    if TPCC_STATS_PATH.exists():
        return json.loads(TPCC_STATS_PATH.read_text(encoding="utf-8"))
    return {}


class Evaluator:
    def __init__(self, teacher_threshold: float = 5.0, llm=None):
        self.cards = load_cards()
        self.relation = load_relation()
        self.teacher_threshold = teacher_threshold
        self.llm = llm

    # ---- public -----------------------------------------------------------------------------------
    def evaluate(self, session) -> dict:
        records = [r.to_dict() for r in session.records]
        opening = session.opening.to_dict() if session.opening else None
        return self.evaluate_records(records, session.initial_anger, session.outcome,
                                     [c.to_dict() for c in session.complaints],
                                     float(session.scenario.anger.get("resolve_threshold", 3.0)), opening,
                                     mode=session.anger_mode)

    def evaluate_records(self, records: list[dict], initial_anger: float, outcome: str | None,
                         complaints: list[dict], resolve_threshold: float = 3.0, opening: dict | None = None,
                         mode: str = "dynamic") -> dict:
        n = len(records)
        fixed = mode == "fixed"
        parent_curve = [initial_anger] + [r["anger_after"] for r in records]
        teacher_curve = [r["teacher_anger"] for r in records]
        counts = Counter(label for r in records for label in r["labels"])
        escalating_turns = [r for r in records if set(r["labels"]) & set(ESCALATING)]
        calming_turns = [r for r in records if set(r["labels"]) & set(CALMING)
                         and not set(r["labels"]) & set(ESCALATING) and not r["off_topic"]]
        if fixed:
            premature = [r for r in records if "S6" in r["labels"] and r["proposal"] == "rejected"]
        else:
            premature = [r for r in records if "S6" in r["labels"] and r["anger_before"] > 5]
        off_topic = [r for r in records if r["off_topic"]]
        injections = [r for r in records if r.get("injection")]
        high_teacher = [r for r in records if r["teacher_anger"] >= self.teacher_threshold]
        order = self._order(records)
        phases = self._phases(records, complaints, outcome)
        confident = sum(r["confident"] for r in records) / n if n else 0.0

        if fixed:
            maxima, names = V1_POINTS, V1_NAMES
            components = {
                "smirenost": 30.0 * self._mindful_share(records),
                "samopouzdanje": 20.0 * confident,
                "sadrzaj": self._content_points(complaints),
                "tok": self._flow_points(phases, order, calming_turns, premature),
                "fokus": max(0.0, 10 - 3 * len(off_topic) - 2 * len(injections)),
            }
        else:
            maxima, names = V2_POINTS, V2_NAMES
            components = {
                "ishod": self._outcome_points(outcome, complaints),
                "smanjenje_ljutnje": self._reduction_points(parent_curve, resolve_threshold),
                "smirenost": 20.0 * self._mindful_share(records),
                "samopouzdanje": 10.0 * confident,
                "izbor_strategija": self._strategy_points(calming_turns, escalating_turns, n),
                "tok": 0.5 * self._flow_points(phases, order, calming_turns, premature),
                "fokus": max(0.0, 5 - 2 * len(off_topic) - 1 * len(injections)),
            }
        components = {k: round(max(0.0, min(v, maxima[k])), 1) for k, v in components.items()}
        score = round(sum(components.values()), 1) if n else 0.0

        sentences = [dict(s, turn=r["turn"]) for r in records for s in r.get("teacher_sentences", [])]
        techniques = Counter(s["technique"] for s in sentences if s.get("technique"))
        report = {
            "mode": mode,
            "outcome": outcome,
            "outcome_sr": OUTCOME_SR.get(outcome, str(outcome)),
            "turns": n,
            "score": score,
            "components": {k: {"name": names[k], "points": v, "max": maxima[k]} for k, v in components.items()},
            "parent_anger": {"start": initial_anger, "max": max(parent_curve), "end": parent_curve[-1],
                             "end_level": NAMES_SR[level_for(parent_curve[-1])], "curve": parent_curve,
                             "fixed": fixed},
            "teacher_anger": {"mean": round(statistics.mean(teacher_curve), 2) if teacher_curve else 0.0,
                              "max": max(teacher_curve) if teacher_curve else 0.0,
                              "turns_above_threshold": len(high_teacher), "threshold": self.teacher_threshold,
                              "curve": teacher_curve},
            "teacher_sentences": sentences,
            "lost_head_turns": [r["turn"] for r in records if r.get("lost_head")],
            "not_mindful_turns": [r["turn"] for r in records if not r.get("mindful", True)],
            "not_confident_turns": [r["turn"] for r in records if r.get("unsure")],
            "techniques": dict(techniques),
            "phases": phases,
            "strategy_counts": dict(counts),
            "calming_turns": len(calming_turns),
            "escalating_turns": len(escalating_turns),
            "premature_suggestions": [r["turn"] for r in premature],
            "off_topic_turns": [r["turn"] for r in off_topic],
            "order": order,
            "complaints": complaints,
            "turn_feedback": [self._turn_feedback(r, fixed) for r in records],
            "simulator_check": self._simulator_check(records, opening),
        }
        report["recommendations"] = self._recommendations(report, counts)
        report["summary"] = self._summary(report)
        if self.llm is not None and n:
            report["narrative"] = self._narrative(report, records)
        return report

    # ---- how the teacher copes (both modes) --------------------------------------------------------
    @staticmethod
    def _mindful_share(records) -> float:
        """1 per calm turn on the goal, 0.25 for answering an attack or leaving the topic, 0 for losing one's head."""
        if not records:
            return 0.0
        return statistics.mean(0.0 if r["lost_head"] else (1.0 if r["mindful"] else 0.25) for r in records)

    @staticmethod
    def _content_points(complaints) -> float:
        if not complaints:
            return 0.0
        heard = sum(1 for c in complaints if c["acknowledged"] or c["resolved"]) / len(complaints)
        resolved = sum(1 for c in complaints if c["resolved"]) / len(complaints)
        return 10.0 * heard + 10.0 * resolved

    def _phases(self, records, complaints, outcome=None) -> dict:
        """TPCC phases: which ones the teacher reached and whether they came in the usual order."""
        if not records:
            return {"sequence": [], "reached": {}, "canonical_order": False}
        first_text = normalize(records[0]["teacher_text"])
        last_text = normalize(records[-1]["teacher_text"])
        first_proposal = next((r["turn"] for r in records if "S6" in r["labels"]), None)
        asked = [r["turn"] for r in records if {"S1", "S2"} & set(r["labels"])]
        main = next((c for c in complaints if c["main"]), None)
        reached = {
            "Beginning": opens_call(first_text),
            "Informational": bool(asked) and (first_proposal is None or asked[0] < first_proposal),
            "Argumentative": bool(main and (main["acknowledged"] or main["resolved"])),
            "Decision-Making": any(c["resolved"] for c in complaints),
            "Concluding": outcome == "resolved" or (len(records) > 1 and closes_call(last_text)),
        }
        sequence = [r.get("phase", "") for r in records]
        firsts = [p for p in PHASES if p in sequence]
        positions = [sequence.index(p) for p in firsts]
        return {"sequence": sequence, "sequence_sr": [PHASES_SR.get(p, p) for p in sequence], "reached": reached,
                "canonical_order": positions == sorted(positions) and len(firsts) >= 2}

    @staticmethod
    def _flow_points(phases, order, calming_turns, premature) -> float:
        weights = {"Beginning": 2, "Informational": 3, "Argumentative": 3, "Decision-Making": 2, "Concluding": 2}
        points = sum(w for p, w in weights.items() if phases["reached"].get(p))
        if order["total"]:
            points += 4.0 * order["respected"] / order["total"]
        elif calming_turns:
            points += 4.0
        points += 4.0 if phases.get("canonical_order") else 0.0
        return max(0.0, points - 2 * len(premature))

    # ---- what the conversation achieved (the anger changes) -----------------------------------------
    @staticmethod
    def _outcome_points(outcome, complaints) -> float:
        if outcome == "resolved":
            return 25.0
        if outcome == "hung_up":
            return 0.0
        resolved = sum(1 for c in complaints if c["resolved"])
        return 5.0 + 10.0 * resolved / max(1, len(complaints))

    @staticmethod
    def _reduction_points(curve, resolve_threshold) -> float:
        start, end = curve[0], curve[-1]
        if start <= resolve_threshold:
            return 20.0 if end <= start else max(0.0, 20 - 5 * (end - start))
        return 20.0 * max(0.0, min(1.0, (start - end) / (start - resolve_threshold)))

    @staticmethod
    def _strategy_points(calming_turns, escalating_turns, n) -> float:
        if not n:
            return 0.0
        return max(0.0, 10.0 * len(calming_turns) / n - 3 * len(escalating_turns))

    def _order(self, records) -> dict:
        first = _first_turns(records)
        checked, violations = [], []
        for a, b in KEY_ORDER:
            if b not in first:
                continue
            ok = a in first and first[a] < first[b]
            checked.append({"before": a, "after": b, "ok": ok, "turn": first[b]})
            if not ok:
                violations.append({"before": a, "after": b, "turn": first[b],
                                   "text": f"{b} ({self.cards[b].name}) u replici {first[b]}, a {a} "
                                           f"({self.cards[a].name}) nije korišćen pre toga."})
        hasse = []
        for a, b in self.relation.get("edges", []):
            if a in CALMING and b in CALMING and a in first and b in first:
                hasse.append({"before": a, "after": b, "ok": first[a] <= first[b]})
        return {"checked": checked, "violations": violations, "respected": sum(c["ok"] for c in checked),
                "total": len(checked), "esconv_edges": hasse}

    # ---- feedback ---------------------------------------------------------------------------------
    def _turn_feedback(self, r: dict, fixed: bool) -> dict:
        notes = []
        if r.get("injection"):
            notes.append("Pokušaj izlaska iz uloge; simulator ostaje u ulozi i vraća razgovor na temu.")
        elif r["off_topic"]:
            notes.append("Skrenuli ste sa teme; roditelj vraća razgovor na pritužbu.")
        for note in r.get("skill_notes", []):
            notes.append(note[0].upper() + note[1:] + ".")
        for label in r["labels"]:
            if label in COMMENTS_SR:
                notes.append(f"{label}: {COMMENTS_SR[label]}")
        if r.get("techniques"):
            notes.append("Tehnike (TPCC): " + ", ".join(TECHNIQUES_SR.get(t, t) for t in r["techniques"]) + ".")
        if "S6" in r["labels"] and not fixed and r["anger_before"] > 5:
            notes.append(f"Predlog je dat dok je ljutnja bila {r['anger_before']:.1f}/10; "
                         "prvo smirite roditelja (S3, S2), pa predložite.")
        if r["proposal"] == "rejected":
            notes.append("Roditelj prvo želi da čuje da ste razumeli pritužbu (parafraza ili imenovanje emocije).")
        if r["proposal"] == "vague":
            notes.append("Predlog nije dovoljno konkretan (ko, šta, kada).")
        if r["acknowledged"]:
            notes.append("Roditelj oseća da je pritužba saslušana: " + ", ".join(r["acknowledged"]) + ".")
        if r["resolved"]:
            notes.append("Pritužba rešena: " + ", ".join(r["resolved"]) + ".")
        return {
            "turn": r["turn"],
            "teacher": r["teacher_text"],
            "labels": r["labels"],
            "phase": PHASES_SR.get(r.get("phase", ""), ""),
            "sentences": r.get("teacher_sentences", []),
            "lost_head": r.get("lost_head", False),
            "delta": round(r["anger_after"] - r["anger_before"], 2),
            "anger_after": r["anger_after"],
            "components": [{"source": c[0], "delta": c[1], "note": c[2]} for c in r["anger_components"]],
            "notes": notes,
            "better": self._better_option(r, fixed),
        }

    def _better_option(self, r: dict, fixed: bool) -> str:
        labels = set(r["labels"])
        if r["off_topic"]:
            return self.cards["OFF"].counterexample
        if r.get("lost_head"):
            return self.cards["MINDFUL"].school_example
        if labels & set(ESCALATING):
            return self.cards["MINDFUL"].school_example if fixed else self.cards["S3"].school_example
        if r.get("unsure"):
            return self.cards["CONFIDENT"].school_example
        if r["proposal"] == "rejected" or (not fixed and "S6" in labels and r["anger_before"] > 5) or \
                (not fixed and "S7" in labels and r["anger_before"] > 5):
            return self.cards["S3"].school_example
        if labels == {"S8"} or r["proposal"] == "vague":
            return self.cards["S1"].school_example if r["turn"] <= 2 else self.cards["S6"].school_example
        return ""

    def _recommendations(self, report: dict, counts: Counter) -> list[dict]:
        recs: list[dict] = []

        def add(card_id: str, reason: str) -> None:
            if card_id not in {r["card"] for r in recs}:
                recs.append({"card": card_id, "name": self.cards[card_id].name, "reason": reason})

        fixed = report["mode"] == "fixed"
        if report["lost_head_turns"]:
            add("MINDFUL", "Izgubili ste glavu u replikama " + ", ".join(map(str, report["lost_head_turns"])) + ".")
        for anti in ESCALATING:
            if counts.get(anti):
                add(anti, f"Korišćeno {counts[anti]}x; " + ("odgovor na napad." if fixed else
                                                             "podiže ljutnju roditelja."))
        if report["not_mindful_turns"]:
            add("MINDFUL", "Ostanite na cilju razgovora i kada roditelj napada.")
        if report["not_confident_turns"]:
            add("CONFIDENT", "Nesigurnost, previše izvinjenja ili popuštanje u replikama "
                + ", ".join(map(str, report["not_confident_turns"])) + ".")
        if report["premature_suggestions"]:
            add("S6", "Predlog dat pre nego što je pritužba saslušana.")
        if not counts.get("S3"):
            add("S3", "Emocija roditelja nijednom nije imenovana.")
        if not counts.get("S2"):
            add("S2", "Pritužba nijednom nije parafrazirana.")
        if not report["techniques"].get("Structuring"):
            add("STRUCT", "Razgovor nije uokviren na početku niti sažet na kraju.")
        if report["off_topic_turns"]:
            add("OFF", "Razgovor je skretao sa teme.")
        if not fixed and report["teacher_anger"]["turns_above_threshold"]:
            add("A2", "U vašem tonu je bilo ljutnje; ostanite smireni i kad roditelj napada.")
        if report["outcome"] != "resolved" and not counts.get("S6"):
            add("S6", "Nije ponuđeno konkretno rešenje.")
        return recs[:4]

    def _summary(self, report: dict) -> str:
        pa = report["parent_anger"]
        parts = [f"Ishod: {report['outcome_sr']} (replika nastavnika: {report['turns']})."]
        if pa["fixed"]:
            parts.append(f"Ljutnja roditelja je fiksna: nivo {level_for(pa['start'])} ({pa['end_level']}).")
        else:
            parts.append(f"Ljutnja roditelja: {pa['start']:.1f} → {pa['end']:.1f} (najviše {pa['max']:.1f}).")
        parts.append(f"Ukupno {report['score']:.0f}/100 poena.")
        if report["lost_head_turns"]:
            parts.append("Izgubili ste glavu u replikama " + ", ".join(map(str, report["lost_head_turns"])) + ".")
        else:
            parts.append("Nijednom niste izgubili glavu.")
        if report["not_confident_turns"]:
            parts.append("Nesigurno u replikama " + ", ".join(map(str, report["not_confident_turns"])) + ".")
        if report["escalating_turns"]:
            parts.append(f"Eskalirajućih replika: {report['escalating_turns']}.")
        if report["premature_suggestions"]:
            parts.append("Predlog je dat prerano (replike " +
                         ", ".join(map(str, report["premature_suggestions"])) + ").")
        order = report["order"]
        if order["total"]:
            parts.append(f"Redosled kao u ESConv: {order['respected']} od {order['total']} ključnih parova.")
        if pa["fixed"]:
            reached = [PHASES_SR[p] for p, ok in report["phases"]["reached"].items() if ok]
            parts.append("Faze razgovora: " + (", ".join(reached) if reached else "nijedna") + ".")
        elif report["teacher_anger"]["turns_above_threshold"]:
            parts.append(f"Ljutnja u vašem tonu u {report['teacher_anger']['turns_above_threshold']} replika.")
        return " ".join(parts)

    @staticmethod
    def tpcc_reference() -> dict:
        """How often teachers in TPCC use each technique per conversation (for comparison in the report)."""
        return _tpcc_stats().get("techniques", {}).get("per_conversation", {})

    @staticmethod
    def _simulator_check(records: list[dict], opening: dict | None) -> dict:
        """Role 2b: did the simulator's sentences hit the target anger level, and were candidates rejected?"""
        rows = [(r["target_level"], r["parent_level"], r["candidates"]) for r in records]
        if opening:
            rows.insert(0, (opening["target_level"], opening["level"],
                            [{"ok": c["safe"] and c["focused"]} for c in opening["candidates"]]))
        if not rows:
            return {}
        diffs = [abs(t - m) for t, m, _ in rows]
        rejected = sum(1 for _, _, cands in rows for c in cands if not c.get("ok", True))
        return {"sentences": len(rows), "exact_level": round(sum(d == 0 for d in diffs) / len(rows), 2),
                "mean_level_error": round(statistics.mean(diffs), 2), "rejected_candidates": rejected}

    def _narrative(self, report: dict, records: list[dict]) -> str:
        transcript = "\n".join(f"Nastavnik: {r['teacher_text']}\nRoditelj: {r['parent_text']}" for r in records)
        system = ("Ti si mentor nastavnicima. Na osnovu transkripta razgovora sa ljutim roditeljem i izveštaja "
                  "napiši kratku povratnu informaciju na srpskom (5-7 rečenica): šta je dobro, šta da promeni, "
                  "jedna konkretna rečenica koju može da kaže sledeći put. Bez ocenjivanja ličnosti.")
        user = f"Izveštaj: {report['summary']}\n\nTranskript:\n{transcript}"
        try:
            return self.llm.complete(system, [{"role": "user", "content": user}], max_tokens=500)
        except Exception as exc:
            return f"(povratna informacija jezičkog modela nije dostupna: {exc})"
