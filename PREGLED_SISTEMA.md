# Pregled sistema: skupovi podataka, modeli i kako su povezani

Ovaj dokument na jednom mestu objašnjava od čega je agent napravljen: koji skup podataka služi za šta, šta radi jezički model, šta je obučeno, šta su pravila i kako se ljutnja roditelja menja. Detalji i svi rezultati su u [DNEVNIK.md](DNEVNIK.md), a slika celog sistema u [DIJAGRAM.drawio.svg](DIJAGRAM.drawio.svg).

## 1. Ukratko

Agent ima dve uloge: **simulira ljutog roditelja** koji telefonom zove nastavnika i **posle razgovora ocenjuje nastavnika**. Ljutnja roditelja je broj od 0 do 10 koji se menja posle svake replike nastavnika: smiruje se kada nastavnik sluša, imenuje emociju i nudi rešenje u pravom trenutku, a raste kada se poziva na pravila, umanjuje problem, okrivljuje ili i sam postane ljut.

Podela posla je jednostavna:

- **jezički model** radi sve što traži razumevanje ili pisanje jezika: čita rečenice nastavnika, planira sledeći potez roditelja i piše roditeljeve rečenice;
- **model ljutnje** (pravila sa vrednostima Δ proverenim na podacima iz ESConv-a) računa broj ljutnje, da bi ljutnja bila predvidiva i da bi nastavnik dobio objašnjenje zašto je porasla ili pala;
- **merač ljutnje** meri svaku rečenicu (i roditelja i nastavnika);
- **evaluator** posle razgovora računa ocenu po pravilima.

Bez jezičkog modela sve radi i dalje, bez interneta: rečenice nastavnika čitaju pravila i mali klasifikator obučen na ESConv-u, a roditeljeve rečenice nastaju iz šablona i pravila.

## 2. Ceo postupak, korak po korak

Razgovor ima korake 0–13. Koraci 0 i 1 su početak, koraci 2–12 ponavljaju se za svaku repliku nastavnika, a korak 13 dolazi posle razgovora. Brojevi koraka nisu isti kao brojevi čvorova na Slici 1 u DNEVNIK-u i u [DIJAGRAM.drawio.svg](DIJAGRAM.drawio.svg): tamo su numerisani svi delovi sistema, a ovde redosled jednog razgovora.

```mermaid
flowchart TD
    K0["Korak 0: scenario i početna ljutnja"] --> K1["Korak 1: roditelj otvara razgovor"]
    K1 --> K2["Korak 2: replika nastavnika"]
    K2 --> K3["Korak 3: strategije u svakoj rečenici"]
    K3 --> K4["Korak 4: provera fokusa"]
    K4 --> K5["Korak 5: ljutnja nastavnika"]
    K5 --> K6["Korak 6: pritužbe"]
    K6 --> K7["Korak 7: model ljutnje"]
    K7 --> K8{"Korak 8: kraj razgovora?"}
    K8 -->|ne| K9["Korak 9: sledeći potez roditelja"]
    K9 --> K10["Korak 10: vanila rečenica"]
    K10 --> K11["Korak 11: gruba rečenica"]
    K11 --> K12["Korak 12: provera pre slanja"]
    K12 -->|roditelj odgovara| K2
    K8 -->|da| K13["Korak 13: evaluator"]

    classDef jm fill:#eeedfe,stroke:#534ab7,color:#3c3489
    classDef pr fill:#e1f5ee,stroke:#0f6e56,color:#085041
    classDef ko fill:#f1efe8,stroke:#5f5e5a,color:#444441
    class K1,K3,K6,K9,K10,K11 jm
    class K4,K5,K7,K8,K12,K13 pr
    class K0,K2 ko
```

*Ljubičasto: jezički model (bez njega rade pravila i šabloni). Zeleno: pravila, formula i rečnik. Sivo: korisnik.*

