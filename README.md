# AI agent za vežbanje zahtevnih razgovora

**Projekat 6 — AI konverzacioni agent za simulaciju razgovora u obrazovnom okruženju**

**Trenutna faza:** 🟡 Faza 2 — prototip · **Pregled sistema:** [PREGLED_SISTEMA.md](PREGLED_SISTEMA.md) · **Istraživački dnevnik:** [DNEVNIK.md](DNEVNIK.md) · **Dijagram:** [DIJAGRAM.drawio.svg](DIJAGRAM.drawio.svg) · **Rad:** [PDF](docs/rad/projekat6_rad.pdf)

Prototip ima dve uloge: **simulator ljutog roditelja** i **evaluator**, koji posle razgovora ocenjuje kako je nastavnik reagovao. Ljutnja roditelja (0–10) raste ili pada po strategijama nastavnika; vrednosti uticaja proverene su na podacima iz skupa ESConv. Ljutnja se meri u svakoj rečenici, i roditelja i nastavnika. Evaluator ocenjuje ishod, smanjenje ljutnje roditelja i kako se nastavnik snalazi: da li je izgubio glavu, da li deluje sigurno, koje strategije koristi i da li razgovor prolazi faze iz korpusa TPCC. Tri scenarija: jedinica iz matematike, dete nije pušteno na ekskurziju i dete nema dovoljno dobre ocene za gimnaziju (konkretna situacija iz TPCC-a, prevedena na engleski). Razgovor se vodi na engleskom. Jezički model razume rečenice nastavnika i piše roditeljeve; bez njega sve radi sa pravilima i šablonima, bez interneta. Šta je od čega napravljeno opisano je u [PREGLED_SISTEMA.md](PREGLED_SISTEMA.md).

## Pokretanje

```bash
python -m venv .venv
source .venv/Scripts/activate      # Windows (Git Bash); Linux i macOS: source .venv/bin/activate
pip install -r requirements.txt

streamlit run app.py               # web aplikacija: razgovor, izveštaj, kartice, alternative
python -m src.cli --debug          # razgovor u terminalu (--scenario school_transition, --anger 8)
python -m src.simulate             # simulirani nastavnici (--scenario ..., --random 100)
python -m src.alternatives         # isti potez roditelja na nivoima ljutnje 1–5
python -m pytest                   # testovi
```

Fiksan nivo ljutnje (prva faza razvoja) i dalje može da se uključi: `--mode fixed --level 4` ili u aplikaciji.

Jezički model je opcion: kopirati `.env.example` u `.env` i upisati provajdera, model i ključ. Tada jezički model čita svaku rečenicu nastavnika, sledeći potez bira ProCoT, a roditeljeve rečenice piše jezički model; nastavnika može da igra agent (`python -m src.simulate --llm-teacher lost_head --teacher-level 4`). Podaci, provere i modeli prave se skriptama iz `data/`:

```bash
python data/download_esconv.py && python data/build_esconv_resources.py && python data/train_strategy_classifier.py
python data/calibrate_anger_model.py      # Δ strategija proverene na ESConv-u (olakšanje emocija)
python data/download_rewrite_datasets.py && python data/build_rewrite_pairs.py
python data/calibrate_meter.py            # skala merača ljutnje po rečenici (unakrsna provera)
python data/train_sentence_anger.py       # merač na ljudskim oznakama iz GoEmotions (METER_BACKEND=trained)
python data/analyze_tpcc.py               # faze i tehnike nastavnika iz korpusa TPCC
python data/check_tpcc_sample.py          # tehnike i ljutnja na rečenicama iz TPCC-a prevedenim na engleski
python data/translate_tpcc_sample.py      # provera prevedenih rečenica prema oznakama TPCC-a (--llm: novi prevod)
python data/train_rewriter.py --dry-run   # model za grube rečenice (za obuku: GPU i requirements-optional.txt)
```

## Struktura repozitorijuma

```
├── README.md
├── PREGLED_SISTEMA.md    skupovi podataka, modeli i kako su povezani
├── DNEVNIK.md            istraživački dnevnik projekta
├── DIJAGRAM.drawio.svg   dijagram simulatora (draw.io): od vanila rečenice do ljute
├── app.py                web aplikacija (Streamlit)
├── src/                  kod agenta: tok, ljutnja, generisanje, merenje po rečenici, fokus, evaluator
├── content/              scenariji, obrazac razgovora, kartice, parovi, rečnik ljutnje, prevedeni uzorak TPCC-a
├── data/                 skripte za preuzimanje i pripremu podataka, provere i obuku modela
├── evaluation/           upitnici i analiza pilot-studije
├── tests/                automatski testovi
└── docs/
    ├── rad/              glavni dokument: motivacija, srodna istraživanja, rešenje, rezultati
    └── dijagrami/        slike za dnevnik i rad (i skripte koje ih prave)
```
