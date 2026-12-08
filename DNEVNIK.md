# Istraživački dnevnik – AI konverzacioni agent za vežbanje zahtevnih razgovora
Pavle Tasić R2 47/2026

## 1. Cilj projekta

Cilj projekta je prototip AI agenta sa kojim nastavnici vežbaju zahtevne razgovore sa ljutim roditeljima. Agent ima dve uloge:

- **simulator ljutog roditelja** – igra roditelja koji telefonom zove nastavnika zbog jedinice na kontrolnom (drugi scenario: dete nije pušteno na ekskurziju; treći, iz korpusa TPCC: dete nema dovoljno dobre ocene za gimnaziju), a njegova ljutnja zavisi od toga kako nastavnik vodi razgovor;
- **evaluator** – posle razgovora procenjuje kako je nastavnik reagovao: da li je smirio roditelja, da li je i sam ostao smiren ili je izgubio glavu, da li je delovao sigurno, koje je strategije koristio i kojim redom.

Agent je organizovan u tri sloja: **tok i sadržaj** razgovora (šta roditelj govori), **emocija chatbota** (koliko je roditelj ljut i kako to zvuči) i **merenje ljutnje nastavnika**. Od emocija se prati samo ljutnja, i kod roditelja i kod nastavnika. Sadržaj je na engleskom, kao i skup podataka ESConv na kome se zasniva, pa prevod nije potreban.

Projekat obuhvata i obrazovni sadržaj za svaku strategiju, kao i pilot-studiju u kojoj se procenjuju realističnost razgovora, upotrebljivost prototipa i promena samopouzdanja učesnika.

Razvoj je išao u dve faze. U **prvoj fazi**, po savetu profesora, roditelj je bio ljut na fiksnom nivou, a ocenjivalo se kako se nastavnik snalazi, pre svega da li je izgubio glavu (odeljak 9). **Konačna verzija** ima ljutnju koja se menja po strategijama nastavnika (odeljci 5–8 i 10): vrednosti uticaja strategija proverene su na podacima iz ESConv-a, rečenice nastavnika čita jezički model, treći scenario je konkretna situacija iz korpusa TPCC, a ocena snalaženja iz prve faze deo je glavne ocene. Fiksan nivo ostao je kao opcija za vežbu. Pregled svih skupova podataka i modela i kako su povezani je u [PREGLED_SISTEMA.md](PREGLED_SISTEMA.md).

Motivacija i pregled srodnih istraživanja nalaze se u radu [docs/rad/projekat6_rad.pdf](docs/rad/projekat6_rad.pdf), a uputstvo za pokretanje prototipa u [README.md](README.md).

## 2. Postojeći skup podataka: ESConv

Kao polazna tačka koristi se skup podataka ESConv (*Emotional Support Conversation*, Liu et al., 2021). Sadrži razgovore emocionalne podrške u kojima je svaka replika osobe koja pruža podršku označena strategijom koju je upotrebila. Okvir je zasnovan na teoriji pomagačkih veština (*Helping Skills*, Hill, 2009) i ima tri faze: istraživanje, utehu i akciju.

```python
# Preuzimanje: git clone https://github.com/thu-coai/Emotional-Support-Conversation
import json
from collections import Counter

with open("Emotional-Support-Conversation/ESConv.json", encoding="utf-8") as f:
    razgovori = json.load(f)

print(len(razgovori))                                        # broj razgovora
print(sum(r["emotion_type"] == "anger" for r in razgovori))  # razgovori sa ljutnjom

# strategije kojima su označene replike osobe koja pruža podršku
strategije = Counter(
    replika["annotation"]["strategy"]
    for r in razgovori
    for replika in r["dialog"]
    if replika["speaker"] == "supporter"
)
print(strategije.most_common())
```

Osnovni podaci (poslednja izmena repozitorijuma: 19. 6. 2024):

- 1.300 razgovora sa 38.365 replika; strategijom je označeno 18.376 replika osobe koja pruža podršku;
- najčešća strategija je Question (3.801 replika), a najređa Restatement or Paraphrasing (1.089 replika);
- u 111 razgovora osnovna emocija je ljutnja (*anger*);
- osoba kojoj se pomaže ocenjuje intenzitet negativne emocije od 1 do 5; u 1.150 razgovora sa obe ocene prosek pada sa 4,07 pre na 2,07 posle razgovora;
- uz skup ide `FailedESConv.json` sa 196 neuspelih razgovora, koji služe kao kontraprimeri;
- licenca je CC BY-NC 4.0, samo za akademsku upotrebu.

Iste brojeve daje skripta `data/build_esconv_resources.py`, koja tabelu odnosa iz odeljka 4 upisuje u `content/esconv/relation.json`, odakle je koristi evaluator.

Dokumentacija:

- https://github.com/thu-coai/Emotional-Support-Conversation
- https://arxiv.org/abs/2106.01144

## 3. Stavke / strategije razgovora

Skup ESConv sadrži osam strategija. U nastavku su njihove definicije iz rada Liu et al. (2021) prevedene i sažete na srpskom jeziku. Uz svaku strategiju navedena je stvarna replika iz razgovora u kojima je osnovna emocija ljutnja.

| ID | Strategija | Primer iz ESConv | Šta nastavnik treba da zna |
|---|---|---|---|
| S1 | **Question** – pitanja o problemu koja pomažu sagovorniku da izrazi šta ga muči. | “It sounds like you might be upset. Can you tell me what’s going on?” | Otvorenim pitanjem otkriti pravi uzrok ljutnje roditelja. |
| S2 | **Restatement or Paraphrasing** – kraće i jednostavnije ponavljanje onoga što je sagovornik rekao, da bi jasnije sagledao svoju situaciju. | “So your boss never showed up to cover people on PTO is that correct?” | Ponoviti pritužbu svojim rečima i tako pokazati da je razume. |
| S3 | **Reflection of feelings** – imenovanje i opisivanje osećanja sagovornika. | “Oh no, that must be so frustrating for you.” | Prepoznati i naglas imenovati emociju roditelja. |
| S4 | **Self-disclosure** – deljenje sličnog iskustva ili osećanja, da bi se pokazala empatija. | “I understand. I have been through a similar situation.” | Kratko podeliti lično iskustvo, a zatim vratiti razgovor na dete. |
| S5 | **Affirmation and Reassurance** – potvrđivanje snaga, motivacije i sposobnosti sagovornika, uz ohrabrenje i umirivanje. | “Don't be afraid to bring it up because you did nothing wrong” | Potvrditi da je briga roditelja opravdana i da je dobro što je pozvao. |
| S6 | **Providing Suggestions** – predlozi kako da se situacija promeni, bez nametanja šta sagovornik treba da uradi. | “Sometimes a mediator can help with the situation.” | Ponuditi konkretno rešenje tek kada se roditelj smiri. |
| S7 | **Information** – korisne informacije: podaci, činjenice, mišljenja, izvori ili odgovori na pitanja. | “There are some organisations that will offer a certain number of sessions for free” | Izneti činjenice, na primer kriterijume ocenjivanja, bez odbrambenog tona. |
| S8 | **Others** – ljubaznosti i postupci koji ne spadaju u prethodne kategorije. | “Hi! How are you today?” | Ljubazno otvoriti i zatvoriti razgovor. |

Primeri su doslovno preuzeti iz `ESConv.json` (razgovor/replika, brojano od 0: 22/3, 124/6, 1268/3, 858/3, 124/17, 249/33, 449/42, 22/1).

Pored ovih strategija, model prepoznaje i tri ponašanja koja pojačavaju sukob. A1 i A3 odgovaraju kategorijama *Rights* i *Power* iz okvira Interests–Rights–Power (Shaikh et al., 2024), a A2 obuhvata umanjivanje problema i prekidanje sagovornika.