| Korak | Šta se dešava | Ko to radi | Skup podataka i šta se iz njega koristi |
|---|---|---|---|
| 0. Scenario i početna ljutnja | izbor scenarija (činjenice, pritužbe, skrivena briga), početne ljutnje 0–10 i osetljivosti roditelja; može i fiksni nivo 1–5 | korisnik, pre razgovora | TPCC: činjenice jedne situacije, prevedene na engleski, za treći scenario |
| 1. Roditelj otvara razgovor | prva replika roditelja sa glavnom pritužbom | potez bira obrazac, rečenicu pišu koraci 10–12 | isto kao u koracima 10–12 |
| 2. Replika nastavnika | korisnik piše šta nastavnik kaže | korisnik | — |
| 3. Strategije u svakoj rečenici | za svaku rečenicu: strategija S1–S8, ponašanje A1–A3 i tehnika iz TPCC-a | jezički model, jedan poziv po replici; bez njega pravila i klasifikator obučen na ESConv-u (A1–A3 iz pravila uvek ostaju) | ESConv: rečenice kao primeri u promptu, a rečenice sa oznakama za obuku klasifikatora; TPCC: prevedene rečenice kao primeri; naše 44 rečenice nastavnika za proveru pravila |
| 4. Provera fokusa | da li je replika na temi i da li je pokušaj izlaska iz uloge (tada ljutnja +0,5) | pravila i ključne reči scenarija | — |
| 5. Ljutnja nastavnika | merač meri svaku rečenicu nastavnika (replika je ljuta koliko i njena najljuća rečenica); ljutit ton podiže ljutnju roditelja i ulazi u ocenu smirenosti | rečnik ljutnje i znaci (uzvičnik, velika slova, optužbe, pretnje) | naši parovi (skala merača); GoEmotions: rečenice sa oznakama ljudi za proveru rečnika (i za opcioni obučeni merač) |
| 6. Pritužbe | da li je pritužba saslušana i da li je rešena konkretnim predlogom | jezički model (iz istog poziva kao korak 3); bez njega ključne reči scenarija | — |
| 7. Model ljutnje | ljutnja + Σ Δ, najviše ±2 po potezu (odeljak 5); sa fiksnim nivoom ovaj korak se preskače | formula | ESConv: ocene olakšanja i udeo strategija u razgovoru, za vrednosti Δ (tekst rečenica se ne koristi) |
| 8. Kraj razgovora? | dogovor (sve pritužbe rešene i ljutnja ≤ 3), prekid (ljutnja ≥ 9 dva poteza zaredom) ili 16 replika; sa fiksnim nivoom prekid posle dve eskalacije nastavnika zaredom | pravila | — |
| 9. Sledeći potez roditelja | jedan od 20 poteza obrasca, npr. odgovor novom činjenicom, odbijanje preranog predloga, skrivena briga, pretnja direktorom | ProCoT (jezički model bira samo među dozvoljenim potezima); bez njega 24 pravila toka | — (ProCoT je metod iz rada, ne skup podataka) |
| 10. Vanila rečenica | neutralna rečenica, samo sadržaj, bez emocija | jezički model; bez njega rečenica iz obrasca | činjenice iz scenarija |
| 11. Gruba rečenica | vanila rečenica se poredi (TF-IDF) sa neutralnim stranama parova; najsličniji parovi i naši primeri za ciljni nivo idu u prompt, a jezički model piše nekoliko verzija za ciljni nivo | jezički model; bez njega pravila iz obrasca („not fair“ → „completely unfair“) | naših 11 rečenica u pet nivoa; ParaDetox i APPDIA: 65 filtriranih parova (pravi ih `data/build_rewrite_pairs.py`; bez toga se koriste samo naši primeri) |
| 12. Provera pre slanja | bira se verzija čiji je izmereni nivo najbliži ciljnom, a odbacuju se uvredljive i one van teme; roditelj odgovara i sledi korak 2 | merač, bezbednosni filter, provera fokusa | rečnik (proveren na GoEmotions-u); EmoWOZ: samo šema „nezadovoljan“ / „uvredljiv“ |
| 13. Evaluator | ocena 0–100, krive ljutnje, objašnjenje svake replike i preporučene kartice | pravila | ESConv: redosled strategija iz oznaka i primeri na karticama; TPCC: faze iz oznaka i prevedeni primeri; IMBUE: definicije smirenosti i samopouzdanja |

