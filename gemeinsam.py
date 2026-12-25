"""Gemeinsame Bausteine: Einstellungen, API-Zugriff, Figuren."""
import asyncio, json, os, re, sys
import aiohttp

HIER = os.getcwd()        # Projektordner mit texte/, rollen/, figuren.json und .env
API = os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1')
TTS_MODELL = os.environ.get('TTS_MODELL', 'gpt-4o-mini-tts')
HOER_MODELL = os.environ.get('HOER_MODELL', 'gpt-4o-mini-transcribe')
TEXT_MODELL = os.environ.get('TEXT_MODELL', 'gpt-5.1')
ARTEN = ['Mädchen', 'Junge', 'Frau', 'Mann', 'alte Frau', 'alter Mann', 'Tier', 'Ding', 'Gruppe', '-']


class Abbruch(Exception):
    """Fehler, der dem Benutzer als einfache Meldung gezeigt wird."""


async def alle(aufgaben):
    """Wie gather, aber bei einem Fehler laufen begonnene (bezahlte) Anfragen noch zu Ende und werden gespeichert."""
    E = await asyncio.gather(*aufgaben, return_exceptions=True)
    for e in E:
        if isinstance(e, BaseException):
            raise e
    return E


def starte(main):
    try:
        asyncio.run(main())
    except Abbruch as e:
        sys.exit(f'ABBRUCH: {e}')


def key():
    k = os.environ.get('OPENAI_API_KEY', '')
    p = os.path.join(HIER, '.env')
    if not k and os.path.exists(p):
        with open(p, encoding='utf-8') as f:
            m = re.search(r'^OPENAI_API_KEY=(.*)$', f.read(), re.M)
        k = m[1].strip().strip('"\'') if m else ''
    return k or sys.exit('Kein API-Key: bitte in .env eintragen (siehe .env.beispiel)')


def figuren(pfad=None):
    pfad = pfad or os.path.join(HIER, 'figuren.json')
    if not os.path.exists(pfad):
        sys.exit(f'{pfad} fehlt. Bitte im Projektordner aufrufen (Vorlage: figuren.json im Repository).')
    with open(pfad, encoding='utf-8') as f:
        return json.load(f)


def geschichte(ordner, nr):
    """-> (Dateiname ohne Endung, Titel, Text)"""
    treffer = [f for f in sorted(os.listdir(ordner) if os.path.isdir(ordner) else []) if f.startswith(nr + '_') and f.endswith('.txt')]
    if len(treffer) != 1:
        sys.exit(f'Zu Nummer {nr} gibt es {len(treffer)} Textdateien in {ordner}, erwartet wird genau eine.')
    with open(os.path.join(ordner, treffer[0]), encoding='utf-8') as f:
        titel, _, text = f.read().partition('\n')
    return treffer[0][:-4], titel.strip(), text


def sitzung():
    return aiohttp.ClientSession(headers={'Authorization': 'Bearer ' + key()},
                                 timeout=aiohttp.ClientTimeout(total=600))


async def post(http, sem, pfad, **kw):
    """POST mit Wiederholung. Werte dürfen Funktionen sein (Formulare lassen sich nur einmal senden)."""
    fehler = ''
    for versuch in range(8):
        try:
            async with sem, http.post(API + pfad, **{k: (x() if callable(x) else x) for k, x in kw.items()}) as r:
                if r.status == 200:
                    return await r.read()
                fehler = f'OpenAI {r.status}: {(await r.text())[:300]}'
                if r.status in (400, 401, 403, 404) or 'insufficient_quota' in fehler:
                    raise Abbruch(fehler)
        except (aiohttp.ClientError, asyncio.TimeoutError) as x:
            fehler = repr(x)
        await asyncio.sleep(2 ** versuch)
    raise Abbruch('Zu viele Fehlversuche: ' + fehler)