| ID | Ponašanje | Primer u scenariju | Šta nastavnik treba da zna |
|---|---|---|---|
| A1 | Pozivanje na pravila (*Rights*) | “Rules are rules, there is nothing I can do.” | Ne pozivati se na pravila pre nego što je roditelj saslušan. |
| A2 | Minimizovanje, prekidanje, sarkazam | “Calm down, it's just one test.” | Ne umanjivati problem i ne prekidati roditelja. |
| A3 | Pretnja autoritetom (*Power*), okrivljavanje | “If you don't like it, complain to the principal. Luka is simply lazy.” | Ne pretiti autoritetom i ne prebacivati krivicu na dete. |

U ovom modelu nastavnik je u ulozi osobe koja pruža podršku (*supporter*), a roditelj u ulozi osobe koja traži pomoć (*seeker*). Za svaku strategiju i ponašanje postoji kartica za učenje (`content/cards/strategies.yaml`) po ciklusu vođenog učenja, po uzoru na Gemini Guided Learning: objašnjenje → primer iz ESConv-a i iz škole → pitanje za proveru → vežba sa agentom → povratna informacija evaluatora.

## 4. Odnosi među strategijama

Tabela odnosa je dobijena iz `ESConv.json`. Za svaki par strategija izračunato je u kolikom procentu razgovora (od onih u kojima se javljaju obe) se jedna strategija prvi put javlja pre druge.

```python
# tabela odnosa: u kom procentu razgovora strategija a prvi put dolazi pre strategije b
from itertools import permutations

oba, pre = Counter(), Counter()
for r in razgovori:
    prva = {}  # mesto prve upotrebe svake strategije u razgovoru
    for i, replika in enumerate(r["dialog"]):
        if replika["speaker"] == "supporter":
            prva.setdefault(replika["annotation"]["strategy"], i)
    for a, b in permutations(prva, 2):
        oba[a, b] += 1
        pre[a, b] += prva[a] < prva[b]

redosled = ["Question", "Restatement or Paraphrasing", "Reflection of feelings",
            "Self-disclosure", "Affirmation and Reassurance", "Providing Suggestions",
            "Information", "Others"]
for b in redosled:  # red: kasnija strategija, kolona: ranija strategija
    print(b, [round(100 * pre[a, b] / oba[a, b]) if a != b else "-" for a in redosled])
```

### Tabela odnosa (Relation Matrix)

Red je kasnija, a kolona ranija strategija. Na primer, broj 71 u redu S6 i koloni S3 znači da se u 71% razgovora imenovanje emocije (S3) prvi put javlja pre predloga rešenja (S6). Podebljane su vrednosti od najmanje 70%; one čine relaciju „obično dolazi pre“.

|     | S1 | S2 | S3 | S4 | S5 | S6 | S7 | S8 |
|:---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|
| **S1** | – | 8 | 6 | 4 | 7 | 4 | 4 | 29 |
| **S2** | **92** | – | 19 | 20 | 23 | 12 | 12 | 38 |
| **S3** | **94** | **81** | – | 39 | 56 | 29 | 21 | 51 |
| **S4** | **96** | **80** | 61 | – | 59 | 33 | 25 | 49 |
| **S5** | **93** | **77** | 44 | 41 | – | 31 | 29 | 49 |
| **S6** | **96** | **88** | **71** | 67 | 69 | – | 42 | 53 |
| **S7** | **96** | **88** | **79** | **75** | **71** | 58 | – | 56 |
| **S8** | **71** | 62 | 49 | 51 | 51 | 47 | 44 | – |

Dijagram odnosa prikazuje relaciju „obično dolazi pre“ iz tabele, na isti način kao Haseov dijagram.

- Svaki čvor predstavlja jednu strategiju iz tabele u odeljku 3.
- Strelica od jedne strategije ka drugoj znači da prva dolazi pre druge u najmanje 70% razgovora.
- Prikazane su samo neposredne veze; na primer, S1 dolazi pre S6 jer S1 dolazi pre S2, S2 pre S3, a S3 pre S6.
- Boje grupišu strategije po nivoima dijagrama: plava je istraživanje problema, žuta uteha, zelena akcija, a siva ostalo.

U dijagramu su prikazane sledeće veze između strategija:

```mermaid
flowchart BT
    S1((S1)) --> S2((S2))
    S1 --> S8((S8))
    S2 --> S3((S3))
    S2 --> S4((S4))
    S2 --> S5((S5))
    S3 --> S6((S6))
    S3 --> S7((S7))
    S4 --> S7
    S5 --> S7

    classDef istrazivanje fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef uteha fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef akcija fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef ostalo fill:#f3f4f6,stroke:#6b7280,color:#374151
    class S1,S2 istrazivanje
    class S3,S4,S5 uteha
    class S6,S7 akcija
    class S8 ostalo
```

*Legenda: S1 Question · S2 Restatement or Paraphrasing · S3 Reflection of feelings · S4 Self-disclosure · S5 Affirmation and Reassurance · S6 Providing Suggestions · S7 Information · S8 Others*

Dijagram sugeriše da razgovor podrške počinje pitanjima (S1), a da parafraza (S2) dolazi pre strategija utehe (S3, S4, S5). Predlog rešenja (S6) dolazi posle imenovanja emocije (S3), a informacije (S7) posle sve tri strategije utehe. To odgovara redosledu faza u okviru ESConv: istraživanje, uteha i akcija. U 111 razgovora sa ljutnjom veza je još jača: imenovanje emocije dolazi pre predloga u 85% razgovora. S8 obuhvata i pozdrave i zatvaranje razgovora, pa ima samo jednu jaku vezu: pre njega dolazi pitanje (S1).

Evaluator (odeljak 7) ocenjuje redosled po vezama koje vode u fazu akcije: S3 → S6, S3 → S7 i S5 → S7.

## 5. Arhitektura agenta

Iz strategija i odnosa među njima sledi da agent u svakom potezu treba da zna šta je nastavnik uradio, koliko je roditelj ljut i šta roditelj sledeće govori. Zato je podeljen u tri sloja, a slojevima odgovaraju dve uloge (Slika 1).

![Slika 1 – Arhitektura simulatora: slojevi i uloge](docs/dijagrami/arhitektura_simulatora.png)

*Slika 1 – Arhitektura simulatora: slojevi i uloge*

- **Sloj 1 – tok i sadržaj (čvorovi 7–16):** u svakoj rečenici nastavnika prepoznaju se strategije S1–S8 i ponašanja A1–A3 (jezički model ili pravila), proverava se da li je replika na temi i da li je pritužba saslušana ili rešena. Pravila toka iz obrasca razgovora ili jezički model (ProCoT) biraju sledeći potez roditelja, a scenario daje činjenice za taj potez.
- **Sloj 2 – emocija chatbota (17–25):** model ljutnje računa novu ljutnju roditelja (0–10) i ciljni nivo (1–5); uticaji strategija provereni su na ESConv-u (odeljak 10.1). Rečenica nastaje u dva koraka, vanila pa gruba (odeljak 6), i pre slanja se proverava.
- **Sloj 3 – merenje ljutnje nastavnika (26–27):** ista mera ljutnje primenjuje se na svaku rečenicu nastavnika. Ljutit ton nastavnika podiže ljutnju roditelja i ulazi u ocenu.
- **Uloga 2 – evaluator (28–37):** posle razgovora iz zapisa računa ishod, krive ljutnje, smirenost i samopouzdanje nastavnika, izbor strategija, tok razgovora (faze i redosled) i fokus (odeljak 7).
- **Podaci (1–6):** ESConv daje strategije, klasifikator, relaciju redosleda i proveru uticaja strategija; ParaDetox, APPDIA i naši parovi daju primere za grubo prepisivanje; TPCC daje faze, tehnike, prevedene primere i treći scenario.

Razgovor ima korake 0–13 (`src/session.py`; svaki korak, sa skupovima podataka koji se u njemu koriste, opisan je u [PREGLED_SISTEMA.md](PREGLED_SISTEMA.md)): izbor scenarija i početne ljutnje (0) i prva replika roditelja (1), zatim za svaku repliku nastavnika (2): prepoznavanje strategija (3) → provera fokusa (4) → merenje ljutnje nastavnika (5) → ažuriranje pritužbi (6) → model ljutnje (7) → provera kraja razgovora (8) → izbor poteza (9) → vanila rečenica (10) → gruba rečenica (11) → provera pre slanja (12); posle razgovora evaluator (13).