Jezički model radi u koracima 1, 3, 6, 9, 10 i 11. Broj ljutnje računa formula u koraku 7, a ljutnju i nastavnika i roditelja meri rečnik u koracima 5 i 12.

## 3. Skupovi podataka i radovi: šta je za šta

| Izvor | Jezik | Šta sadrži | Šta smo uzeli i kako | Gde u projektu |
|---|---|---|---|---|
| **ESConv** (Liu et al., 2021) | engleski | 1.300 razgovora emocionalne podrške; strategija svake replike pomagača; ocene intenziteta emocije pre i posle i ocene pomoći tokom razgovora | **obuka** klasifikatora strategija (TF-IDF i logistička regresija); relacija redosleda strategija za evaluator; **kalibracija Δ** u modelu ljutnje; primeri na karticama i u promptu jezičkog modela | `data/build_esconv_resources.py`, `data/train_strategy_classifier.py`, `data/calibrate_anger_model.py`, `content/esconv/` |
| **TPCC** (Hallmen et al., 2026) | nemački, **preveden na engleski** | 59 savetodavnih razgovora nastavnika i roditelja; faza i tehnika nastavnika za svaku rečenicu | statistike faza i tehnika za ocenu toka; 214 rečenica prevedenih na engleski za **proveru** prepoznavanja tehnika i kao primeri; **konkretna situacija** za treći scenario | `data/analyze_tpcc.py`, `content/tpcc/`, `data/translate_tpcc_sample.py`, `data/check_tpcc_sample.py`, `content/scenarios/school_transition.yaml` |
| **ParaDetox** (Logacheva et al., 2022) | engleski | 19.743 para „uvredljivo → neutralno“ | okrenuti i filtrirani parovi „neutralno → grubo“ (57); **primeri** za jezički model koji prepisuje rečenicu | `data/build_rewrite_pairs.py` |
| **APPDIA** (Atwell et al., 2022) | engleski | 1.981 par komentara i njihovih neuvredljivih verzija | isto (8 parova) | `data/build_rewrite_pairs.py` |
| **GoEmotions** (Demszky et al., 2020) | engleski | 58 hiljada komentara sa 27 emocija | **nezavisna provera** merača po rečenici; opcioni merač **obučen** po rečenici | `data/train_sentence_anger.py`, `content/goemotions/` |
| **IMBUE** (Lin et al., 2024) | rad | okvir DEAR MAN, stanja uma *mindful* i *confident* | definicije za ocenu smirenosti i samopouzdanja; kartice MINDFUL i CONFIDENT | `src/teacher_skills.py`, `src/evaluator.py` |
| **Rehearsal / IRP** (Shaikh et al., 2024) | rad | okvir Interests–Rights–Power | A1 = Rights (pravila), A3 = Power (pretnja, okrivljavanje); njihovi Δ | `content/classifier_patterns.yaml`, kartice |
| **Deng et al.** (2023a) i **ProCoT** (2023b) | radovi | proaktivni dijalog; prompt koji planira sledeći korak ka cilju | roditelj kao sagovornik sa ciljem; planer sledećeg poteza | `src/planner.py` |
| **EmoWOZ** (Feng et al., 2022) i **EmoUS** (Lin et al., 2023) | engleski | 83 hiljade replika korisnika sa 7 emocija; simulator korisnika koji uz ponašanje generiše i emociju | šema: roditelj sme da bude nezadovoljan i grub, ali ne uvredljiv; ideja da emocija simuliranog korisnika zavisi od ponašanja sistema | `src/safety.py` (granica uvredljivosti) |
| **EmoTwiCS** (Labat et al., 2024) | holandski | putanje emocija korisnika u razgovorima korisničke podrške | samo ideja putanje ljutnje; podaci nisu korišćeni | — |
| **VADER** (Hutto i Gilbert, 2014) | engleski rečnik | sentiment rečenice | beleži sentiment vanila i grube rečenice; samo informacija | `src/sentiment.py` |

