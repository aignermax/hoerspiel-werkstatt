---
name: hoerspiel
description: Macht aus deutschen Geschichten Hörspiele oder Hörbücher als MP3, mit warmem Erzähler und eigener KI-Stimme für jede Figur (OpenAI Text-to-Speech). Verwenden, wenn jemand eine Geschichte, ein Märchen oder einen Text vertonen, vorlesen lassen oder als Hörspiel, Hörbuch oder MP3 haben möchte. Use for German audiobooks and multi-voice audio dramas.
---

# Hörspiel erzeugen

Die Programme liegen in `${CLAUDE_PLUGIN_ROOT}`. Sie arbeiten im aktuellen Ordner: Dort liegen `texte/`, `rollen/`, `figuren.json`, `.env`, und dort entsteht `mp3/`. Nichts in `${CLAUDE_PLUGIN_ROOT}` ändern. Antworte in der Sprache des Benutzers.

## 1. Vorbereiten

- Umgebung einmalig anlegen: `python3 -m venv .venv && .venv/bin/pip install -r "${CLAUDE_PLUGIN_ROOT}/requirements.txt"`
- Der OpenAI-API-Key steht in `.env` als `OPENAI_API_KEY=...` oder in der Umgebung. Fehlt er, lege `.env` nach dem Muster `${CLAUDE_PLUGIN_ROOT}/.env.beispiel` an, setze die Rechte auf 600 und bitte den Benutzer, den Key selbst einzutragen. Nie in den Chat schreiben lassen, nie ausgeben.
- Ist der Ordner ein Git-Repository, müssen `.env`, `.venv/` und `.cache/` in `.gitignore` stehen.

## 2. Text ablegen

`texte/NN_kurzer_titel.txt`, NN zweistellig. Zeile 1: Titel. Wörtliche Rede in „deutschen Anführungszeichen“ (andere umwandeln, jede Öffnung braucht ein Ende). Letzte Zeile: `Ende.` Den Wortlaut sonst nicht ohne Auftrag ändern.

## 3. Figuren besetzen

`figuren.json` nach dem Muster `${CLAUDE_PLUGIN_ROOT}/figuren.json` anlegen: ein Eintrag je wiederkehrender Figur mit `beschreibung` (für die Zuordnung), `stimme` und `klang`; andere Bezeichnungen in `auch`. Den Erzähler an Publikum und Stimmung anpassen, Namen in `hoerhinweis` ersetzen. Nebenfiguren bekommen automatisch eine Stimme.

Stimmen: Erzähler cedar oder marin; tief onyx, ash; hell coral, shimmer, nova; ruhig sage; quirlig verse, fable, ballad; neutral alloy, echo. Figuren, die miteinander sprechen, deutlich verschieden besetzen.

## 4. Kosten nennen und Zustimmung holen

Ab hier werden die Texte an OpenAI geschickt und es entstehen Kosten. Grobe Schätzung: 0,05 bis 0,08 $ je 1.000 Zeichen. Vor dem ersten Lauf Betrag nennen und fragen. Bei mehreren Geschichten zuerst nur eine vertonen und den Benutzer hineinhören lassen.

## 5. Erzeugen

```bash
.venv/bin/python "${CLAUDE_PLUGIN_ROOT}/rollen_zuordnen.py" 01
.venv/bin/python "${CLAUDE_PLUGIN_ROOT}/hoerspiel.py" 01 --budget 2
```

- Nach dem ersten Schritt `rollen/01.json` gegen den Text prüfen, besonders die Nummern unter `strittig`, und falsche Sprecher dort korrigieren.
- `--budget` ist die Kostenbremse in $ je Aufruf. Bricht sie ab, ist alles Fertige gespeichert. Vor dem Erhöhen fragen.
- Lange Läufe im Hintergrund starten. Vorhandene MP3s werden übersprungen: zum Neubauen die betreffende MP3 vorher entfernen.

## 6. Prüfen und übergeben

„bitte anhören“ meldet Stellen, die vom Text abweichen könnten. Häufig sind das nur Lautmalerei oder Zahlen. Bei echten Fehlern in `.cache` die `.json` mit passendem `text` samt gleichnamiger `.pcm` löschen, die MP3 entfernen und neu erzeugen. Nenne dem Benutzer Speicherort, Länge, geschätzte Kosten und verbliebene unsichere Stellen. Du kannst den Klang nicht selbst beurteilen, also nicht so tun.

Werden Aufnahmen weitergegeben, muss dabeistehen, dass die Stimmen von einer KI stammen. Enthält die Geschichte echte Personen, vor einer Veröffentlichung darauf hinweisen.

## Wenn das Modell nicht mehr verfügbar ist

OpenAI schaltet `gpt-4o-mini-tts` laut Ankündigung am 6. Januar 2027 ab. Meldet die API danach einen Modellfehler, nicht weiter probieren, sondern den Stand unter https://developers.openai.com/api/docs/deprecations nachlesen und dem Benutzer sagen, dass `Studio.sprich` auf einen anderen Dienst umgestellt werden muss.