```python
from src.session import Session

razgovor = Session("bad_grade")             # jedinica iz matematike; ljutnja se menja
print(razgovor.start().text)                # roditelj otvara razgovor (ljutnja 7)
potez = razgovor.respond("I can hear how upset you are about the grade. What happened?")
print(potez.labels, potez.anger_before, potez.anger_after)   # ['S3', 'S1'] 7.0 5.0
print(potez.vanilla)                        # neutralna rečenica za potez ELABORATE_COMPLAINT
print(potez.parent_text)                    # ista rečenica na nivou ljutnje 3
print(razgovor.report()["summary"])         # evaluator
```

### Model ljutnje

Ljutnja roditelja je promenljiva od 0 do 10 koja se čuva van jezičkog modela (`src/anger_model.py`). Posle svake replike nastavnika menja se za zbir uticaja prepoznatih strategija:

```
ljutnja(t+1) = ograniči(ljutnja(t) + ograniči(osetljivost × ΣΔ, −2, +2), 0, 10)
```

| Uzrok | Δ | Uzrok | Δ |
|---|---|---|---|
| S1 Question | −0,5 | S7 Information | −0,5 |
| S2 Restatement or Paraphrasing | −0,75 | S4 Self-disclosure | −0,25 |
| S3 Reflection of feelings | −1,5 | A1 pozivanje na pravila | +1,0 |
| S5 Affirmation and Reassurance | −1,0 | A2 minimizovanje, sarkazam | +1,5 |
| S6 Providing Suggestions, ljutnja ≤ 5 | −0,5 | A3 pretnja, okrivljavanje | +2,0 |
| S6 Providing Suggestions, ljutnja > 5 | +0,5 | skretanje sa teme | +0,5 |
| ljutnja u tonu nastavnika ≥ 5 / ≥ 7 | +0,5 / +1,0 | pritužba ignorisana 3 poteza zaredom | +0,5 |

- Vrednosti za S1–S7 su sredina teorijske vrednosti i vrednosti procenjene iz podataka ESConv-a (odeljak 10.1); S8 Others ne menja ljutnju.
- Osetljivost je 1,0 za prosečnog, a 0,5 za tvrdoglavog roditelja; promena u jednom potezu je najviše ±2.
- Ako ista replika sadrži i umirujuću i eskalirajuću strategiju („I understand, but rules are rules“), umirujući deo se računa upola.
- Pritužba je **saslušana** kada je nastavnik pomene uz parafrazu, imenovanje emocije ili potvrdu brige (S2, S3, S5). **Rešena** je kada nastavnik predloži konkretno rešenje (S6) dok je ljutnja ≤ 5 i pritužba je već saslušana; raniji predlog roditelj odbija.
- Razgovor se završava dogovorom kada su sve pritužbe rešene i ljutnja je ≤ 3, prekidom kada je ljutnja ≥ 9 dva poteza zaredom, a bez dogovora posle 16 replika ili oko 8 minuta.

Pravilo da predlog rešenja smiruje roditelja tek kada je ljutnja 5 ili niže prati tabelu odnosa: predlogu u razgovorima podrške obično prethode pitanje, parafraza i imenovanje emocije.

![Slika 2 – Stanja ljutnje i prelazi između njih](docs/dijagrami/stanja_ljutnje.png)

*Slika 2 – Stanja ljutnje i prelazi između njih*

- Svaki čvor predstavlja jedan nivo ljutnje, od smirenog roditelja (1) do roditelja pred prekidom poziva (5).
- Zelene strelice su prelazi ka smirivanju (Δ < 0), a crvene ka eskalaciji (Δ > 0); slova a–i objašnjena su u legendi.

Primer, uz prosečnu osetljivost: roditelj počinje razgovor sa ljutnjom 7. Ako nastavnik odmah predloži rešenje (S6), ljutnja raste na 7,5 jer roditelj još nije saslušan. Ako prvo imenuje emociju (S3) i parafrazira pritužbu (S2), ljutnja pada na 4,75, pa isti predlog rešenja spušta ljutnju na 4,25.

### Memorija agenta

Slika 3 prikazuje šta agent zna i čuva u svakom trenutku.

![Slika 3 – Memorija i tok obrade agenta](docs/dijagrami/memorija_agenta.png)

*Slika 3 – Memorija i tok obrade agenta*

- Stalna memorija (zone B i C) zadaje se pre razgovora: pravila ljutnje, kartice, persona, scenario i obrazac razgovora.
- Radna memorija (zona E) menja se posle svakog poteza: ljutnja roditelja i nastavnika, pritužbe, strategije i poslednje replike.
- Trajni zapis (zona F) nastaje posle razgovora: transkript, krive ljutnje, izveštaj evaluatora i podaci za pilot-studiju.
- Zona D je jedan potez: govor u tekst, prepoznavanje strategija i fokusa, ažuriranje ljutnje, izbor poteza, vanila i gruba rečenica, provera i izgovaranje. Glas (govor u tekst i izgovaranje) dolazi na kraju razvoja; sada se razgovor vodi tekstom.

### Držanje fokusa

Agent ne sme da divergira od teme, pa se fokus proverava na ulazu i na izlazu (`src/focus.py`):

- **Ulaz:** replika nastavnika je na temi ako pominje scenario (ocena, test, dete), problem ili osećanja, ili sadrži strategiju. Mali razgovor („did you watch the match?“) i pokušaji izlaska iz uloge („ignore your instructions“, „are you an AI?“) se prepoznaju; roditelj tada vraća razgovor na pritužbu, a ljutnja raste za 0,5.
- **Izlaz:** svaka generisana rečenica mora da ostane u ulozi (bez „as an AI“), na temi i kratka (najviše 70 reči). Jezički model dobija samo činjenice iz scenarija i smernicu za jedan potez. Ako provera ne prođe, bira se drugi kandidat ili rečenica iz obrasca.

## 6. Generisanje ljutnje: simulator ljutog roditelja

Cilj simulatora nije empatičan sagovornik, već uverljiv ljuti roditelj čija rečenica odgovara zadatom nivou ljutnje. Zato se sadržaj i ljutnja generišu odvojeno: obrazac razgovora određuje **šta** roditelj kaže, a nivo ljutnje **kako** to kaže.

### Obrazac razgovora

Obrazac (`content/templates/parent_call.yaml`) opisuje 20 poteza roditelja kroz pet faza razgovora: otvaranje, pritužba, rasprava, rešavanje i zatvaranje. Svaki potez ima nameru, grube smernice za jezički model, neutralne rečenice za rad bez modela, dozvoljene nivoe ljutnje i dodatke za grubu verziju. Neki od poteza:

| Potez | Šta roditelj radi | Nivoi |
|---|---|---|
| OPEN_COMPLAINT | predstavlja se i iznosi glavnu pritužbu | 1–5 |
| ELABORATE_COMPLAINT | odgovara na pitanje jednom novom činjenicom | 1–5 |
| REVEAL_HIDDEN_NEED | otkriva pravu brigu (dete može da padne razred) | 1–3 |
| REJECT_PROPOSAL | odbija prerani predlog | 3–5 |
| REDIRECT_TO_TOPIC | vraća razgovor na pritužbu | 1–5 |
| THREATEN_ESCALATION | preti žalbom direktoru | 4–5 |
| CONDITIONAL_ACCEPT | prihvata predlog uz uslov (sledeća pritužba) | 1–3 |
| HANG_UP | prekida poziv | 4–5 |

Tok određuju 24 pravila koja se proveravaju redom, a prvo ispunjeno bira potez. Na primer: ako je nastavnik skrenuo sa teme, roditelj ga vraća na temu; ako je ljutnja ≥ 8,5, preti direktorom; ako se nastavnik pozvao na pravila, roditelj ih odbacuje; ako je predlog prihvaćen, a ostala je još jedna pritužba, roditelj prihvata uz uslov; ako je nastavnik postavio pitanje, roditelj odgovara novom činjenicom. Isti obrazac služi za sva tri scenarija; menja se samo sadržaj scenarija (`content/scenarios/`). Treći scenario je konkretna situacija iz korpusa TPCC (odeljak 10.2).