**Šta je prevedeno.** Jedini strani skup koji koristimo kao podatke je TPCC (nemački). U projektu nema nemačkog teksta: statistike koriste samo oznake (koje su u TPCC-u već na engleskom), 214 rečenica je prevedeno na engleski jezičkim modelom (`content/tpcc/translated_sample.yaml`), a situacija za treći scenario je prevedena i prilagođena telefonskom razgovoru. Skripta `data/translate_tpcc_sample.py` proverava da svaka prevedena rečenica postoji u TPCC-u i da se govornik, faza i tehnika slažu sa oznakama anotatora (slažu se sve), a sa `--llm` iste rečenice ponovo prevodi jezičkim modelom iz `.env`. Prevodi i prilagođeni scenario imaju istu licencu kao TPCC (CC BY-NC-SA 4.0). EmoTwiCS (holandski) nije korišćen kao podaci. Svi ostali skupovi su na engleskom.

## 4. Modeli: šta je jezički model, šta je obučeno, a šta su pravila

| Komponenta | Glavni način | Rezerva bez interneta | Obučeno na | Zašto ovako |
|---|---|---|---|---|
| Razumevanje rečenica nastavnika (`src/classifier.py`) | jezički model, jedan poziv po replici, oznaka za svaku rečenicu | pravila + klasifikator (TF-IDF i logistička regresija) | klasifikator: ESConv | jezički model razume i formulacije koje pravila ne pokrivaju; pravila uvek zadržavaju A1–A3 |
| Model ljutnje (`src/anger_model.py`) | pravila: ljutnja + Σ Δ | isto | Δ: teorija + olakšanje emocija u ESConv-u | ljutnja mora biti predvidiva i objašnjiva; ista replika uvek ima isti uticaj |
| Planer poteza (`src/planner.py`) | ProCoT (jezički model) | 24 pravila toka | — | model planira, ali bira samo dozvoljene poteze, pa razgovor ne izlazi iz obrasca |
| Vanila rečenica (`src/generator.py`) | jezički model | šablon iz obrasca | — | sadržaj po grubim smernicama i činjenicama scenarija |
| Gruba rečenica (`src/generator.py`) | jezički model sa primerima parova | pravila po nivou | primeri: naši parovi, ParaDetox, APPDIA | za obuku sopstvenog modela nema dovoljno parova ni GPU-a; seq2seq model je pripremljen za kasnije |
| Merač ljutnje (`src/anger_meter.py`) | rečnik ljutnje po rečenici | isto | opcija: model obučen na GoEmotions | rečnik je najbolji na školskim rečenicama (81% tačan nivo); model obučen na Reddit komentarima se ne prenosi |
| Ocena (`src/evaluator.py`) | pravila | isto | relacija iz ESConv-a, faze iz TPCC-a | ocena mora biti ista za isti razgovor |
| Nastavnik agent (`src/simulate.py`) | jezički model sa personom i nivoom ljutnje | skriptovani nastavnici | — | testiranje i rečenice sa poznatim nivoom ljutnje za kasniju obuku merača |

## 5. Kako se menja ljutnja roditelja

```
ljutnja(t+1) = ograniči(ljutnja(t) + ograniči(osetljivost × ΣΔ, −2, +2), 0, 10)
```

| Strategija ili ponašanje | Δ iz teorije | Δ iz podataka (ESConv) | Δ koji koristimo |
|---|---|---|---|
| S1 Question | −0,5 | −0,55 | −0,5 |
| S2 Restatement or Paraphrasing | −1,0 | −0,55 | −0,75 |
| S3 Reflection of feelings | −1,5 | −1,5 | −1,5 |
| S4 Self-disclosure | 0 | −0,5 | −0,25 |
| S5 Affirmation and Reassurance | −1,0 | −1,24 | −1,0 |
| S6 Providing Suggestions, ljutnja ≤ 5 | −1,0 | −0,2 | −0,5 |
| S6 Providing Suggestions, ljutnja > 5 | +0,5 | — | +0,5 |
| S7 Information | −0,5 | −0,59 | −0,5 |
| S8 Others | 0 | 0 (osnova) | 0 |
| A1 pozivanje na pravila / A2 umanjivanje / A3 pretnja, okrivljavanje | +1,0 / +1,5 / +2,0 | — (nema ih u ESConv-u) | +1,0 / +1,5 / +2,0 |

