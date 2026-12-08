"""Web app: the angry-parent simulator (role 1) and the teacher evaluator (role 2).

    streamlit run app.py
"""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from src.anger_meter import LexiconAngerMeter
from src.classifier import get_classifier
from src.config import CONTENT_DIR, ROOT, Settings
from src.evaluator import Evaluator
from src.generator import REWRITER_NAMES_SR
from src.levels import NAMES_SR, band_center, level_for
from src.scenario import list_scenarios, load_scenario
from src.session import Session
from src.strategies import CALMING, ESCALATING, label_name, load_cards, load_relation
from src.teacher_skills import TECHNIQUES_SR
from src.template import ConversationTemplate, fill_slots

st.set_page_config(page_title="Simulator ljutog roditelja", page_icon="📞", layout="wide")
LEVEL_ICON = {1: "🟢", 2: "🟡", 3: "🟠", 4: "🔴", 5: "⛔"}
OUTCOME_SHORT = {"resolved": "dogovor", "hung_up": "prekid", "timeout": "bez dogovora"}
MODES = {"dynamic": "Ljutnja se menja (glavni režim)", "fixed": "Fiksan nivo ljutnje (prva faza)"}


# ---- shared resources -------------------------------------------------------------------------------
@st.cache_resource
def settings() -> Settings:
    return Settings.from_env()


@st.cache_resource
def shared_classifier():
    return get_classifier(settings())


@st.cache_resource
def shared_meter():
    return LexiconAngerMeter()


@st.cache_resource
def template() -> ConversationTemplate:
    return ConversationTemplate.load()


def new_session(scenario_id: str, mode: str, level: int, anger: float, sensitivity: float, goal: str = "") -> None:
    session = Session(scenario_id, settings(), template=template(), classifier=shared_classifier(),
                      meter=shared_meter(), initial_anger=anger, sensitivity=sensitivity, anger_mode=mode,
                      fixed_level=level)
    session.start()
    st.session_state.session = session
    st.session_state.goal = goal


def delta_text(value: float) -> str:
    return f"{value:+.2f}".rstrip("0").rstrip(".")


def anger_label(value: float) -> str:
    level = level_for(value)
    return f"{LEVEL_ICON[level]} {value:.1f}/10 · {NAMES_SR[level]}"


def flags(rec) -> str:
    out = []
    if rec.lost_head:
        out.append("⚠️ izgubili ste glavu")
    elif not rec.mindful:
        out.append("odgovor na napad ili van teme")
    if rec.unsure:
        out.append("nesigurno")
    return " · ".join(out)


# ---- sidebar ----------------------------------------------------------------------------------------
cfg = settings()
scenario_ids = list_scenarios()
titles = {sid: load_scenario(sid).title for sid in scenario_ids}

with st.sidebar:
    st.header("📞 Novi razgovor")
    scenario_id = st.selectbox("Scenario", scenario_ids, format_func=lambda s: titles[s])
    scenario = load_scenario(scenario_id)
    mode = st.radio("Ljutnja roditelja", list(MODES), format_func=MODES.get,
                    index=0 if cfg.anger_mode != "fixed" else 1,
                    help="Glavni režim: ljutnja roditelja raste ili pada po vašim strategijama. Fiksan nivo "
                         "(prva faza razvoja): roditelj je ceo razgovor ljut na istom nivou, a ocenjuje se kako "
                         "se snalazite.")
    if mode == "fixed":
        level = st.select_slider("Ljutnja roditelja (fiksna)", options=[1, 2, 3, 4, 5], value=cfg.fixed_level,
                                 format_func=lambda x: f"{x} {NAMES_SR[x]}")
        anger0, stubborn = band_center(level), False
    else:
        level = cfg.fixed_level
        anger0 = st.slider("Početna ljutnja roditelja", 0.0, 10.0, scenario.initial_anger, 0.5)
        stubborn = st.toggle("Tvrdoglav roditelj (osetljivost 0,5)", value=False)
    if st.button("Započni razgovor", type="primary") or "session" not in st.session_state:
        new_session(scenario_id, mode, level, anger0, 0.5 if stubborn else 1.0)
    st.caption(scenario.description)
    st.divider()
    debug = st.toggle("Prikaži kako agent radi", value=False,
                      help="Vanila rečenica, ciljni i izmereni nivo ljutnje po rečenici, pravilo toka.")
    st.caption(f"Jezički model: {cfg.describe_llm()} · grube rečenice: "
               f"{', '.join(REWRITER_NAMES_SR.get(n, n) for n in st.session_state.session.pipeline.rewriter_names)}"
               f" · sledeći potez: {'ProCoT' if st.session_state.session.planner.name == 'procot' else 'pravila'}")
    for warning in st.session_state.session.warnings:
        st.warning(warning)

