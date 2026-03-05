import json
from app.openai_client import generate_replacements_via_openai

def main():
    # Minimal, aber valide: summary + skills (ohne achievements/projects, damit keine Min-Bullet-Checks greifen)
    profile_blocks = {
        "summary": "Kevin Plath ist Business Analyst und IT-Consultant mit Fokus auf Prozessanalyse, Anforderungsmanagement und Qualitätssicherung. Er übersetzt fachliche Anforderungen in klare Spezifikationen, steuert Abstimmungen mit Stakeholdern und sorgt für nachvollziehbare Ergebnisse. Dabei verbindet er Struktur, Pragmatismus und Umsetzungsstärke.",
        "skills": (
            "Branchenkenntnisse\n"
            "> reguliertes Umfeld\n"
            "> komplexe Bestands-/Legacy-Landschaften\n"
            "> hohe Anforderungen an Dokumentation und Nachvollziehbarkeit\n"
            "> viele Stakeholder (Fachseite, IT, Betrieb)\n"
            "> Abnahme- und Übergabeorientierung\n"
            "\n"
            "Fachliche Kompetenz\n"
            "> Prozessanalyse & Soll-Ist-Design\n"
            "> Anforderungsmanagement / Requirements Engineering\n"
            "> Fachliche Spezifikation & Konzeption\n"
            "> Workshop-Moderation & Stakeholder-Management\n"
            "> Testmanagement & Abnahmevorbereitung\n"
            "\n"
            "Technische Kompetenz\n"
            "> SQL\n"
            "> Confluence\n"
        )
    }

    # Beispiel-Jobtext im Format, das dein Parser kennt (Aufgabe/Skills als Überschriften)
    job_text = """
Aufgabe:
- Aufnahme und Analyse von Ist-Prozessen in einer komplexen Systemlandschaft
- Moderation von Anforderungsworkshops mit Fachbereich und IT
- Erstellung fachlicher Spezifikationen und Abstimmung im Steuerkreis
- Vorbereitung von Tests und Abnahmen sowie Übergabe an den Betrieb

Skills:
- Prozessanalyse, Requirements Engineering, Dokumentation
- Stakeholder-Management und Workshop-Moderation
- Testmanagement, Abnahme, Qualitätssicherung
- Schnittstellenverständnis, Datenflüsse
"""

    out = generate_replacements_via_openai(profile_blocks, job_text)
    print(json.dumps(out, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
