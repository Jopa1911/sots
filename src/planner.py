"""Choosing the parent's next move (layer 1: flow).

- RulePlanner (default, offline): the flow rules of the conversation template; the first rule that holds wins.
- ProCoTPlanner: proactive chain-of-thought prompting (ProCoT; Deng et al., 2023). The parent is a proactive,
  goal-driven speaker: before each reply the language model first analyses how far the parent's goal is
  (which complaints are heard or resolved, what the teacher just did) and only then picks the next move. It may
  pick only among the moves whose rules hold in this state, so the conversation stays on the template and on the
  topic. Fixed moves (start, end, off-topic) and any invalid answer fall back to the rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .llm import BaseLLM, parse_json
from .template import ConversationTemplate

FORCED = {"OPEN_COMPLAINT", "HANG_UP", "CLOSE_CALL", "END_UNRESOLVED", "REDIRECT_TO_TOPIC"}


@dataclass
class Plan:
    move: str
    rule: int
    source: str = "rules"
    thought: str = ""
    options: list[str] = field(default_factory=list)


class RulePlanner:
    name = "rules"

    def __init__(self, template: ConversationTemplate):
        self.template = template

    def plan(self, state: dict, mode: str, history: list[dict] | None = None, goal: str = "") -> Plan:
        move, rule = self.template.choose_move(state, mode)
        return Plan(move=move, rule=rule, source=self.name, options=[move])


PROCOT_SYSTEM = """You plan the next move of {parent}, an upset parent in a phone call with a teacher
(a teacher-training simulator). The parent is proactive: they steer the call towards their goal and stay on topic.

Goal of the parent: {goal}
State of the goal: {state}

First think in one or two sentences: is the goal reached, what did the teacher just do, what should the parent do
now to move towards the goal? Then choose exactly one move from this list:
{options}

Reply with JSON only: {{"thought": "...", "move": "MOVE_NAME"}}"""


class ProCoTPlanner(RulePlanner):
    name = "procot"

    def __init__(self, template: ConversationTemplate, llm: BaseLLM, parent: str = "the parent"):
        super().__init__(template)
        self.llm, self.parent = llm, parent

    def plan(self, state: dict, mode: str, history: list[dict] | None = None, goal: str = "") -> Plan:
        rules = super().plan(state, mode)
        candidates = self.template.candidate_moves(state, mode)
        names = [m for m, _ in candidates]
        if rules.move in FORCED or len(names) < 2:
            return Plan(move=rules.move, rule=rules.rule, source=self.name + "-rules", options=names)
        last = next((h["text"] for h in reversed(history or []) if h.get("role") == "teacher"), "")
        options = "\n".join(f"- {m}: {self.template.move(m).intent}" for m in names)
        status = (f"open complaints {state.get('open_complaints')}, main complaint heard: "
                  f"{state.get('main_acknowledged')}, teacher's last turn: \"{last}\", "
                  f"strategies in it: {', '.join(state.get('strategies', [])) or 'none'}, "
                  f"proposal: {state.get('proposal')}")
        system = PROCOT_SYSTEM.format(parent=self.parent, goal=goal, state=status, options=options)
        try:
            answer = parse_json(self.llm.complete(system, [{"role": "user", "content": "Plan the next move."}],
                                                  max_tokens=200, temperature=0.2))
            move = str(answer.get("move", "")).strip().upper()
            if move in names:
                rule = dict(candidates)[move]
                return Plan(move=move, rule=rule, source=self.name, thought=str(answer.get("thought", "")),
                            options=names)
        except Exception:
            pass
        return Plan(move=rules.move, rule=rules.rule, source=self.name + "-rules", options=names)


def get_planner(settings, template: ConversationTemplate, llm: BaseLLM | None = None, parent: str = ""):
    backend = settings.planner_backend.lower()
    if backend in {"auto", "procot"} and llm is not None:
        return ProCoTPlanner(template, llm, parent or "the parent")
    return RulePlanner(template)