session: Session = st.session_state.session
fixed = session.anger_mode == "fixed"
tab_chat, tab_report, tab_cards, tab_alt, tab_about = st.tabs(
    ["💬 Razgovor", "📊 Izveštaj", "🗂️ Kartice", "🎚️ Alternative", "ℹ️ O sistemu"])

# ---- conversation (role 1: angry parent simulator) ----------------------------------------------------
with tab_chat:
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader(session.scenario.title)
        if st.session_state.get("goal"):
            st.info(f"🎯 Cilj vežbe: {st.session_state.goal}")
        st.caption("Razgovor se vodi na engleskom (sadržaj i ESConv su na engleskom).")
        with st.chat_message("roditelj", avatar="😠"):
            st.write(session.opening.text)
            if debug:
                st.caption(f"potez OPEN_COMPLAINT · nivo {session.opening.target_level} → izmereno po rečenicama "
                           f"{session.opening.sentence_levels} · vanila: {session.opening.vanilla}")
        for rec in session.records:
            with st.chat_message("nastavnik", avatar="🧑‍🏫"):
                st.write(rec.teacher_text)
                tags = ", ".join(f"{x} {label_name(x)}" for x in rec.labels)
                change = "" if fixed else f" · ljutnja roditelja {rec.anger_before:.1f} → {rec.anger_after:.1f}"
                st.caption(f"{tags}{change} · vaša ljutnja (najljuća rečenica) {rec.teacher_anger:.1f}"
                           + (f" · {flags(rec)}" if flags(rec) else ""))
            with st.chat_message("roditelj", avatar="😠"):
                st.write(rec.parent_text)
                if debug:
                    st.caption(f"potez {rec.move} (pravilo {rec.policy_rule}, {rec.planner}) · cilj nivo "
                               f"{rec.target_level}, izmereno po rečenicama {rec.parent_sentence_levels} · "
                               f"{rec.rewrite_source}")
                    st.caption(f"vanila ({rec.vanilla_source}): {rec.vanilla}")
                    if rec.thought:
                        st.caption(f"ProCoT: {rec.thought}")

        if session.finished:
            st.success(f"Kraj razgovora: {session.outcome_sr}. Pogledajte karticu Izveštaj.")
        else:
            text = st.chat_input("Vaša replika nastavnika (na engleskom)…")
            if text:
                session.respond(text)
                st.rerun()

    with right:
        if fixed:
            c1, c2 = st.columns(2)
            c1.metric("Ljutnja roditelja", f"nivo {session.fixed_level}", help="Fiksan nivo (prva faza razvoja).")
            c2.metric("Nivo", f"{LEVEL_ICON[session.fixed_level]} {NAMES_SR[session.fixed_level]}")
            rows = [{"rečenica": i, "ljutnja nastavnika": s["anger"]}
                    for i, s in enumerate((s for r in session.records for s in r.teacher_sentences), 1)]
            if rows:
                st.line_chart(pd.DataFrame(rows).set_index("rečenica"), color=["#0e7ec4"], y_label="ljutnja (0-10)")
            st.caption("Ljutnja se meri u svakoj vašoj rečenici. Nivo 4–5, uvreda ili okrivljavanje = izgubili ste "
                       "glavu.")
        else:
            last_delta = session.records[-1].anger_after - session.records[-1].anger_before \
                if session.records else None
            c1, c2 = st.columns(2)
            c1.metric("Ljutnja roditelja", f"{session.anger:.1f}/10",
                      delta=None if last_delta is None else f"{last_delta:+.1f}", delta_color="inverse")
            c2.metric("Nivo", f"{LEVEL_ICON[session.level]} {NAMES_SR[session.level]}")
            st.progress(min(1.0, session.anger / 10), text=anger_label(session.anger))
            curve = pd.DataFrame({
                "roditelj": session.anger_curve,
                "nastavnik": [None] + [r.teacher_anger for r in session.records],
            }, index=pd.Index(range(len(session.anger_curve)), name="replika"))
            st.line_chart(curve, y=["roditelj", "nastavnik"], color=["#c2410c", "#0e7ec4"],
                          y_label="ljutnja (0-10)")
            st.caption("Roditelj: model ljutnje (emocija chatbota). Nastavnik: najljuća rečenica u vašoj replici.")

        st.markdown("**Pritužbe roditelja**")
        for cs in session.complaints:
            status = "✅ rešena" if cs.resolved else ("👂 saslušana" if cs.acknowledged else
                                                       ("❗ otvorena" if cs.raised else "… nije pomenuta"))
            st.write(f"{status} — {cs.complaint.text}")

        if session.records:
            rec = session.records[-1]
            if not fixed:
                st.markdown("**Poslednja replika — šta je promenilo ljutnju**")
                rows = [{"uzrok": f"{src} {label_name(src)}" if src in load_cards() else note, "Δ": delta}
                        for src, delta, note in rec.anger_components]
                if rows:
                    st.dataframe(pd.DataFrame(rows), hide_index=True)
            if rec.off_topic:
                st.warning("Replika nije bila na temi; roditelj vraća razgovor na pritužbu.")
            if rec.lost_head:
                st.error("Izgubili ste glavu: ljutnja u rečenici, uvreda ili okrivljavanje.")
            elif set(rec.labels) & set(ESCALATING):
                st.error("Odgovor na napad (pravila, umanjivanje) zaoštrava razgovor.")