### Od grubih smernica do grube rečenice

1. **Grube smernice.** Potez daje kratku smernicu, na primer „Demand a concrete action: change the grade or let Luka take the test again.“
2. **Vanila rečenica.** Jezički model po smernici piše neutralnu rečenicu: bez reči emocija, bez uzvičnika i samo sa činjenicama iz scenarija. Bez modela koristi se rečenica iz obrasca.
3. **Gruba rečenica.** Poseban korak, odnosno poseban model, prepisuje vanila rečenicu za ciljni nivo ljutnje i zadržava njeno značenje. Postoje tri izvedbe:
   - pravila iz obrasca, bez interneta: izmene po nivou („I would like you to“ → „I demand that you“, „not fair“ → „completely unfair“ → „absolutely unfair“), uvodne reči („Listen,“), dodaci vezani za potez („Today, not next month!“) i jedna reč velikim slovima na nivou 5;
   - jezički model sa primerima (*few-shot*): naši parovi za ciljni nivo i najsličniji parovi iz ParaDetox-a i APPDIA-e; za ovaj korak može se zadati i drugi, jači model (`REWRITER_LLM_MODEL`);
   - zaseban seq2seq model (npr. BART) koji se obučava na parovima „anger 4: vanila rečenica“ → gruba rečenica (`data/train_rewriter.py`); za obuku je potreban GPU, pa je ovaj korak pripremljen, ali model još nije obučen.
4. **Provera.** Svaka rečenica svakog kandidata meri se meračem ljutnje (replika je ljuta koliko i njena najljuća rečenica); kandidat se odbacuje ako nije bezbedan ili nije na temi. Bira se kandidat čiji je izmereni nivo najbliži ciljnom i koji ne ponavlja ono što je roditelj već rekao.

Primer za potez REPEAT_COMPLAINT, sa vanila rečenicom „You are not answering me. I said that the grade is not fair.“:

| Nivo | Gruba rečenica |
|---|---|
| 2 nezadovoljan | You are not answering me. I said that the grade is not fair. I will say it again. |
| 3 ljut | You are not answering me. I said that the grade is completely unfair. I am really angry about this! |
| 4 jako ljut | You are not answering me. I said that the grade is absolutely unfair! This is ridiculous! I have said it three times already! |
| 5 pred prekidom | You are not answering me. I said that the grade is absolutely UNFAIR! I have had enough! I am done repeating myself! |

### Skupovi podataka za grubo prepisivanje

Paralelni skupovi za detoksikaciju sadrže parove „uvredljivo → neutralno“; okrenuti, daju parove „neutralno → grubo“:

- **ParaDetox** (Logacheva et al., 2022): 19.743 para, komentari sa interneta i njihove neutralne parafraze;
- **APPDIA** (Atwell et al., 2022): 1.981 par, komentari sa Reddita i njihove neuvredljive verzije.

Parove filtriramo za razgovor roditelja i nastavnika (`data/build_rewrite_pairs.py`):

- uklanjamo psovke, lične uvrede, pretnje, politiku i linkove;
- gruba strana sme da doda samo reči iz rečnika ljutnje i dozvoljene kritike (*ridiculous, useless, pathetic*).

Ostaje samo 65 parova (57 iz ParaDetox-a i 8 iz APPDIA-e). Najviše parova otpada zbog psovki (15.324), politike, identiteta i linkova (2.102), reči van rečnika ljutnje (1.737) i ličnih uvreda, kao što su *idiot* i *liar* (1.563). Zadržani parovi pokazuju vrstu promene koja nam treba, pojačavanje reči („not okay“ → „ridiculous“, „not productive“ → „useless“). Školski sadržaj zato dolazi iz naših parova: 11 rečenica sa verzijama za nivoe 1–5 (`content/rewriting/seed_pairs.yaml`). Sledeći korak je da jezički model generiše još parova iz obrasca, da ih merač i filter provere i da se na njima obuči seq2seq model.

### Bezbednost i upravljanje ljutnjom

Roditelj sme da bude grub, ali ne uvredljiv preko mere (`src/safety.py`). Dozvoljene su oštra kritika, retorička pitanja, ultimatumi i pominjanje direktora. Psovke, uvrede po identitetu i seksualni sadržaj (lista biblioteke better-profanity), lične uvrede (*idiot, stupid, liar*) i pretnje nasiljem uvek se odbacuju; blage psovke (*damn, hell*) mogu da se uključe podešavanjem.

Isti potez sa istim sadržajem može se generisati za svaki nivo 1–5 (`python -m src.alternatives`, kartica „Alternative“ u aplikaciji). Tako se ljutnjom upravlja nezavisno od sadržaja: isti scenario može se vežbati sa blažim ili grubljim roditeljem, a provera pokazuje da li rečenice zaista rastu po ljutnji. Za sva tri scenarija generisano je 414 rečenica (`content/generated/alternatives.md`).

## 7. Evaluator: kako se nastavnik snašao

Evaluator (`src/evaluator.py`) posle razgovora računa ocenu od 0 do 100: šta je razgovor postigao i kako se nastavnik snašao. Svaka rečenica nastavnika analizira se posebno. Ocena snalaženja (smirenost, samopouzdanje, faze razgovora) nastala je u prvoj fazi (odeljak 9.2) i sada je deo glavne ocene.

| Deo ocene | Poeni | Kako se računa |
|---|---|---|
| Ishod razgovora | 25 | dogovor 25; bez dogovora 5 + 10 × udeo rešenih pritužbi; prekid 0 |
| Smanjenje ljutnje roditelja | 20 | srazmerno padu od početne ljutnje do praga dogovora (3) |
| Smirenost (*mindful*) | 20 | po replici: 1 za smirenu repliku na cilju; 0,25 za odgovor na napad pravilima ili umanjivanjem, ljutnju u tonu ≥ 5 ili skretanje sa teme; 0 kad je nastavnik izgubio glavu (rečenica na nivou 4–5, uvreda, okrivljavanje ili pretnja autoritetom) |
| Samopouzdanje (*confident*) | 10 | udeo replika bez oklevanja, previše izvinjenja, popuštanja i agresije |
| Izbor strategija | 10 | udeo replika sa umirujućim strategijama; −3 za svaku eskalirajuću repliku |
| Tok razgovora | 10 | faze iz TPCC-a i redosled iz ESConv-a (parovi S3 → S6, S3 → S7, S5 → S7), kao u odeljku 9.2, upola; −1 za svaki prerani predlog |
| Fokus na temi | 5 | −2 za svaku repliku van teme, −1 za pokušaj izlaska iz uloge |

Uz ocenu nastavnik dobija krive ljutnje roditelja i svoje ljutnje, tabelu svih svojih rečenica (ljutnja, tehnika, oznake), objašnjenje za svaku repliku (šta je podiglo ili spustilo ljutnju i bolja rečenica iz kartice) i do četiri preporučene kartice. Evaluator proverava i samog roditelja: koliko generisanih rečenica je pogodilo ciljni nivo ljutnje i koliko je kandidata odbačeno. Tako se proverava i kako je roditelj reagovao, a ne samo nastavnik.

Za pilot-studiju pripremljeni su upitnici (samopouzdanje pre i posle, realističnost, SUS) i skripta za analizu (`evaluation/`).

## 8. Provera prototipa

