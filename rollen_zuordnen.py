#!/usr/bin/env python3
"""Schritt 1: ordnet jeder wörtlichen Rede einen Sprecher zu -> rollen/NN.json
Aufruf: python rollen_zuordnen.py 01 02 ..."""
import argparse, asyncio, collections, json, os, re
from gemeinsam import ARTEN, Abbruch, HIER, TEXT_MODELL, alle, figuren, geschichte, post, sitzung, starte

REGELN = '''Du bereitest eine deutsche Geschichte als Hörspiel vor. Jede wörtliche Rede ist mit [Nummer] markiert. Bestimme für JEDE Nummer, wer spricht.
Figuren: {figuren}.
Regeln:
- Achte auf Redebegleitsätze davor UND danach, auf Anreden (wer mit Namen angesprochen wird, spricht gerade nicht) und auf den Wechsel im Dialog. Folgen zwei Reden ohne Erzähltext aufeinander, wechselt meist der Sprecher. Ein durch "sagte X" unterbrochener Satz hat denselben Sprecher.
- "wer": Liste mit genau einem Eintrag je Nummer, in der Form "12:Name". Keine Nummer auslassen.
- Nebenfiguren: kurzer eindeutiger Name (z.B. "Lehrerin"); jede einmal in "nebenfiguren" mit passender "art" eintragen.
- Sprechen mehrere zugleich, nimm die Figur, die am besten passt.
- Zitierte Wörter, Titel, Schilder, Begriffe, die niemand gerade ausspricht: "Erzähler".
- "regie": nur wo die Stimmung deutlich ist, für Nummernbereiche, 1-4 Wörter (z.B. "leise flüsternd", "kichernd", "streng"). Höchstens 25 Einträge.
- "gedanken": Zeilen OHNE Anführungszeichen, die komplett ein wörtlicher Gedanke einer Figur sind (z.B. nach "dachte sie:"). Zeile exakt kopieren. Nur ganze Zeilen, sonst weglassen.'''


def obj(**p): return {'type': 'object', 'additionalProperties': False, 'required': list(p), 'properties': p}
def liste(o): return {'type': 'array', 'items': o}


TEXT, ZAHL = {'type': 'string'}, {'type': 'integer'}
SCHEMA = obj(wer=liste(TEXT), nebenfiguren=liste(obj(name=TEXT, art={'type': 'string', 'enum': ARTEN})),
             regie=liste(obj(von=ZAHL, bis=ZAHL, wie=TEXT)), gedanken=liste(obj(zeile=TEXT, wer=TEXT)))
verbrauch = collections.Counter()


def nummeriert(text):
    """Setzt vor jede „Rede“ eine laufende Nummer."""
    n = 0

    def f(m):
        nonlocal n
        n += 1
        return f'[{n}]{m[0]}'
    return re.sub(r'„[^“]*“', f, text), n


async def frage(http, sem, regeln, kanon, text, n, extra=''):
    for _ in range(5):
        j = json.loads(await post(http, sem, '/chat/completions', json={
            'model': TEXT_MODELL, 'reasoning_effort': 'low',
            'messages': [{'role': 'system', 'content': regeln}, {'role': 'user', 'content': text + extra}],
            'response_format': {'type': 'json_schema', 'json_schema': {'name': 'rollen', 'strict': True, 'schema': SCHEMA}}}))
        for k in ('prompt_tokens', 'completion_tokens'):
            verbrauch[k] += j['usage'][k]
        try:
            d = json.loads(j['choices'][0]['message']['content'])
            d['rede'] = {int(a.strip(' []')): kanon(b) for a, b in (x.split(':', 1) for x in d['wer'])}
        except (ValueError, TypeError, KeyError):
            continue
        if sorted(d['rede']) == list(range(1, n + 1)):
            return d
        print('Antwort unvollständig, nochmal', flush=True)
    raise Abbruch('Zuordnung fehlgeschlagen')


async def eine(http, sem, F, nr, a):
    ziel = os.path.join(a.rollen, nr + '.json')
    if os.path.exists(ziel):
        print(nr, 'schon vorhanden, übersprungen')
        return
    alias = {x: name for name, f in F['figuren'].items() for x in f.get('auch', [])}
    def kanon(w): return alias.get(w.strip(), w.strip())
    regeln = REGELN.format(figuren=', '.join(f"{n} ({f['beschreibung']})" for n, f in F['figuren'].items()))
    _, titel, text = geschichte(a.texte, nr)
    text = titel + '\n' + text
    s, n = nummeriert(text)
    # zwei unabhängige Durchgänge; wo sie sich uneinig sind, entscheidet ein dritter
    x, y = await asyncio.gather(*(frage(http, sem, regeln, kanon, s, n) for _ in range(2)))
    rede, neben = x['rede'], y['nebenfiguren'] + x['nebenfiguren']
    strittig = [i for i in rede if rede[i] != y['rede'][i]]
    if strittig:
        z = await frage(http, sem, regeln, kanon, s, n, '\n\nPrüfe diese Nummern besonders sorgfältig: ' +
                        ', '.join(f"[{i}] ({rede[i]} oder {y['rede'][i]}?)" for i in strittig))
        for i in strittig:
            rede[i] = z['rede'][i]
        neben = z['nebenfiguren'] + neben
    regie = {}
    for r in x['regie']:
        if r['bis'] - r['von'] < 25:
            regie.update({str(i): r['wie'] for i in range(max(1, r['von']), min(n, r['bis']) + 1)})
    zeilen = {z.strip() for z in text.split('\n')}
    auch_y = {g['zeile'].strip() for g in y['gedanken']}
    gedanken = {g['zeile'].strip(): kanon(g['wer']) for g in x['gedanken']
                if g['zeile'].strip() in zeilen & auch_y and '„' not in g['zeile']}
    art = {kanon(p['name']): p['art'] for p in neben}
    fremd = {*rede.values(), *gedanken.values()} - {*F['figuren'], 'Erzähler'}
    with open(ziel, 'w', encoding='utf-8') as f:
        json.dump({'rede': {str(i): rede[i] for i in sorted(rede)}, 'regie': regie,
                   'art': {w: art.get(w, '-') for w in sorted(fremd)}, 'gedanken': gedanken, 'strittig': strittig},
                  f, ensure_ascii=False, indent=1)
    print(f'{nr}: {n} Reden, strittig: {strittig or "keine"}, Nebenfiguren: {sorted(fremd) or "keine"}', flush=True)


async def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('nr', nargs='+', help='Nummern der Geschichten, z. B. 01 02')
    p.add_argument('--texte', default=os.path.join(HIER, 'texte'))
    p.add_argument('--rollen', default=os.path.join(HIER, 'rollen'))
    p.add_argument('--figuren', default=None, help='andere figuren.json')
    a = p.parse_args()
    os.makedirs(a.rollen, exist_ok=True)
    F, sem = figuren(a.figuren), asyncio.Semaphore(24)
    async with sitzung() as http:
        await alle(eine(http, sem, F, nr, a) for nr in a.nr)
    print('Tokens:', dict(verbrauch))

if __name__ == '__main__':
    starte(main)