# ---- report (role 2: evaluator) ------------------------------------------------------------------------
with tab_report:
    if not session.records:
        st.info("Izveštaj se pojavljuje posle prve replike nastavnika.")
    else:
        report = session.report()
        top = st.columns(4)
        top[0].metric("Ukupno", f"{report['score']:.0f}/100")
        top[1].metric("Ishod", OUTCOME_SHORT.get(report["outcome"], "u toku"))
        if fixed:
            top[2].metric("Izgubili glavu", f"{len(report['lost_head_turns'])} replika")
            top[3].metric("Nesigurno", f"{len(report['not_confident_turns'])} replika")
        else:
            pa = report["parent_anger"]
            top[2].metric("Ljutnja roditelja", f"{pa['start']:.1f} → {pa['end']:.1f}")
            top[3].metric("Vaša prosečna ljutnja", f"{report['teacher_anger']['mean']:.1f}")
        st.write(report["summary"])
        for item in report["components"].values():
            st.progress(item["points"] / item["max"], text=f"{item['name']}: {item['points']:.1f} / {item['max']}")

        st.markdown("#### Vaše rečenice, jedna po jedna")
        table = [{"replika": s["turn"], "rečenica": s["text"], "ljutnja": s["anger"], "nivo": s["level"],
                  "tehnika": TECHNIQUES_SR.get(s["technique"], ""),
                  "oznake": ", ".join(x for x, on in (("izgubio/la glavu", s["lost_head"]), ("nesigurno", s["hedge"]),
                                                      ("izvinjenje", s["apology"]),
                                                      ("popuštanje", s["capitulation"])) if on)}
                 for s in report["teacher_sentences"]]
        st.dataframe(pd.DataFrame(table), hide_index=True)
        reference = Evaluator.tpcc_reference()
        if reference:
            yours = report["techniques"]
            st.caption("Tehnike po razgovoru (vi / nastavnici u TPCC): " + " · ".join(
                f"{TECHNIQUES_SR[t]} {yours.get(t, 0)} / {reference.get(t, 0)}"
                for t in ("Verbalizing", "Paraphrasing", "Structuring")))

        st.markdown("#### Po replikama")
        for fb in report["turn_feedback"]:
            change = "" if fixed else f" ({fb['delta']:+.1f} → {fb['anger_after']:.1f})"
            title = f"{fb['turn']}. {fb['teacher'][:70]}{change}" + (" ⚠️" if fb["lost_head"] else "")
            with st.expander(title):
                st.write(", ".join(f"{x} {label_name(x)}" for x in fb["labels"])
                         + (f" · faza: {fb['phase']}" if fb["phase"] else ""))
                for note in fb["notes"]:
                    st.write("• " + note)
                if fb["better"]:
                    st.success(f"Može bolje, na primer: “{fb['better']}”")

        order = report["order"]
        if order["checked"]:
            st.markdown("#### Redosled strategija prema ESConv")
            for item in order["checked"]:
                st.write(("✅ " if item["ok"] else "⚠️ ") + f"{item['before']} pre {item['after']}")
        if report["recommendations"]:
            st.markdown("#### Kartice za vežbu")
            for rec in report["recommendations"]:
                st.write(f"**{rec['card']} {rec['name']}** — {rec['reason']}")
        check = report.get("simulator_check") or {}
        if check:
            st.caption(f"Provera simulatora: ciljni nivo ljutnje pogođen u {check['exact_level']:.0%} replika, "
                       f"prosečna greška {check['mean_level_error']} nivoa, odbačeno kandidata: "
                       f"{check['rejected_candidates']}.")
        if cfg.llm_enabled and st.button("Napiši povratnu informaciju (jezički model)"):
            st.write(session.report(llm_narrative=True).get("narrative", ""))
        st.download_button("Preuzmi razgovor i izveštaj (JSON)",
                           json.dumps(session.to_dict(), ensure_ascii=False, indent=2),
                           file_name=f"razgovor_{session.scenario.id}.json", mime="application/json")

