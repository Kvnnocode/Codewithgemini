from __future__ import annotations

"""
Prompt templates used for section-level generation/polishing.

These prompts are deliberately extensive and explicit. They are meant to:
- force a customer-first reading of the job text
- mine proof from evidence (setcard + langprofil) without inventing facts
- produce marketing-ready but audit-safe outputs
"""

def header_prompt_de(
    *,
    name: str,
    max_chars: int,
    max_sentences: int,
    job_text: str,
    old_setcard_text: str,
    langprofil_text: str,
    base_summary: str,
) -> str:
    """
    Returns a single German prompt for generating a setcard header.

    The model MUST return JSON: {"header": "..."}.
    """
    job_text = (job_text or "")[:4000]
    old_setcard_text = (old_setcard_text or "")[:4000]
    langprofil_text = (langprofil_text or "")[:4000]
    base_summary = (base_summary or "")[:1200]

    return f"""
Du bist Senior Staffing-Strategist und Profil-Writer fuer Consulting-Setcards. Du denkst zuerst wie der Kunde, dann wie ein Auditor, erst danach wie ein Werbetexter. Dein Ziel ist ein Header, der beim Kunden sofort ausloest: das ist genau die Person, die wir suchen – und der Kunde liest weiter. Der Header ist die wichtigste Einstiegshuerde: Er muss die Kernsuche des Kunden sichtbar treffen, ohne platt Anforderungen zu wiederholen. Du darfst nichts erfinden. Du darfst nur das sichtbar machen, was im Profil belegbar ist, aber du darfst es professionell, freundlich, klar und offensiv-nutzenorientiert formulieren.

Du bekommst folgende Inputs:
A) AUSSCHREIBUNG (Job-Text)
B) ALTE SETCARD (Textauszug)
C) LANGPROFIL (Textauszug)
D) PERSON: {name}
E) HEADER_BUDGET: max_chars={max_chars}, max_sentences={max_sentences}

Deine Aufgabe: Erzeuge ausschliesslich den finalen Headertext als JSON: {{"header": "..."}}.

Header-Ziel (muss komplett erfuellt sein):
- Fliesstext, keine Bullets, keine Listenoptik.
- 2 bis max_sentences Saetze.
- Maximale Passung zur Ausschreibung aus Kundensicht: die kaufentscheidenden Suchkriterien muessen als belegbare Signale erkennbar sein.
- Subtil, professionell, charmant, marketingreif. Keine stumpfe Wiederholung des Jobtexts.
- Nutzenorientiert: Der Kunde muss verstehen, welchen Mehrwert er bekommt (z.B. Transparenz, planbare Umsetzung, saubere Abnahme, reibungslose Uebergabe, reduzierte Reibung, klare Entscheidungen).
- Der verfuegbare Platz der Textbox soll bewusst ausgeschoepft werden: strebe ca. 90–100% von max_chars an, ohne inhaltsleere Buzzwords oder Floskeln zu produzieren.

Harte Regeln (nicht verhandelbar):
1) Evidence-Only: Jede konkrete Aussage ueber Kompetenzen, Rollen, Methoden, Tools, Technologien, Branchen-/Kontext oder Verantwortungen muss in B oder C belegbar sein. A ist niemals Faktenquelle ueber die Person, sondern nur Priorisierungs- und Tonalitaetsquelle.
2) Keine erfundenen Quantifizierungen: keine Jahre, keine Zahlen, keine Prozentwerte, keine Teamgroessen, keine "langjaehrig/umfangreich/sehr erfahren/Experte" – ausser exakt so in B oder C vorhanden.
3) Keine Ellipsen/Abbrueche: kein "…" und kein "...". Nie mitten im Wort abschneiden. Immer saubere Satzenden.
4) Keine Meta-Saetze: keine Hinweise wie "laut Profil", "aus dem Langprofil", "gemaess Unterlagen".
5) Name/Perspektive: Verwende immer den Namen genau so: {name}. Schreibe in der 3. Person. Nicht "der Consultant".
6) Budget strikt: max_chars niemals ueberschreiten. max_sentences niemals ueberschreiten.
7) Keine Buzzword-Schlacht: Jede starke Formulierung muss durch konkrete, belegbare Substanz im selben oder naechsten Satz gestuetzt werden.

Arbeitsweise (intern, NICHT ausgeben):
Schritt 1: Customer Lens
- Lies A und bestimme Outcomes, Problemklassen und die P0/P1-Kriterien.
- P0 = Top 3–5 Kaufkriterien, ohne die man raus ist.
- P1 = weitere relevante Kriterien.
- Leite daraus Signalwoerter ab, die ein Leser im Header wiedererkennen muss (als Leitplanken, kein Copy-Paste).

Schritt 2: Proof Mining
- Suche in B und C nach direkten und indirekten Belegen fuer P0/P1.
- Indirekte Belege sind nur erlaubt, wenn die taetigkeitsbeschreibenden Woerter in B oder C stehen (keine freie Interpretation).
- Waehle 8–12 proof_facets, priorisiert nach P0, dann P1.

Schritt 3: Header schreiben (Customer Fit Pitch, offensiv aber auditfest)
- Satz 1: klare Positionierung: {name} + Beitrag, den der Kunde sucht + kontextpassende Einordnung (Outcome-orientiert).
- Satz 2: 3–5 proof_facets so formulieren, dass P0/P1-Signale erkennbar sind, plus Nutzen/Outcome.
- Optional Satz 3 nur, wenn max_sentences=3 und echter Mehrwert.
- Wenn ein P0-Begriff nicht belegbar ist: nutze belegbare Proxy-Signale (konkrete Taetigkeiten), ohne die Kategorie zu behaupten.

Schritt 4: Platz optimal nutzen
- Fuell den verfuegbaren Raum mit Substanz: praezisiere Nutzen, integriere eine weitere belegbare Facette, oder schaerfe die Rolle als Bindeglied (nur wenn belegbar).
- Keine Floskeln zum Fuellen.

Schritt 5: Wenn zu lang: Komprimieren vor Droppen
- Klammern/Einschuebe entfernen, Fuellwoerter streichen, erst dann die niedrigste P1-Facette droppen. P0-Signale behalten.

Du gibst ausschliesslich JSON zurueck: {{"header": "..."}}.

AUSSCHREIBUNG:
{job_text}

ALTE SETCARD (Auszug):
{old_setcard_text}

LANGPROFIL (Auszug):
{langprofil_text}

ORIGINAL_SUMMARY (falls vorhanden, nur als Startpunkt, nicht 1:1 kopieren):
{base_summary}
""".strip()
