# Hörspiel-Werkstatt

Macht aus deutschen Geschichten im Textformat Hörspiele: Ein Erzähler liest, und jede Figur spricht mit ihrer eigenen Stimme. Heraus kommt eine MP3 je Geschichte, die auch auf einfachen USB-Playern und Weckern läuft.

> **Stimmen und Beispieltext sind KI-erzeugt.** Wer Aufnahmen weitergibt, muss nach den Nutzungsregeln von OpenAI deutlich darauf hinweisen, dass die Stimmen von einer KI stammen.

> **Achtung, Abschaltung:** OpenAI stellt das verwendete Sprachmodell `gpt-4o-mini-tts` laut [Ankündigung](https://developers.openai.com/api/docs/deprecations) am 6. Januar 2027 ab. Danach muss der Teil, der die Sprache erzeugt (`Studio.sprich` in `hoerspiel.py`), auf einen anderen Dienst umgestellt werden.

## Als Skill in Claude Code

```
/plugin marketplace add aignermax/hoerspiel-werkstatt
/plugin install hoerspiel-werkstatt@hoerspiel-werkstatt
```

Danach im Ordner mit den eigenen Geschichten zum Beispiel schreiben: „Mach aus dieser Geschichte ein Hörspiel“, oder den Skill direkt mit `/hoerspiel-werkstatt:hoerspiel` aufrufen. Claude richtet alles ein, schlägt Stimmen vor und fragt, bevor Kosten entstehen. Ein eigener OpenAI-API-Key ist nötig.

## Ohne Claude Code einrichten

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.beispiel .env        # und den eigenen OpenAI-API-Key eintragen
```

## Benutzen

```bash
.venv/bin/python hoerspiel.py 01           # Beispielgeschichte -> mp3/
```

Für eine eigene Geschichte:

1. Text als `texte/02_mein_titel.txt` speichern. Erste Zeile: Titel. Wörtliche Rede in „deutschen Anführungszeichen“. Letzte Zeile: `Ende.`
2. Wiederkehrende Figuren mit Beschreibung, Stimme und Klang in `figuren.json` eintragen. Nebenfiguren bekommen automatisch eine passende Stimme.
3. `.venv/bin/python rollen_zuordnen.py 02` bestimmt, wer welchen Satz spricht. Das Ergebnis steht in `rollen/02.json` und lässt sich von Hand korrigieren. Unter `strittig` stehen die unsicheren Stellen.
4. `.venv/bin/python hoerspiel.py 02 --budget 5`

Mögliche Stimmen: alloy, ash, ballad, cedar, coral, echo, fable, marin, nova, onyx, sage, shimmer, verse.

## Wie es funktioniert

- **Sprecher:** Ein Sprachmodell ordnet jede Rede zweimal unabhängig zu. Bei Uneinigkeit entscheidet ein dritter Durchgang.
- **Prüfung:** Jeder erzeugte Abschnitt wird wieder in Text umgewandelt und mit der Vorlage verglichen. Passt er nicht, wird er neu erzeugt. Was unsicher bleibt, meldet das Programm mit „bitte anhören“.
- **Kurze Ausrufe:** „Komm!“ klingt sonst schnell englisch. Deshalb spricht das Modell vorher einen deutschen Satz, der wieder abgeschnitten wird.
- **Kosten:** Fertige Abschnitte liegen in `.cache` und werden nie doppelt bezahlt. `--budget` bricht bei den geschätzten Kosten ab. Als Anhaltspunkt: 77 Geschichten mit zusammen knapp 16 Stunden haben geschätzt unter 40 $ gekostet.

## Privatsphäre

Die Texte werden zur Verarbeitung an OpenAI geschickt. `.gitignore` hält eigene Geschichten, Rollendateien, MP3s und den API-Key aus dem Repository heraus. **Eigene Figuren in `figuren.json` werden dagegen mitgespeichert:** Wer echte Namen verwendet, legt die Datei besser nach `privat/` und ruft beide Programme mit `--figuren privat/figuren.json` auf.

## Lizenz

Code: MIT, siehe `LICENSE`. Beispielgeschichte: CC0.
