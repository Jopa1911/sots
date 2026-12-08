import json

from src.anger_meter import LexiconAngerMeter
from src.classifier import RuleClassifier
from src.llm import ScriptedLLM
from src.planner import ProCoTPlanner, RulePlanner
from src.session import Session
from src.simulate import LLMTeacher, export_sentences, play
from src.teacher_skills import TeacherSkills


def analyse(text, labels=None, turn=2):
    skills = TeacherSkills(RuleClassifier())
    reading = LexiconAngerMeter().measure(text)
    labels = labels if labels is not None else RuleClassifier().classify(text).labels
    return skills.analyse(reading, labels, off_topic=False, turn=turn)


def test_skills_per_sentence():
    calm = analyse("Let's first go through what happened on the test. I can hear how worried you are.")
    assert calm.mindful and calm.confident and not calm.lost_head
    assert {"Structuring", "Verbalizing"} <= set(calm.techniques)
    unsure = analyse("I'm not sure, maybe the test was too hard. I'm so sorry.")
    assert unsure.unsure and not unsure.confident
    angry = analyse("This is absolutely ridiculous! I am sick and tired of you!")
    assert angry.lost_head and not angry.mindful
    blame = analyse("Luka simply doesn't study enough.")
    assert blame.lost_head


def test_procot_planner_picks_an_allowed_move(template):
    state = {"turn": 3, "outcome": None, "off_topic": False, "anger": 5.0, "strategies": ["S1"],
             "last_strategy": "S1", "proposal": "none", "open_complaints": 2, "unraised_complaints": 1,
             "main_acknowledged": True, "details_left": 2, "details_revealed": 1, "hidden_need_revealed": False,
             "ignored": 0, "lost_head": False}
    options = [m for m, _ in template.candidate_moves(state, "fixed")]
    assert options[0] == RulePlanner(template).plan(state, "fixed").move and len(options) > 1
    llm = ScriptedLLM([json.dumps({"thought": "The main complaint is heard; raise the second one.",
                                   "move": options[1]})])
    plan = ProCoTPlanner(template, llm).plan(state, "fixed", [], "grade is unfair")
    assert plan.source == "procot" and plan.move == options[1] and plan.thought
    bad = ProCoTPlanner(template, ScriptedLLM(['{"move": "SING_A_SONG"}'])).plan(state, "fixed", [], "")
    assert bad.move == options[0] and bad.source == "procot-rules"
    opening = ProCoTPlanner(template, ScriptedLLM([])).plan(dict(state, turn=0), "fixed", [], "")
    assert opening.move == "OPEN_COMPLAINT"


def test_llm_teacher_agent_and_sentence_export(settings, tmp_path):
    session = Session("bad_grade", settings)
    llm = ScriptedLLM(["I can hear that you are upset about the grade. What happened?",
                       "This is ridiculous! Stop shouting at me!"])
    agent = LLMTeacher(llm, session.scenario, "lost_head", level=4)
    play(session, [agent.reply, agent.reply], "agent", verbose=False)
    assert "level 4 of 5" in llm.calls[0][0] and len(session.records) == 2
    path = tmp_path / "sentences.jsonl"
    count = export_sentences(session, path, "agent_lost_head", intended_level=4)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert count == len(rows) and {r["speaker"] for r in rows} == {"teacher", "parent"}
    assert all(r["intended_level"] == 4 for r in rows if r["speaker"] == "teacher")


def test_llm_classifier_labels_every_sentence_and_tracks_complaints(settings):
    import dataclasses
    import json as _json

    from src.classifier import LLMClassifier, RuleClassifier, get_classifier
    from src.llm import ScriptedLLM

    reply = _json.dumps({"sentences": [{"n": 1, "labels": ["S3"], "technique": "Verbalizing"},
                                       {"n": 2, "labels": ["S6"], "technique": ""}],
                         "complaints": {"unfair_grade": "proposal", "made_up": "proposal"}})
    llm = ScriptedLLM(lambda system, messages: reply)
    auto = dataclasses.replace(settings, classifier_backend="auto")
    assert isinstance(get_classifier(auto, llm), LLMClassifier)              # "auto" uses the language model
    assert not isinstance(get_classifier(auto, None), LLMClassifier)         # without one: rules (+ ESConv)
    session = Session("bad_grade", settings, llm=llm, classifier=LLMClassifier(llm, RuleClassifier()))
    session.start()
    calls = len(llm.calls)
    rec = session.respond("I can hear how upset you are. Let's go through the test together tomorrow.")
    classifier_calls = [c for c in llm.calls[calls:] if "sentence by sentence" in c[0]]
    assert len(classifier_calls) == 1                                        # one call for the whole turn
    assert "unfair_grade" in classifier_calls[0][0] and "technique Verbalizing" in classifier_calls[0][0]
    assert set(rec.labels) == {"S3", "S6"} and rec.classifier_source == "llm"
    # the model's technique first; where it gives none, the rules may still find one ("let's go through")
    assert [s["technique"] for s in rec.teacher_sentences] == ["Verbalizing", "Structuring"]
    assert rec.proposal in {"accepted", "rejected"}                         # the model's "proposal" is used
    broken = LLMClassifier(ScriptedLLM(["not json"]), RuleClassifier())
    assert broken.classify("Rules are rules.").labels == ["A1"]              # falls back to the rules
