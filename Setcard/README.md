Setcard Generator Web-App (MVP)

Zweck
- Upload: Profil-Setcard (.pptx) + Ausschreibungs-PDF
- Ergebnis: angepasste Setcard (.pptx) als Download
- Optional: wenn OPENAI_API_KEY gesetzt ist, wird die Textausrichtung per OpenAI Responses API deutlich besser.

Start (Docker)
1) Kopiere .env.example nach .env und trage optional OPENAI_API_KEY ein
2) docker compose up --build
3) Browser: http://localhost:8000

Start (lokal, ohne Docker)
1) cd backend
2) python -m venv .venv && source .venv/bin/activate  (Windows: .venv\Scripts\activate)
3) pip install -r requirements.txt
4) python -m app.main
5) Browser: http://localhost:8000

Hinweise
- Der MVP ist auf das übliche 1-Slide-adesso-Setcard-Layout optimiert.
- Falls ein Kollege ein abweichendes Layout nutzt, versucht der Generator auf Überschriften-basierte Heuristiken zu fallen.
- API Keys gehören niemals in den Browser. Die App ruft die API serverseitig auf.