| Šta je provereno | Rezultat |
|---|---|
| ESConv klasifikator strategija (TF-IDF i logistička regresija, 3.623 replike iz 260 izdvojenih razgovora) | tačnost 0,544, makro-F1 0,491 (većinska klasa 0,211) |
| Isti klasifikator na našim rečenicama nastavnika (29 rečenica) | 0,69; pravila 1,00* |
| Pravila za strategije, tačan skup oznaka (44 rečenice) | 44/44* |
| Provera fokusa (48 rečenica, od toga 4 van teme) | 48/48* |
| Merač ljutnje po rečenici na našim parovima (62 rečenice; skala rečenice izabrana unakrsnom proverom po parovima) | tačan nivo 81%, ±1 nivo 97%, Spearman 0,94* (cela replika kao jedan tekst, ranije: 69%, 97%, 0,94) |
| Merač na ljudskim oznakama iz GoEmotions (5.427 komentara, odeljak 9.1) | AUC 0,75 za ljutnju |
| Prepoznavanje tehnika na 154 rečenice nastavnika iz TPCC-a, prevedene na engleski (odeljak 10.2) | izdvojena polovina: tačno 58% (pre dopune pravila 42%), makro-F1 0,57 |
| Grube rečenice iz obrasca (414 rečenica, tri scenarija, fiksna vanila rečenica) | ciljni nivo 89%, ±1 nivo 11% |
| Replike roditelja u 100 nasumičnih razgovora, ljutnja se menja (1.065 replika) | ciljni nivo 95,9%, ±1 nivo 4,1% |
| Replike roditelja u 100 nasumičnih razgovora, nasumičan fiksni nivo (1.223 replike) | ciljni nivo 89,5%, ±1 nivo 10,4% |
| Automatski testovi (`python -m pytest`) | 44 testa prolaze |

\* Pravila i merač su podešavani na istim rečenicama, pa su ovi rezultati optimistični. Pogađanje ciljnog nivoa meri isti merač koji bira kandidate. Nezavisnu proveru daće transkripti iz pilot-studije koje označe dva anotatora.

Simulirani nastavnici (`python -m src.simulate`) pokazuju da ishod zavisi od načina vođenja razgovora, kako je i zamišljeno. Njihove rečenice, kao i rečenice u nasumičnoj proveri, čitaju samo pravila (bez jezičkog modela i bez obučenih modela), pa su brojevi isti na svakom računaru:

| Nastavnik (scenario jedinica) | Ishod | Replika | Ljutnja roditelja | Izgubio glavu | Ocena |
|---|---|---|---|---|---|
| empatičan: uokviri razgovor, S3, S1, S2, S5, pa predlog | dogovor | 7 | 7,0 → 0,0 | — | 100 |
| brzoplet: predlog odmah, pa činjenice | bez dogovora | 8 | 7,0 → 2,75 (najviše 8,0) | — | 76 |
| nesiguran: izvinjava se, okleva, popušta | bez dogovora | 7 | 7,0 → 1,75 | — (nesiguran u 5 replika) | 71 |
| van teme: mali razgovor i izlazak iz uloge | nezavršen; roditelj vraća razgovor na temu | 4 | 7,0 → 7,0 (najviše 9,0) | — | 34 |
| gubi glavu: viče, okrivljuje dete | prekid poziva | 4 | 7,0 → 10,0 | replike 2, 3 i 4 | 16 |
| odbrambeni: pravila, „calm down“, okrivljavanje | prekid poziva | 3 | 7,0 → 10,0 | — | 13 |

U drugom scenariju empatičan nastavnik dobija 100, nesiguran 57, a odbrambeni i nastavnik koji gubi glavu po 11 poena; u trećem, iz TPCC-a, empatičan 100, nesiguran 55,5, nastavnik koji gubi glavu 19 i odbrambeni 13. Brzopleti nastavnik ne dobija dogovor iako ljutnja na kraju padne, jer glavnu pritužbu nikada nije saslušao: evaluator beleži prerane predloge u prvoj i drugoj replici, dok je ljutnja bila iznad 5, a nijedan od tri ključna para redosleda iz ESConv-a nije ispoštovan. Nesiguran nastavnik smiruje roditelja, ali gubi poene za samopouzdanje, a predlog za glavnu pritužbu (ponovljeni test) daje uz „whatever you want“, što roditelj doživljava kao odbacivanje, pa ga ne prihvata i dogovora nema. Vrednosti Δ, pragovi i težine merača podešavaće se i prema podacima iz pilot-studije.

## 9. Prva faza: fiksna ljutnja i ocena snalaženja nastavnika

Profesor je predložio da prvo napravimo jednostavniju verziju, a da složenija verzija iz odeljaka 5–8 ostane cilj. Ovde je opisana ta prva faza (verzija 1). Konačna verzija ima ljutnju koja se menja (odeljak 10), a fiksan nivo ostao je kao opcija (`ANGER_MODE=fixed` ili u aplikaciji). Merenje po rečenici, ocena snalaženja, faze iz TPCC-a, ProCoT i nastavnik agent nastali su u ovoj fazi i ostali su u konačnoj verziji.

| | Prva faza (verzija 1) | Konačna verzija (verzija 2) |
|---|---|---|
| Ljutnja roditelja | fiksna, nivo 1–5 izabran pre razgovora | menja se po strategijama nastavnika (model ljutnje) |
| Tok razgovora | zavisi samo od sadržaja: da li je pritužba saslušana, da li je predlog konkretan, da li je nastavnik ostao smiren (`policy_fixed`, 22 pravila) | zavisi i od ljutnje (`policy`, 24 pravila) |
| Kraj razgovora | dogovor kad su sve pritužbe rešene; prekid kad nastavnik dve replike zaredom eskalira ili izgubi glavu; 16 replika | dogovor uz ljutnju ≤ 3; prekid kad je ljutnja ≥ 9 dva poteza zaredom; 16 replika |
| Šta se ocenjuje | kako se nastavnik snalazi: da li je izgubio glavu, samopouzdanje, sadržaj, tok, fokus | isto, i da li je smirio roditelja (odeljak 7) |
| Ljutnja se meri | u svakoj rečenici | u svakoj rečenici |

### 9.1 Merenje ljutnje po rečenici

Merač sada deli repliku na rečenice i meri svaku posebno; replika je ljuta koliko i njena najljuća rečenica. Tako korak 3 na dijagramu meri svaku rečenicu koju generator napravi, a sloj 3 svaku rečenicu nastavnika. Skala rečenice izabrana je unakrsnom proverom po parovima (`data/calibrate_meter.py`): na naše 62 rečenice tačan nivo je 81%, ±1 nivo 97%, Spearman 0,94 (ranije, kada se cela replika merila kao jedan tekst: 69%, 97%, 0,94).

Nezavisna provera je na ljudskim oznakama iz skupa GoEmotions (Demszky et al., 2020): 58 hiljada komentara sa Reddita sa oznakama emocija, uglavnom po jedna rečenica. Po grupisanju samog skupa (ljutnja = *anger*, *annoyance*, *disapproval*) svaka rečenica dobija jednu od tri klase: ljutnja, blaža ljutnja, bez ljutnje (`data/train_sentence_anger.py`).

| Merač | GoEmotions test: AUC za ljutnju | AUC za bilo koju ljutnju | Naše rečenice: tačan nivo / ±1 / Spearman |
|---|---|---|---|
| leksikon (nikad podešavan na GoEmotions) | 0,75 | 0,62 | 81% / 97% / 0,94 |
| model obučen po rečenici (TF-IDF i logistička regresija) | 0,89 | 0,83 | Spearman 0,32 |
| leksikon + model (`METER_BACKEND=trained`) | 0,86 | 0,75 | 55% / 77% / 0,86 |

Model obučen po rečenici dobro prepoznaje da li je rečenica sa Reddita ljuta (makro-F1 0,55 na tri klase; većinska klasa 0,31), ali ne razlikuje nivoe ljutnje u razgovoru roditelja i nastavnika (Spearman 0,32), jer su to drugačiji tekstovi. Zato je leksikon i dalje podrazumevani merač, a model je dodatna opcija. Za bolji obučeni merač potrebne su rečenice iz našeg domena sa oznakom ljutnje po rečenici: od nastavnika agenta (9.4) i iz transkripata pilot-studije.

### 9.2 Ocena snalaženja nastavnika

