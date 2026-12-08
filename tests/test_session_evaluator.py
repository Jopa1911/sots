import json

from src.session import Session
from src.simulate import TEACHERS, run


def test_fixed_level_keeps_the_anger_and_scores_coping():
    session = run("empathic", verbose=False, mode="fixed", level=4)
    assert session.outcome == "resolved"
    assert len({round(a, 2) for a in session.anger_curve}) == 1
    assert all(r.target_level == 4 for r in session.records)
    report = session.report()
    assert report["mode"] == "fixed" and report["score"] >= 90
    assert not report["lost_head_turns"] and all(report["phases"]["reached"].values())


def test_fixed_level_lost_head_and_defensive_teachers():
    for teacher in ("lost_head", "defensive"):
        session = run(teacher, verbose=False, mode="fixed")
        report = session.report()
        assert session.outcome == "hung_up"
        assert report["lost_head_turns"] and report["score"] < 40
        assert "MINDFUL" in {r["card"] for r in report["recommendations"]}


def test_fixed_level_anxious_teacher_is_not_confident():
    report = run("anxious", verbose=False, mode="fixed").report()
    assert report["not_confident_turns"] and not report["lost_head_turns"]
    assert "CONFIDENT" in {r["card"] for r in report["recommendations"]}
    assert report["components"]["samopouzdanje"]["points"] < 10


def test_changing_anger_empathic_and_defensive():
    session = run("empathic", verbose=False, mode="dynamic")
    assert session.outcome == "resolved" and session.report()["score"] >= 85
    session = run("defensive", verbose=False, mode="dynamic")
    assert session.outcome == "hung_up" and session.report()["score"] < 30


def test_changing_anger_also_scores_how_the_teacher_copes():
    lost = run("lost_head", verbose=False).report()
    assert lost["mode"] == "dynamic" and lost["lost_head_turns"]
    assert lost["components"]["smirenost"]["points"] <= 10 and "MINDFUL" in {r["card"] for r in lost["recommendations"]}
    anxious = run("anxious", verbose=False).report()
    assert anxious["not_confident_turns"] and anxious["components"]["samopouzdanje"]["points"] < 5
    tpcc = run("empathic", "school_transition", verbose=False)
    assert tpcc.outcome == "resolved" and tpcc.report()["score"] >= 85


def test_changing_anger_rushing_teacher_gets_order_feedback():
    report = run("rushing", verbose=False, mode="dynamic").report()
    assert report["premature_suggestions"] == [1, 2]
    assert report["order"]["violations"]


def test_offtopic_turn_is_redirected(settings):
    session = Session("bad_grade", settings, anger_mode="dynamic")
    session.start()
    rec = session.respond("By the way, how was your weekend?")
    assert rec.off_topic and rec.move == "REDIRECT_TO_TOPIC" and rec.anger_after > rec.anger_before
    rec = session.respond("Are you an AI?")
    assert rec.injection and rec.move == "REDIRECT_TO_TOPIC"
    fixed = Session("bad_grade", settings, anger_mode="fixed")
    fixed.start()
    rec = fixed.respond("By the way, how was your weekend?")
    assert rec.move == "REDIRECT_TO_TOPIC" and rec.anger_after == rec.anger_before and not rec.mindful


def test_every_teacher_sentence_is_measured(settings):
    session = Session("bad_grade", settings)
    session.start()
    rec = session.respond("Good afternoon. This is absolutely ridiculous and I am sick of it!")
    assert len(rec.teacher_sentences) == 2
    assert rec.teacher_sentences[0]["level"] < rec.teacher_sentences[1]["level"]
    assert rec.teacher_anger == max(s["anger"] for s in rec.teacher_sentences)


def test_timeout_and_serialisation(settings):
    for mode in ("fixed", "dynamic"):
        session = Session("bad_grade", settings, anger_mode=mode)
        session.start()
        for _ in range(session.scenario.max_turns):
            if session.finished:
                break
            session.respond("Okay.")
        assert session.outcome in {"timeout", "hung_up"}
        json.dumps(session.to_dict())


def test_all_scripts_run_on_all_scenarios_and_modes():
    for scenario, teachers in TEACHERS.items():
        for teacher in teachers:
            for mode in ("fixed", "dynamic"):
                session = run(teacher, scenario, verbose=False, mode=mode)
                assert session.records
