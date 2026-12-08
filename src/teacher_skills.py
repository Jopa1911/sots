"""How the teacher copes, sentence by sentence (used by the evaluator in both modes).

Every teacher sentence is measured on its own:
- composure: anger of the sentence (anger meter). The teacher "lost their head" in a turn if a sentence reaches
  level 4-5, contains an insult, a swear word or a threat, or blames the child or threatens with authority (A3);
- mindful (IMBUE, DEAR MAN; Lin et al., 2024): keeps the goal and the topic and does not answer attacks with rules,
  belittling or blame (A1-A3);
- confident (IMBUE, DEAR MAN): no hedging ("I'm not sure", "maybe"), no repeated apologies, does not give in;
- techniques (TPCC; Hallmen et al., 2026): Verbalizing (naming or asking about the parent's feelings),
  Paraphrasing, Structuring; with a language model its per-sentence label is used, otherwise rules;
- phase of the turn (TPCC): Beginning, Informational, Argumentative, Decision-Making, Concluding.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .safety import SafetyFilter
from .strategies import ESCALATING
from .textutil import normalize

PHASES = ["Beginning", "Informational", "Argumentative", "Decision-Making", "Concluding"]
PHASES_SR = {"Beginning": "početak", "Informational": "informisanje", "Argumentative": "rasprava",
             "Decision-Making": "odlučivanje", "Concluding": "zaključivanje"}
TECHNIQUES_SR = {"Verbalizing": "imenovanje emocije", "Paraphrasing": "parafraza", "Structuring": "strukturisanje"}
LOST_HEAD_LEVEL = 4

HEDGES = [r"\bi(?: am|m) not (?:sure|certain)\b", r"\bi do(?:nt| not) know\b", r"\bmaybe\b", r"\bi guess\b",
          r"\bkind of\b", r"\bsort of\b", r"\bi suppose\b", r"\bi think maybe\b", r"\bprobably\b",
          r"\bi do(?:nt| not) really know\b", r"\bif that is (?:ok|okay|alright) with you\b"]
APOLOGY = re.compile(r"\b(sorry|apologi[sz]e|apologies)\b")
STRONG_APOLOGY = re.compile(r"\b(so|really|terribly|very|truly) sorry\b")
CAPITULATION = [r"\bi will change the grade\b", r"\bill change the grade\b", r"\bwhatever you (want|say)\b",
                r"\byou win\b", r"\bi give up\b", r"\bi will do anything\b", r"\banything you want\b",
                r"\b(it is|its) all my fault\b", r"\bforget the rules\b", r"\bi will (delete|remove|cancel) "
                r"(the|his|her|those|these) (grade|notes?|mark)\b"]
STRUCTURING = [r"\bwe have (?:roughly |about |around |only |just |so )*"
               r"(?:\d+|a few|five|eight|ten|fifteen|twenty|thirty)"
               r"(?: to (?:\d+|five|eight|ten|fifteen|twenty|thirty))? minutes\b",
               # added after checking the English translations of TPCC Structuring sentences
               r"\bin the next (?:\d+|few|five|eight|ten|fifteen|twenty|thirty) minutes\b",
               r"\blet me (?:sum up|summari[sz]e|recap)\b", r"\bsum(?:ming)? up\b", r"\bstay in touch\b",
               r"\bi will (?:get back to you|contact you again|be in touch)\b",
               r"\b(?:meet|talk|speak|call) again in (?:\d+|a few|two|three|four) (?:days|weeks|months)\b",
               r"\bwe still have time\b", r"\b(?:a|our) clear goal for today\b", r"\bto start,? i would like to\b",
               r"\blet(s| us) (first|start|begin|look at|go through|focus on|talk about|summari[sz]e|agree on|"
               r"sum up|go step by step)\b",
               r"\bfirst\b[^.!?]*\b(then|after that|and then)\b", r"\bto (sum up|summari[sz]e)\b",
               r"\bin summary\b", r"\bso we agree\b", r"\bwe agreed\b", r"\bnext steps?\b", r"\bthe plan is\b",
               r"\bbefore we (finish|end|hang up)\b", r"\bi would like to (start|begin|go through|explain how)\b",
               r"\bcan we (first|start|go through|agree)\b", r"\bstep by step\b"]
EMOTION_QUESTION = re.compile(r"\b(how (do|did|does) (you|that|it) (feel|make you feel)|what worries you|"
                              r"are you (worried|upset|afraid|disappointed)|what (upset|bothers) you)\b")
CONCLUDING = [r"\b(thank you|thanks) for (calling|the call|your call|talking|your time|letting me know)\b",
              r"\bsee you\b", r"\bgoodbye\b", r"\bbye\b", r"\bhave a (nice|good) (day|evening|weekend)\b",
              r"\bi will (call|message|write to|email|text) you\b", r"\bwe will (meet|talk|speak) (tomorrow|on|next)\b"]
GREETING = re.compile(r"^(hello|hi|good (morning|afternoon|evening)|dear)\b")


def _any(patterns, text: str) -> bool:
    return any(re.search(p, text) for p in patterns)


@dataclass
class SentenceSkills:
    text: str
    anger: float
    level: int
    labels: list[str]
    technique: str = ""
    lost_head: bool = False
    hedge: bool = False
    apology: bool = False
    capitulation: bool = False
    unsafe: list[str] = field(default_factory=list)


@dataclass
class TurnSkills:
    sentences: list[SentenceSkills]
    anger: float
    level: int
    lost_head: bool
    mindful: bool
    confident: bool
    unsure: bool
    techniques: list[str]
    phase: str
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


class TeacherSkills:
    def __init__(self, classifier, safety: SafetyFilter | None = None, teacher_threshold: float = 5.0):
        self.classifier = classifier
        self.safety = safety or SafetyFilter()
        self.threshold = teacher_threshold

    def sentence(self, reading) -> SentenceSkills:
        norm = normalize(reading.text)
        classification = self.classifier.classify(reading.text)
        labels = list(classification.labels)
        if "S3" in labels or ("S1" in labels and EMOTION_QUESTION.search(norm)):
            technique = "Verbalizing"
        elif "S2" in labels:
            technique = "Paraphrasing"
        elif _any(STRUCTURING, norm):
            technique = "Structuring"
        else:
            technique = ""
        technique = getattr(classification, "technique", "") or technique   # the language model's label first
        unsafe = self.safety.check(reading.text).reasons
        return SentenceSkills(
            text=reading.text, anger=reading.score, level=reading.level, labels=labels, technique=technique,
            lost_head=reading.level >= LOST_HEAD_LEVEL or bool(unsafe) or "A3" in labels,
            hedge=_any(HEDGES, norm), apology=bool(APOLOGY.search(norm)),
            capitulation=_any(CAPITULATION, norm), unsafe=unsafe)

    def analyse(self, reading, turn_labels: list[str], off_topic: bool, turn: int, previous_phase: str = "",
                proposal: str = "none") -> TurnSkills:
        """`reading` is the anger meter's reading of the turn (one reading per sentence)."""
        sents = [self.sentence(r) for r in reading.sentences]
        norm = normalize(" ".join(s.text for s in sents))
        lost_head = any(s.lost_head for s in sents) or "A3" in turn_labels
        escalating = bool(set(turn_labels) & set(ESCALATING))
        mindful = not (off_topic or lost_head or escalating or reading.score >= self.threshold)
        apologies = len(APOLOGY.findall(norm))
        over_apology = apologies >= 2 or bool(STRONG_APOLOGY.search(norm))
        unsure = any(s.hedge or s.capitulation for s in sents) or over_apology
        # Confident = clear and competent, but not aggressive: an escalating turn does not count as confident.
        confident = not (unsure or escalating or lost_head)
        techniques = sorted({s.technique for s in sents if s.technique})

        notes = []
        if lost_head:
            reason = "ljutnja u rečenici" if any(s.level >= LOST_HEAD_LEVEL for s in sents) else \
                ("uvreda ili pretnja" if any(s.unsafe for s in sents) else "okrivljavanje ili pretnja autoritetom")
            notes.append("izgubio/la glavu: " + reason)
        elif escalating:
            notes.append("odgovor na napad pravilima ili umanjivanjem")
        if any(s.hedge for s in sents):
            notes.append("nesigurno („I'm not sure“, „maybe“)")
        if over_apology:
            notes.append("previše izvinjenja")
        if any(s.capitulation for s in sents):
            notes.append("popuštanje bez dogovora")
        return TurnSkills(sentences=sents, anger=reading.score, level=reading.level, lost_head=lost_head,
                          mindful=mindful, confident=confident, unsure=unsure, techniques=techniques,
                          phase=self.phase(turn, turn_labels, norm, previous_phase, proposal), notes=notes)

    @staticmethod
    def phase(turn: int, labels: list[str], norm: str, previous: str, proposal: str) -> str:
        """Phase of the teacher's turn (TPCC phases), from its strategies and wording."""
        label_set = set(labels)
        if turn == 1 and opens_call(norm):
            return "Beginning"
        if turn > 1 and _any(CONCLUDING, norm):
            return "Concluding"
        if "S6" in label_set or proposal in {"accepted", "rejected", "vague"}:
            return "Decision-Making"
        if label_set & {"S5", "A1", "A2", "A3"} or ("S3" in label_set and not label_set & {"S1", "S2"}):
            return "Argumentative"
        if label_set & {"S1", "S2", "S7"}:
            return "Informational"
        return previous or "Beginning"


def opens_call(norm: str) -> bool:
    """A greeting, thanks for the call or a frame for the conversation (TPCC: Beginning)."""
    return bool(GREETING.search(norm)) or _any(STRUCTURING, norm) or \
        bool(re.search(r"\b(thank you|thanks) for (calling|the call|your call)\b", norm))


def closes_call(norm: str) -> bool:
    """Thanks, farewell, an appointment or a summary (TPCC: Concluding)."""
    return _any(CONCLUDING, norm) or bool(re.search(r"\b(to sum up|so we agree|we agreed|next steps?)\b", norm))