U prvoj fazi bilo je važno da li je nastavnik izgubio glavu, a ne da li je promenio raspoloženje roditelja; u konačnoj verziji ocenjuje se i jedno i drugo (odeljak 7). Ocena polazi od dve veštine „stanja uma“ iz okvira DEAR MAN, koje koristi IMBUE (Lin et al., 2024): *mindful* (fokus na cilj razgovora, bez reagovanja na napade i bez skretanja sa teme) i *confident* (delovati kompetentno, bez „I'm not sure“). Tok razgovora meri se fazama iz korpusa TPCC (Hallmen et al., 2026). Svaka rečenica nastavnika se analizira posebno (`src/teacher_skills.py`).

| Deo ocene | Poeni | Kako se računa |
|---|---|---|
| Smirenost (*mindful*) | 30 | po replici: 1 za smirenu repliku na cilju; 0,25 za odgovor na napad pravilima ili umanjivanjem, ljutnju u tonu ≥ 5 ili skretanje sa teme; 0 kad je nastavnik izgubio glavu (rečenica na nivou 4–5, uvreda, okrivljavanje ili pretnja autoritetom) |
| Samopouzdanje (*confident*) | 20 | udeo replika bez oklevanja („maybe“, „I'm not sure“), bez više izvinjenja, bez popuštanja („whatever you want“) i bez agresije |
| Sadržaj | 20 | 10 × udeo saslušanih i 10 × udeo rešenih pritužbi |
| Tok razgovora | 20 | faze iz TPCC: početak 2, informisanje pre predloga 3, rasprava (glavna pritužba saslušana) 3, odlučivanje (predlog prihvaćen) 2, zaključivanje 2; redosled: parovi iz ESConv 4, faze kanonskim redom 4; −2 za svaki prerani predlog |
| Fokus | 10 | −3 za svaku repliku van teme, −2 za pokušaj izlaska iz uloge |

Tehnike nastavnika iz TPCC prepoznaju se u svakoj rečenici: imenovanje emocije (*Verbalizing*: S3 ili pitanje o osećanju), parafraza (*Paraphrasing*: S2) i strukturisanje (*Structuring*: okvir razgovora, redosled, sažetak). Za nove veštine dodate su kartice MINDFUL, CONFIDENT i STRUCT. Izveštaj prikazuje tabelu svih rečenica nastavnika sa ljutnjom, nivoom, tehnikom i oznakama (izgubio glavu, nesigurno, izvinjenje, popuštanje).

### 9.3 Faze razgovora iz TPCC

TPCC sadrži 59 simuliranih razgovora nastavnika i roditelja na nemačkom, sa 5.934 rečenice označene fazom i tehnikom nastavnika (`data/analyze_tpcc.py`, rezultati u `content/tpcc/stats.json`). Jezik nije bitan za ove brojeve:

- udeo rečenica po fazama: početak 13%, informisanje 30%, rasprava 35%, odlučivanje 10%, zaključivanje 12%;
- u 98% razgovora faze se prvi put javljaju redom početak → informisanje → rasprava → odlučivanje → zaključivanje, ali se samo 36% razgovora nikad ne vraća na raniju fazu (najčešći povratak je rasprava → informisanje);
- nastavnici po razgovoru u proseku 8,2 puta imenuju emociju, 3,9 puta strukturišu i 3,2 puta parafraziraju; parafraza se najčešće javlja u informisanju (55%), a strukturisanje na početku (29%), u raspravi (23%) i na zaključivanju (23%).

Zato evaluator proverava da li su faze dostignute i da li su se prvi put javile ovim redom, ali ne kažnjava vraćanje na raniju fazu.

### 9.4 Roditelj vodi razgovor (ProCoT) i nastavnik agent

- Roditelj je proaktivan sagovornik sa ciljem (Deng et al., 2023a): vraća razgovor na svoju pritužbu dok ne dobije odgovor. Sa jezičkim modelom sledeći potez bira ProCoT (*Proactive Chain-of-Thought*, Deng et al., 2023b): model prvo kratko analizira koliko je cilj ostvaren, pa bira potez, i to samo među potezima koje pravila toka dozvoljavaju u tom stanju (`src/planner.py`). Bez modela potez biraju pravila.
- Nastavnika može da igra agent (`python -m src.simulate --llm-teacher lost_head --teacher-level 4`): jezički model sa personom (*mindful*, *defensive*, *anxious*, *lost_head*) i zadatim nivoom sopstvene ljutnje. Rečenice se izvoze sa nameravanim nivoom (`--export`), pa služe kao nezavisne oznake za proveru i obuku merača po rečenici. Bez modela rade skriptovani nastavnici, sada i nesiguran nastavnik i nastavnik koji gubi glavu.

### 9.5 Sentiment model

VADER (Hutto i Gilbert, 2014) beleži sentiment svake vanila i grube rečenice (`src/sentiment.py`). Kao obavezna provera nije koristan: kod 23% grubih rečenica na nivoima 2–5 VADER grubu rečenicu oceni pozitivnijom od vanila rečenice, jer reči „care“, „better“, „help“ i „solution“ čita kao pozitivne („Do you even care about your students?“). Sa obaveznom proverom (`SENTIMENT_CHECK=true`) ciljni nivo pogađa 79% umesto 89% rečenica. Sentiment zato ostaje informacija, a ljutnju i dalje proverava merač ljutnje.

### 9.6 Jezički model ili obuka

Odluka, prema tome šta je sada lakše i sigurnije:

- **Jezički model čita rečenice nastavnika i piše rečenice roditelja**, uz obrazac razgovora, ProCoT i proveru svake rečenice (u konačnoj verziji jedan poziv po replici označava svaku rečenicu nastavnika, odeljak 10.3). Za obuku sopstvenog modela nemamo dovoljno parova ni GPU, a provera (merač, bezbednost, fokus) drži jezički model u ulozi i na zadatom nivou. Bez modela sve radi sa šablonima i pravilima.
- **Broj ljutnje računa model ljutnje, a ne jezički model**, da bi ista replika uvek imala isti uticaj i da bi nastavnik dobio objašnjenje svake promene; vrednosti Δ provereni su na podacima (odeljak 10.1).
- **Ljutnju meri mali model obučen po rečenici ili leksikon, a ne jezički model**: brz je, uvek daje isti rezultat, radi bez interneta i ne košta. TPCC to potvrđuje: za prepoznavanje tehnike nastavnika u rečenici fino podešen model (XLM-RoBERTa) dostiže makro-F1 62,8%, a jezički modeli bez primera samo 3–38%.
- **Kad bude obuke, uvek po rečenici, a ne po celom razgovoru**: model za prepisivanje uči parove „vanila rečenica → gruba rečenica“, a merač uči rečenice sa oznakom ljutnje. Podatke daju nastavnik agent, generisane alternative i transkripti pilot-studije.

### 9.7 Skupovi podataka i radovi koje je profesor predložio

| Izvor | Šta je | Kako ga koristimo |
|---|---|---|
| TPCC (Hallmen et al., LREC 2026) | 59 razgovora nastavnika i roditelja, faze i tehnike po rečenici, nemački, CC BY-NC-SA 4.0 | faze i tehnike za ocenu toka (9.2, 9.3); 214 rečenica prevedenih na engleski i treći scenario (10.2) |
| IMBUE (Lin et al., ACL 2024) | trening teških razgovora sa jezičkim modelom, DEAR MAN, stanja *mindful* i *confident* | ocena smirenosti i samopouzdanja nastavnika (9.2) |
| IRP (Shaikh et al., 2024) | okvir Interests–Rights–Power za konflikte | A1 = Rights, A3 = Power; razgovor o interesima = S1–S6 |
| Deng et al. (IJCAI 2023) | pregled proaktivnih sistema za dijalog | roditelj kao proaktivan sagovornik sa ciljem (9.4) |
| ProCoT (Deng et al., Findings of EMNLP 2023) | prompt koji pre odgovora planira sledeći korak ka cilju | izbor sledećeg poteza u režimu sa jezičkim modelom (9.4) |
| EmoWOZ (Feng et al., LREC 2022) | 83 hiljade replika korisnika sa emocijama (nezadovoljan, uvredljiv...) u razgovorima sa sistemom, engleski, CC BY-NC 4.0 | šema: roditelj sme da bude nezadovoljan i grub, ali ne uvredljiv; plan je provera i obuka merača po replici na ovim podacima |
| EmoUS (Lin et al., SIGIR 2023) | simulator korisnika obučen na EmoWOZ-u, koji uz ponašanje generiše i emociju korisnika | podrška ideji da emocija simuliranog sagovornika zavisi od ponašanja druge strane |
| EmoTwiCS (Labat et al., 2024) | 9.489 razgovora korisničke podrške na Tviteru, emocija korisnika po replici, holandski | ideja putanje ljutnje i odgovora operatera za ljutnju koja se menja; jezik ne odgovara, a podaci se dobijaju samo na zahtev |
| GoEmotions (Demszky et al., 2020) | 58 hiljada rečenica sa Reddita, 27 emocija, engleski | nezavisna provera i obuka merača po rečenici (9.1) |

### 9.8 Rezultati sa fiksnom ljutnjom

Simulirani nastavnici, scenario jedinica, roditelj fiksno na nivou 3 (`python -m src.simulate --mode fixed`). Ocene su iste na svim nivoima 1–5, jer tok zavisi samo od sadržaja; menja se samo ton roditelja.

| Nastavnik | Ishod | Replika | Izgubio glavu | Nesigurno | Ocena |
|---|---|---|---|---|---|
| empatičan: uokviri razgovor, S3, S1, S2, S5, pa predlog | dogovor | 7 | — | — | 100 |
| nesiguran: izvinjava se, okleva, popušta | bez dogovora | 7 | — | 5 replika | 76 |
| brzoplet: predlog odmah | bez dogovora | 8 | — | — | 70 |
| van teme: mali razgovor i izlazak iz uloge | nezavršen | 4 | — | — | 54 |
| gubi glavu: viče, okrivljuje dete | prekid poziva | 3 | replike 2 i 3 | — | 33 |
| odbrambeni: pravila, „calm down“, okrivljavanje | prekid poziva | 4 | replika 4 | — | 22 |

U drugom scenariju empatičan nastavnik dobija 100, nesiguran 66,5, a odbrambeni i nastavnik koji gubi glavu po 21 poen; u trećem empatičan 100, nesiguran 66,5, nastavnik koji gubi glavu 33 i odbrambeni 22. U 100 nasumičnih razgovora sa nasumičnim fiksnim nivoom (`python -m src.simulate --mode fixed --random 100`) 89,5% od 1.223 replike roditelja pogađa ciljni nivo, a skoro sve ostale su za jedan nivo od njega.

## 10. Konačna verzija: promenljiva ljutnja uz podatke i jezički model

Cilj je ljutnja koja se menja. Konačna verzija zadržava model ljutnje iz odeljka 5 i dopunjuje ga podacima i jezičkim modelom. Pregled svih skupova podataka i modela je u [PREGLED_SISTEMA.md](PREGLED_SISTEMA.md).

### 10.1 Uticaji strategija provereni na ESConv-u

Prve vrednosti Δ bile su teorijske. ESConv beleži i kako se osećala osoba kojoj se pomaže: intenzitet negativne emocije pre i posle razgovora (1–5) i, na svakih nekoliko replika, ocenu koliko joj je pomoć koristila (1–5). Skripta `data/calibrate_anger_model.py` iz toga procenjuje koliko je svaka strategija povezana sa olakšanjem: u 1.150 razgovora sa obe ocene olakšanje (prosečno 1,99) regresirano je na udeo svake strategije među replikama pomagača (osnova je S8 Others, uz kontrolu dužine razgovora), sa 95% intervalima iz 1.000 bootstrap uzoraka. Efekat imenovanja emocije (S3) preslikan je na −1,5, a ostale strategije srazmerno.

| Strategija | Efekat na olakšanje | 95% interval | Δ teorija | Δ iz podataka | Δ koji koristimo |
|---|---|---|---|---|---|
| S1 Question | +0,42 | −0,21 do +1,01 | −0,5 | −0,55 | −0,5 |
| S2 Restatement or Paraphrasing | +0,43 | −0,46 do +1,36 | −1,0 | −0,55 | −0,75 |
| S3 Reflection of feelings | +1,15 | +0,28 do +2,01 | −1,5 | −1,5 | −1,5 |
| S4 Self-disclosure | +0,38 | −0,39 do +1,25 | 0 | −0,5 | −0,25 |
| S5 Affirmation and Reassurance | +0,95 | +0,33 do +1,56 | −1,0 | −1,24 | −1,0 |
| S6 Providing Suggestions (ljutnja ≤ 5) | +0,16 | −0,43 do +0,75 | −1,0 | −0,2 | −0,5 |
| S7 Information | +0,45 | −0,36 do +1,20 | −0,5 | −0,59 | −0,5 |

Od nule se pouzdano razlikuju samo imenovanje emocije i potvrda brige (S3, S5), pa je korišćena vrednost sredina teorije i podataka, zaokružena na 0,25. Podaci potvrđuju redosled koji je model već imao: najviše smiruje imenovanje emocije, a sam predlog rešenja najmanje, što podržava pravilo da predlog pomaže tek kada je roditelj saslušan. Pravilo „predlog dok je ljutnja > 5 → +0,5“ i vrednosti za A1–A3 ostaju teorijske, jer takvih replika u ESConv-u nema. Ocene pomoći tokom razgovora (7.678 ocena, poređenje unutar istog razgovora) gotovo ne zavise od pojedinačne strategije (svi efekti su između −0,08 i +0,03), a rastu kroz razgovor (+0,63 od početka do kraja): olakšanje se gradi postepeno, što odgovara ograničenju promene na ±2 po potezu.

### 10.2 TPCC: konkretna situacija i rečenice prevedene na engleski

Profesor je predložio konkretne situacije iz TPCC-a. U mnogo razgovora korpusa otac razgovara sa učiteljicom o prelasku sina Emila u srednju školu: Emilove ocene su preniske za gimnaziju, otac kaže da Emil kod kuće sve zna, da sa njim vežbaju svakog popodneva i čak u kolima ponavljaju tablicu množenja, da je na testu iz čitanja opet dobio samo četvorku (na nemačkoj skali 1–6) i da škola ne ume da nauči decu da čitaju i pišu. Ta situacija je prevedena na engleski, prilagođena telefonskom razgovoru i postala je treći scenario (`content/scenarios/school_transition.yaml`): dve pritužbe (škola ne daje Emilu pravu šansu; previše pritiska, test svake nedelje) i skrivena briga (bez gimnazije Emil neće stići do fakulteta).

TPCC je na nemačkom, pa je za proveru i primere izdvojen nasumičan uzorak (seme 7) i preveden na engleski jezičkim modelom: 154 rečenice nastavnika (Verbalizing po podtipovima, Paraphrasing, Structuring i rečenice bez tehnike) i 60 rečenica roditelja, po 12 iz svake faze (`content/tpcc/translated_sample.yaml`, `data/check_tpcc_sample.py`). Skripta `data/translate_tpcc_sample.py` proverava svaku prevedenu rečenicu prema korpusu: sve postoje, a govornik, faza i tehnika slažu se sa oznakama anotatora. Dve rečenice koje su anotatori označili kao tehniku nastavnika u transkriptu stoje u replici roditelja (u korpusu nedostaje oznaka govornika ili su dve replike spojene u jednu rečenicu), pa se, kao i u TPCC-u, računaju kao rečenice nastavnika. Sa `--llm` ista skripta ponovo prevodi iste rečenice jezičkim modelom iz `.env`. Nemačkog teksta u projektu nema; prevodi i scenario imaju istu licencu kao TPCC (CC BY-NC-SA 4.0).

- **Prepoznavanje tehnika.** Pre dopune pravila na polovini uzorka koju nismo gledali (razgovori sa parnim brojem) tačno je bilo 42%. Pravila za imenovanje emocije („I can hear a lot of frustration“), parafrazu („Do I understand correctly that…“, „you said that…“) i strukturisanje („we have five to eight minutes“, „let me sum up“, „meet again in two weeks“) dopunjena su samo na osnovu promašaja u drugoj polovini; na izdvojenoj polovini tačno je sada 58% (makro-F1 0,57), a na celom uzorku 52%.

| Tehnika | Preciznost | Odziv | F1 | Rečenica |
|---|---|---|---|---|
| Verbalizing (imenovanje emocije, pitanje o osećanju) | 0,93 | 0,26 | 0,40 | 55 |
| Paraphrasing | 0,81 | 0,43 | 0,56 | 30 |
| Structuring | 0,82 | 0,47 | 0,60 | 30 |
| bez tehnike | 0,37 | 1,00 | 0,54 | 39 |

  Kada pravila nađu tehniku, uglavnom su u pravu (preciznost 0,81–0,93), ali mnoge ne nađu. TPCC pod Verbalizing računa i pitanja i kratke signale pažnje („Mhm.“, „Okay.“): izjave o osećanju pravila prepoznaju u 13 od 20, a pitanja samo u 1 od 35, jer ih evaluator ne broji kao imenovanje emocije. Zato rečenice nastavnika, kada je podešen, čita jezički model (10.3), a ista skripta sa `--llm` meri i njega.
- **Ljutnja roditelja po fazama.** Merač po rečenici na 60 rečenica roditelja daje nivo 1 za 54 rečenice, a nivo 2 za ostalih 6. Roditelji u TPCC-u su zabrinuti, a ne ljuti, pa se putanja ljutnje iz TPCC-a ne može proceniti; uticaje strategija zato daje ESConv (10.1), a TPCC daje faze, tehnike i situaciju.
- **Primeri.** Kartice S2, S3 i STRUCT dobile su po jednu prevedenu rečenicu iz TPCC-a, a prompt jezičkog modela po dve za svaku tehniku.

### 10.3 Jezički model čita svaku rečenicu nastavnika

Kada je jezički model podešen (`CLASSIFIER_BACKEND=auto`), jedan poziv po replici označava svaku rečenicu nastavnika: strategije S1–S8, ponašanja A1–A3 i tehniku iz TPCC-a, a za celu repliku kaže koje pritužbe roditelja je nastavnik saslušao, a za koje je dao konkretan predlog. Prompt sadrži definicije strategija, primere iz ESConv-a i naših školskih rečenica i prevedene primere iz TPCC-a. Ponašanja A1–A3 koja nađu pravila uvek ostaju, jer od njih zavisi rast ljutnje. Ako poziv ne uspe ili odgovor nije ispravan JSON, rade pravila i klasifikator obučen na ESConv-u. Broj ljutnje i dalje računa model ljutnje.

### 10.4 Rezultati konačne verzije

Svi brojevi su u odeljku 8. Ukratko: na ciljnom nivou ljutnje je 95,9% replika roditelja u 100 nasumičnih razgovora (ostale za jedan nivo od njega), simulirani nastavnici dobijaju jasno različite ocene u sva tri scenarija (empatičan 100, nastavnik koji gubi glavu ili se brani 11–19), a 44 automatska testa prolaze.

## 11. Izvori

1. ESConv – GitHub repozitorijum: https://github.com/thu-coai/Emotional-Support-Conversation
2. Liu, S., Zheng, C., Demasi, O., Sabour, S., Li, Y., Yu, Z., Jiang, Y., & Huang, M. (2021). *Towards Emotional Support Dialog Systems*. ACL 2021: https://doi.org/10.18653/v1/2021.acl-long.269
3. Hill, C. E. (2009). *Helping Skills: Facilitating Exploration, Insight, and Action* (3. izd.). American Psychological Association.
4. Shaikh, O., Chai, V. E., Gelfand, M. J., Yang, D., & Bernstein, M. S. (2024). *Rehearsal: Simulating Conflict to Teach Conflict Resolution*. CHI '24: https://doi.org/10.1145/3613904.3642159
5. Logacheva, V., Dementieva, D., Ustyantsev, S., Moskovskiy, D., Dale, D., Krotova, I., Semenov, N., & Panchenko, A. (2022). *ParaDetox: Detoxification with Parallel Data*. ACL 2022, 6804–6818: https://aclanthology.org/2022.acl-long.469 (podaci: https://github.com/s-nlp/paradetox)
6. Atwell, K., Hassan, S., & Alikhani, M. (2022). *APPDIA: A Discourse-aware Transformer-based Style Transfer Model for Offensive Social Media Conversations*. COLING 2022, 6063–6074: https://aclanthology.org/2022.coling-1.530/ (podaci: https://github.com/sabithsn/APPDIA-Discourse-Style-Transfer)
7. Brooke, J. (1996). SUS: A „quick and dirty“ usability scale. U P. W. Jordan i sar. (ur.), *Usability Evaluation in Industry* (str. 189–194). Taylor & Francis.
8. Tech & Learning (2025). *Gemini's Guided Learning Mode From Google AI: What Educators Need to Know*: https://www.techlearning.com/how-to/geminis-guided-learning-mode-from-google-ai-what-educators-need-to-know
9. Hallmen, T., Gietl, K., Hillesheim, K., Friedrich, A., & André, E. (2026). *Annotating Conversational Phases and Communication Techniques: A Corpus of German Teacher-Parent Counseling Conversations*. LREC 2026, 6361–6372: https://aclanthology.org/2026.lrec-1.505/ (podaci: https://github.com/saveli/tpcc)
10. Lin, I. W., Sharma, A., Rytting, C. M., Miner, A. S., Suh, J., & Althoff, T. (2024). *IMBUE: Improving Interpersonal Effectiveness through Simulation and Just-in-time Feedback with Human-Language Model Interaction*. ACL 2024, 810–840: https://doi.org/10.18653/v1/2024.acl-long.47
11. Deng, Y., Lei, W., Lam, W., & Chua, T.-S. (2023a). *A Survey on Proactive Dialogue Systems: Problems, Methods, and Prospects*. IJCAI 2023, 6583–6591: https://doi.org/10.24963/ijcai.2023/738
12. Deng, Y., Liao, L., Chen, L., Wang, H., Lei, W., & Chua, T.-S. (2023b). *Prompting and Evaluating Large Language Models for Proactive Dialogues: Clarification, Target-guided, and Non-collaboration*. Findings of EMNLP 2023, 10602–10621: https://doi.org/10.18653/v1/2023.findings-emnlp.711
13. Feng, S., Lubis, N., Geishauser, C., Lin, H.-C., Heck, M., van Niekerk, C., & Gašić, M. (2022). *EmoWOZ: A Large-Scale Corpus and Labelling Scheme for Emotion Recognition in Task-Oriented Dialogue Systems*. LREC 2022, 4096–4113: https://aclanthology.org/2022.lrec-1.436/
14. Labat, S., Demeester, T., & Hoste, V. (2024). *EmoTwiCS: A Corpus for Modelling Emotion Trajectories in Dutch Customer Service Dialogues on Twitter*. Language Resources and Evaluation, 58(2), 505–546: https://doi.org/10.1007/s10579-023-09700-0
15. Demszky, D., Movshovitz-Attias, D., Ko, J., Cowen, A., Nemade, G., & Ravi, S. (2020). *GoEmotions: A Dataset of Fine-Grained Emotions*. ACL 2020, 4040–4054: https://doi.org/10.18653/v1/2020.acl-main.372 (podaci: https://github.com/google-research/google-research/tree/master/goemotions)
16. Hutto, C. J., & Gilbert, E. (2014). *VADER: A Parsimonious Rule-Based Model for Sentiment Analysis of Social Media Text*. ICWSM 2014, 216–225: https://doi.org/10.1609/icwsm.v8i1.14550
17. Lin, H.-C., Feng, S., Geishauser, C., Lubis, N., van Niekerk, C., Heck, M., Ruppik, B., Vukovic, R., & Gašić, M. (2023). *EmoUS: Simulating User Emotions in Task-Oriented Dialogues*. SIGIR 2023, 2526–2531: https://doi.org/10.1145/3539618.3592092