# ---- learning cards -------------------------------------------------------------------------------------
with tab_cards:
    cards = load_cards()
    card_id = st.selectbox("Strategija ili veština", list(cards), format_func=lambda c: f"{c} — {cards[c].name}")
    card = cards[card_id]
    kind = {"calming": "smiruje", "escalating": "zaoštrava razgovor", "neutral": "neutralno",
            "skill": "veština nastavnika"}.get(card.kind, card.kind)
    st.markdown(f"### {card_id} {card.name}")
    if card.kind == "skill":
        st.caption(f"{kind} · izvor: {card.reference}")
    else:
        st.caption(f"Uticaj na ljutnju roditelja: Δ {delta_text(card.delta)} ({kind})"
                   + (f"; Δ {delta_text(card.delta_if_anger_above['delta'])} ako je ljutnja > "
                      f"{card.delta_if_anger_above['threshold']:.0f}" if card.delta_if_anger_above else "")
                   + ("; kalibrisano na ESConv" if card.id in CALMING else ""))
    st.markdown(f"**1. Objašnjenje.** {card.definition} {card.explanation}")
    st.markdown(f"**Cilj:** {card.learning_goal}")
    if card.esconv_example:
        st.markdown(f"**2. Primer iz ESConv:** “{card.esconv_example['text']}” "
                    f"<small>({card.esconv_example['ref']})</small>", unsafe_allow_html=True)
    if card.tpcc_example:
        st.markdown(f"**Primer iz TPCC-a (preveden na engleski):** “{card.tpcc_example['text']}” "
                    f"<small>({card.tpcc_example['ref']})</small>", unsafe_allow_html=True)
    st.markdown(f"**Primer u školi:** “{card.school_example}”  \n**Kontraprimer:** “{card.counterexample}”")
    if card.check:
        st.markdown(f"**3. Provera:** {card.check['question']}")
        choice = st.radio("Odgovor", card.check["options"], index=None, key=f"quiz_{card_id}",
                          label_visibility="collapsed")
        if choice is not None:
            if card.check["options"].index(choice) == card.check["answer"]:
                st.success("Tačno. " + card.check["feedback"])
            else:
                st.error("Nije tačno. " + card.check["feedback"])
    if card.practice:
        practice_anger = float(card.practice["anger"])
        st.markdown(f"**4. Vežba sa agentom:** {card.practice['goal']} (ljutnja roditelja: nivo "
                    f"{level_for(practice_anger)})")
        if st.button("Vežbaj ovu strategiju", key=f"practice_{card_id}"):
            new_session(scenario_id, mode, level_for(practice_anger), practice_anger, 1.0, goal=card.practice["goal"])
            st.rerun()
    st.caption("5. Povratna informacija: izveštaj posle razgovora (kartica Izveštaj).")