Kako su dobijeni podaci u srednjoj koloni: u 1.150 razgovora ESConv-a osoba kojoj se pomaže ocenila je intenzitet negativne emocije pre i posle razgovora (prosečno olakšanje 1,99 na skali 1–5). Olakšanje je regresirano na udeo svake strategije u razgovoru; efekat imenovanja emocije (S3) preslikan je na −1,5, a ostale strategije srazmerno. Pouzdano se razlikuju od nule samo S3 i S5, pa je korišćena vrednost sredina teorije i podataka, zaokružena na 0,25 (`data/calibrate_anger_model.py`, `content/esconv/strategy_effects.json`).

Pored strategija, ljutnju podižu: ljutnja u tonu nastavnika (+0,5 od 5/10, +1,0 od 7/10), skretanje sa teme (+0,5) i pritužba ignorisana tri poteza zaredom (+0,5). Ako ista replika ima i umirujuću i eskalirajuću strategiju („I understand, but rules are rules“), umirujući deo se računa upola. Tvrdoglav roditelj ima osetljivost 0,5.

**Fiksan nivo ljutnje.** U prvoj fazi razvoja, po savetu profesora, ljutnja je bila fiksna (nivo 1–5 ceo razgovor), a ocenjivalo se samo kako se nastavnik snalazi. Taj režim ostao je kao opcija za vežbu na jednom nivou (`ANGER_MODE=fixed`), a ocena snalaženja (smirenost, samopouzdanje, faze) sada je deo glavne ocene.

## 6. Jezički model ili obuka: odluka

- **Jezički model** se koristi za razumevanje i pisanje jezika: razumevanje rečenica nastavnika, planiranje poteza (ProCoT), vanila i gruba rečenica, nastavnik agent. To je lakše i sigurnije od obuke sopstvenog modela, jer za obuku nemamo dovoljno parova ni GPU, a provera svake rečenice (merač, bezbednost, fokus) drži jezički model u ulozi i na zadatom nivou ljutnje.
- **Broj ljutnje ne određuje jezički model**, već model ljutnje sa vrednostima Δ proverenim na podacima: tako je ljutnja ista za istu repliku i nastavnik dobija objašnjenje svake promene.
- **Merenje ljutnje** radi rečnik po rečenici, jer je brz, uvek daje isti rezultat i na školskim rečenicama je bolji od modela obučenog na GoEmotions-u.
- **Kad bude obuke, uvek po rečenici**, a ne po celom razgovoru: podatke daju nastavnik agent (rečenice sa poznatim nivoom ljutnje), generisane alternative i transkripti pilot-studije.

## 7. Gde su rezultati

| Skripta | Izlaz | Šta pokazuje |
|---|---|---|
| `python data/calibrate_anger_model.py` | `content/esconv/strategy_effects.json` | Δ strategija iz olakšanja emocija u ESConv-u |
| `python data/check_tpcc_sample.py` | `content/tpcc/sample_check.json` | prepoznavanje tehnika na prevedenim rečenicama iz TPCC-a; ljutnja roditelja po fazama |
| `python data/analyze_tpcc.py` | `content/tpcc/stats.json` | faze i tehnike u TPCC-u |
| `python data/translate_tpcc_sample.py` | ispis u terminalu (sa `--llm`: `content/tpcc/translated_sample_new.yaml`) | da li se prevedene rečenice slažu sa oznakama iz TPCC-a |
| `python data/calibrate_meter.py` | `content/lexicon/meter_report.json` | merač po rečenici na našim parovima |
| `python data/train_sentence_anger.py` | `content/goemotions/sentence_anger_report.json` | merač na ljudskim oznakama iz GoEmotions-a |
| `python data/build_rewrite_pairs.py` | `data/processed/rewrite_pairs.jsonl` | filtrirani parovi iz ParaDetox-a i APPDIA-e |
| `python -m src.alternatives` | `content/generated/alternatives.md` | isti potez na nivoima ljutnje 1–5 |
| `python -m src.simulate` i `--random 100` | ispis u terminalu | simulirani nastavnici i pogađanje ciljnog nivoa |

## Izvori

Puni spisak izvora je u [DNEVNIK.md](DNEVNIK.md) (odeljak 11) i u radu ([docs/rad/projekat6_rad.pdf](docs/rad/projekat6_rad.pdf)).