# ---- conversation template: alternatives at every anger level ---------------------------------------------
with tab_alt:
    st.markdown("Isti potez roditelja (isti sadržaj) na svakom nivou ljutnje: **smernice → vanila rečenica → "
                "gruba rečenica → provera svake rečenice**. Vanila rečenicu možete i sami da napišete.")
    tpl = template()
    move_name = st.selectbox("Potez roditelja", list(tpl.moves),
                             format_func=lambda m: f"{m} — {tpl.moves[m].intent}")
    move = tpl.move(move_name)
    slots = session.slots()
    st.caption(f"Smernica za jezički model: {fill_slots(move.guidelines, slots)} · "
               f"dozvoljeni nivoi ljutnje: {move.levels[0]}–{move.levels[1]}")
    default_vanilla = fill_slots(move.vanilla[0], slots) if move.vanilla else ""
    vanilla = st.text_area("Vanila rečenica", default_vanilla, key=f"vanilla_{move_name}_{session.scenario.id}")
    if st.button("Generiši alternative", type="primary"):
        results = session.pipeline.alternatives(move_name, slots, vanilla=vanilla.strip() or None)
        for r in results:
            st.markdown(f"{LEVEL_ICON[r.target_level]} **{r.target_level} {NAMES_SR[r.target_level]}** "
                        f"<small>(izmereno po rečenicama: {r.sentence_levels} · {r.source})</small>  \n{r.text}",
                        unsafe_allow_html=True)
        with st.expander("Svi kandidati i razlozi odbacivanja"):
            for r in results:
                st.markdown(f"**Nivo {r.target_level}**")
                for c in r.candidates:
                    mark = "✅" if c.acceptable else "❌"
                    st.write(f"{mark} [{c.source}, izmereno {c.sentence_levels}] {c.text} {' '.join(c.notes)}")

# ---- about -----------------------------------------------------------------------------------------------
with tab_about:
    diagram = ROOT / "docs" / "dijagrami" / "arhitektura_simulatora.png"
    if diagram.exists():
        st.image(str(diagram), caption="Arhitektura: tok i sadržaj → emocija chatbota → merenje ljutnje nastavnika")
    st.markdown("""
**Uloga 1 — simulator ljutog roditelja.** Ljutnja roditelja je broj od 0 do 10 koji računa model ljutnje: svaka
strategija nastavnika menja ljutnju za svoj Δ (vrednosti proverene na podacima iz ESConv-a), a ljutit ton
nastavnika, skretanje sa teme i ignorisanje pritužbe je podižu. Obrazac razgovora (ili jezički model, ProCoT) bira
sledeći potez, a scenario daje činjenice; treći scenario je konkretna situacija iz korpusa TPCC, prevedena na
engleski. Rečenica nastaje u dva koraka: jezički model po grubim smernicama piše neutralnu (vanila) rečenicu, a
zatim je prepisuje u grubu rečenicu za zadati nivo ljutnje. Svaka rečenica se meri meračem ljutnje i proverava
filterom za bezbednost i proverom fokusa. Bez jezičkog modela sve radi sa šablonima i pravilima.

**Uloga 2 — evaluator.** Meri ljutnju u svakoj rečenici nastavnika, prepoznaje strategije (S1–S8 iz ESConv,
A1–A3 eskalirajuće) i tehnike (iz TPCC) i ocenjuje: ishod, smanjenje ljutnje roditelja, smirenost (da li je
nastavnik izgubio glavu), samopouzdanje, izbor strategija, tok razgovora i fokus. Fiksan nivo ljutnje (prva faza
razvoja) ostaje kao opcija za vežbu na jednom nivou; tada se ocenjuje samo snalaženje nastavnika.

Pregled skupova podataka, modela i veza među njima: PREGLED_SISTEMA.md.
""")
    relation = load_relation()
    if relation.get("edges"):
        st.caption("ESConv relacija „obično dolazi pre“ (≥ 70%): " +
                   ", ".join(f"{a}→{b}" for a, b in relation["edges"]))
    metrics_path = CONTENT_DIR / "esconv" / "classifier_metrics.json"
    if metrics_path.exists():
        m = json.loads(metrics_path.read_text(encoding="utf-8"))
        st.caption(f"ESConv klasifikator strategija: tačnost {m['esconv_test_accuracy']}, "
                   f"makro-F1 {m['esconv_test_macro_f1']} (izdvojeni razgovori).")
    with st.expander("Podešavanja (.env)"):
        st.json(cfg.public_dict())
