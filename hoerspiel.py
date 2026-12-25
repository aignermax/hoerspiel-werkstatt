#!/usr/bin/env python3
"""Schritt 2: vertont Geschichten als Hörspiel, jede Figur mit eigener Stimme -> mp3/NN_*.mp3
Aufruf: python hoerspiel.py 01 02 ... [--budget 5]
Fertige Abschnitte liegen in .cache und werden bei einem Neustart nicht noch einmal bezahlt."""
import argparse, asyncio, difflib, hashlib, io, json, os, re, tempfile, wave
import aiohttp, imageio_ffmpeg
import numpy as np
from gemeinsam import Abbruch, HIER, HOER_MODELL, TTS_MODELL, alle, figuren, geschichte, post, sitzung, starte

SR = 24000                                        # Abtastrate der API (16 Bit, mono)
PREIS_SPRACHE, PREIS_HOEREN = .015, .003          # geschätzte $ je Minute, nur für die Kostenbremse
NEBEN = {'Mädchen': (['nova', 'alloy', 'sage'], 'ein Mädchen im Grundschulalter, helle junge Kinderstimme'),
         'Junge': (['fable', 'echo', 'verse'], 'ein Junge im Grundschulalter, helle junge Kinderstimme'),
         'Frau': (['alloy', 'sage', 'nova'], 'eine freundliche Frau'),
         'Mann': (['echo', 'ash', 'ballad'], 'ein freundlicher Mann'),
         'alte Frau': (['sage', 'alloy'], 'eine herzliche alte Dame'),
         'alter Mann': (['ballad', 'ash'], 'ein gemütlicher alter Mann'),
         'Tier': (['fable', 'ballad', 'verse'], 'ein lustiges Tier'),
         'Ding': (['fable', 'echo'], 'eine lustige sprechende Stimme'),
         'Gruppe': (['alloy', 'echo'], 'jemand aus einer fröhlichen Gruppe'),
         '-': (['alloy', 'echo'], 'eine Nebenfigur')}
# Sehr kurze Ausrufe spricht das Modell gern englisch aus. Deshalb kommt ein deutscher
# Anlaufsatz davor, der danach an der längsten Pause wieder abgeschnitten wird.
ANLAUF = 'In unserem Garten regnet es heute schon wieder.'
ANLAUF_REST = r'unserem garten|regnet es|schon wieder'


def besetzung(R, F):
    """-> {Sprecher: (Stimme, Anweisung)}. Nebenfiguren behalten ihre Stimme über alle Geschichten."""
    B = {'Erzähler': (F['erzaehler']['stimme'], F['erzaehler']['anweisung'])}
    for w in {*R['rede'].values(), *R['gedanken'].values()} - {'Erzähler'}:
        if w in F['figuren']:
            f = F['figuren'][w]
            B[w] = f['stimme'], f"Du bist {w} in einem Hörspiel: {f['klang']}"
        else:
            st, wie = NEBEN[R.get('art', {}).get(w, '-')]
            B[w] = (st[int(hashlib.md5(w.encode()).hexdigest(), 16) % len(st)],
                    f'Du bist {w} in einem Hörspiel: {wie}, natürlich und lebendig gesprochen.')
    return B


def zerlegen(text, R):
    """-> Liste (Sprecher, Text, Regie, neue Zeile?)"""
    teile, n = [], 0
    for z in (z.strip() for z in text.split('\n')):
        if not z: continue
        if z in R['gedanken']:
            teile.append((R['gedanken'][z], z, 'denkt leise für sich', True))
            continue
        neu = True
        for s in re.split(r'(„[^“]*“)', z):
            if s.startswith('„'):
                n += 1
                wer, t, regie = R['rede'].get(str(n), 'Erzähler'), s[1:-1], R['regie'].get(str(n), '')
            else:
                wer, t, regie = 'Erzähler', s.strip() if neu else s.strip(' ,'), ''
            if re.search(r'\w', t):
                teile.append((wer, t, regie, neu))
                neu = False
    if n != len(R['rede']):
        raise Abbruch(f"Text hat {n} Reden, die Rollendatei {len(R['rede'])}. Bitte die Rollen neu zuordnen.")
    zus = []                                      # aufeinanderfolgende Erzählzeilen am Stück sprechen lassen
    for wer, t, regie, neu in teile:
        if zus and t != 'Ende.' and wer == 'Erzähler' == zus[-1][0] and len(zus[-1][1]) + len(t) < 700:
            zus[-1] = (wer, zus[-1][1] + ('\n\n' if neu else ' ') + t, '', zus[-1][3])
        else:
            zus.append((wer, t, regie, neu))
    return zus


def norm(s):
    s = re.sub(r'[^a-zäöüß0-9]', '', re.sub(r'\bok\b', 'okay', s.lower()))
    return re.sub(r'(.)\1{2,}', r'\1', s)


def pegel(a):
    w = SR // 100
    return np.sqrt((a[:len(a) // w * w].reshape(-1, w) ** 2).mean(1)), w


def ohne_anlauf(b):
    """Schneidet den Anlaufsatz an der längsten Pause ab; leer, wenn keine Pause zu finden ist."""
    e, w = pegel(np.frombuffer(b[:len(b) // 2 * 2], '<i2').astype(np.float32))
    laut = np.where(e >= 200)[0]
    if not len(laut): return b''
    best, start = (0, 0), None
    for i in range(laut[0], laut[-1] + 1):
        if e[i] < 200:
            if start is None: start = i
        elif start is not None:
            if start > 150: best = max(best, (i - start, i))
            start = None
    return b'' if best[0] < 25 else b[max(0, best[1] - 6) * w * 2:]


def zuschnitt(b):
    """Stille an den Rändern weg, alle Stimmen gleich laut, weich ein- und ausgeblendet."""
    a = np.frombuffer(b[:len(b) // 2 * 2], '<i2').astype(np.float32)
    e, w = pegel(a)
    laut = np.where(e > 200)[0]
    if not len(laut): return a[:0]
    a = a[max(0, laut[0] * w - SR // 20):(laut[-1] + 1) * w + SR // 8]
    e, _ = pegel(a)
    a = a * min(2600 / np.sqrt((e[e > 200] ** 2).mean()), 28000 / max(1, np.abs(a).max()))
    a[:w] *= np.linspace(0, 1, w)
    a[-w:] *= np.linspace(1, 0, w)
    return a


def wav(b):
    o = io.BytesIO()
    with wave.open(o, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b[:len(b) // 2 * 2])
    return o.getvalue()


def guete(t, gehoert, b):
    """Wie gut passt das Gehörte zum Text? 1 = perfekt."""
    x, y = norm(t), norm(gehoert)
    def gleich(p, q): return difflib.SequenceMatcher(None, p, q, autojunk=False).ratio()
    q, dauer = gleich(x, y), len(zuschnitt(b)) / SR
    if not len(t) / 22 - .3 < dauer < len(t) / 9 + 1.5: q -= .5
    if len(t) >= 32:                              # Anfang und Schluss dürfen nicht verschluckt werden
        q = min(q, .3 + gleich(x[:14], y[:14]), .3 + gleich(x[-14:], y[-14:]))
    return q


class Studio:
    def __init__(self, http, F, a):
        self.http, self.F, self.a = http, F, a
        self.sem, self.reihe = asyncio.Semaphore(a.parallel), asyncio.Semaphore(8)
        self.sprache = self.pruefung = 0.         # Sekunden

    def kosten(self):
        return self.sprache / 60 * PREIS_SPRACHE + self.pruefung / 60 * PREIS_HOEREN

    async def hoeren(self, t, b):
        def form():
            f = aiohttp.FormData()
            f.add_field('model', HOER_MODELL)
            f.add_field('language', 'de')
            if len(t) < 20 and self.F.get('hoerhinweis'): f.add_field('prompt', self.F['hoerhinweis'])
            f.add_field('file', wav(b), filename='a.wav', content_type='audio/wav')
            return f
        r = json.loads(await post(self.http, self.sem, '/audio/transcriptions', data=form))['text']
        self.pruefung += len(b) / SR / 2
        return r

    async def sprich(self, B, teil):
        """-> (Güte, Gehörtes, Ton). Erzeugt so lange neu, bis das Gehörte zum Text passt."""
        wer, t, regie, _ = teil
        stimme, anw = B[wer]
        if wer != 'Erzähler':
            anw += (' Sprich akzentfreies Hochdeutsch, natürlich, nie schrill.' + (f' Jetzt: {regie}.' if regie else '')
                    + ' Sprich genau den Text, nichts sonst.')
        kurz, winzig = len(t) < 32, len(t) < 20
        p = os.path.join(self.a.cache, hashlib.sha256('|'.join((TTS_MODELL, stimme, anw, t)).encode()).hexdigest())
        if os.path.exists(p + '.json') and os.path.exists(p + '.pcm'):
            with open(p + '.json', encoding='utf-8') as f: d = json.load(f)
            with open(p + '.pcm', 'rb') as f: return d['guete'], d['gehoert'], f.read()
        best = None
        for v in range(8 if winzig else 4):
            mit = kurz and v % 2 == (0 if winzig else 1)      # abwechselnd mit und ohne Anlaufsatz
            # Kosten vorab reservieren, sonst starten viele Anfragen gleichzeitig an der Bremse vorbei
            erwartet = len(t) / 12 + (6 if mit else 1)
            if self.kosten() + erwartet / 60 * (PREIS_SPRACHE + PREIS_HOEREN) > self.a.budget:
                raise Abbruch(f'Kostenbremse bei {self.a.budget:g} $. Fertiges ist gespeichert, '
                                 'ein neuer Aufruf macht dort weiter.')
            self.sprache += erwartet
            self.pruefung += erwartet
            b = await post(self.http, self.sem, '/audio/speech', json=dict(
                model=TTS_MODELL, voice=stimme, response_format='pcm', input=f'{ANLAUF}\n\n…\n\n{t}' if mit else t,
                instructions=anw + (' Sprich den ersten Satz, mach dann zwei Sekunden Pause und sprich danach den Rest.' if mit else '')))
            self.sprache += len(b) / SR / 2 - erwartet
            self.pruefung -= erwartet
            if mit: b = ohne_anlauf(b)
            if len(b) < 4000: continue
            gehoert = await self.hoeren(t, b)
            q = guete(t, gehoert, b)
            if mit and re.search(ANLAUF_REST, gehoert.lower()) and not re.search(ANLAUF_REST, t.lower()): q -= .5
            if best is None or q > best[0]: best = q, gehoert, b
            if q > (.85 if winzig else .95): break
        if len(t) > 60 and '\n\n' in t and (best is None or best[0] < .93):   # Satz verschluckt: in zwei Hälften
            z = t.split('\n\n')
            m = len(z) // 2
            x, y = [await self.sprich(B, (wer, '\n\n'.join(h), regie, True)) for h in (z[:m], z[m:])]
            if best is None or min(x[0], y[0]) > best[0]:
                best = min(x[0], y[0]), x[1] + ' ' + y[1], x[2] + bytes(int(SR * .3) * 2) + y[2]
        if best is None: raise Abbruch('Kein brauchbarer Ton: ' + t)
        with open(p + '.pcm', 'wb') as f: f.write(best[2])
        with open(p + '.json', 'w', encoding='utf-8') as f:
            json.dump({'guete': best[0], 'gehoert': best[1], 'text': t}, f, ensure_ascii=False)
        return best

    async def eine(self, nr):
        name, titel, text = geschichte(self.a.texte, nr)
        ziel = os.path.join(self.a.ziel, name + '.mp3')
        if os.path.exists(ziel):
            print(nr, 'schon vorhanden, übersprungen')
            return
        pfad = os.path.join(self.a.rollen, nr + '.json')
        if not os.path.exists(pfad): raise Abbruch(f'{pfad} fehlt: zuerst rollen_zuordnen.py {nr} aufrufen')
        with open(pfad, encoding='utf-8') as f: R = json.load(f)
        B, T = besetzung(R, self.F), zerlegen(titel + '.\n' + text, R)
        async with self.reihe:
            E = await alle(self.sprich(B, t) for t in T)
            ton = [np.zeros(SR // 2)]
            for i, ((q, gehoert, b), (wer, t, _, neu)) in enumerate(zip(E, T)):
                if q < (.75 if len(t) < 32 else .93):
                    print(f'bitte anhören: {nr} #{i} {q:.2f} {wer}: {t[-70:]!r} gehört: {gehoert[-70:]!r}')
                ton += [np.zeros(int(SR * ((.9 if i == 1 else .42) if neu else .16))), zuschnitt(b)]
            ton.append(np.zeros(SR * 2))
            await self.mp3(np.concatenate(ton), ziel, titel, nr)
        print(f'OK {ziel} ({sum(map(len, ton)) / SR / 60:.1f} min)', flush=True)

    async def mp3(self, ton, ziel, titel, nr):
        # 44,1 kHz mit konstanter Bitrate läuft auch auf einfachen USB-Playern und Weckern
        p = await asyncio.create_subprocess_exec(
            imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-y', '-f', 's16le', '-ar', str(SR), '-ac', '1', '-i', 'pipe:0',
            '-af', 'loudnorm=I=-18:TP=-2,asetpts=N/SR/TB', '-ar', '44100', '-ac', '1', '-b:a', '96k', '-id3v2_version', '3',
            '-metadata', f'title={titel}', '-metadata', f"album={self.F.get('album', 'Hörspiel')}",
            '-metadata', f'track={int(nr)}', '-f', 'mp3', ziel + '.teil', stdin=asyncio.subprocess.PIPE)
        await p.communicate(ton.clip(-32767, 32767).astype('<i2').tobytes())
        if p.returncode: raise Abbruch(f'ffmpeg-Fehler bei {ziel}')
        os.replace(ziel + '.teil', ziel)


async def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('nr', nargs='+', help='Nummern der Geschichten, z. B. 01 02')
    for o, d in (('texte', 'texte'), ('rollen', 'rollen'), ('ziel', 'mp3'), ('cache', '.cache')):
        p.add_argument('--' + o, default=os.path.join(HIER, d))
    p.add_argument('--figuren', default=None, help='andere figuren.json')
    p.add_argument('--budget', type=float, default=5, help='Kostenbremse in $ je Aufruf, geschätzt (Vorgabe 5)')
    p.add_argument('--parallel', type=int, default=32, help='gleichzeitige Anfragen')
    a = p.parse_args()
    os.makedirs(a.ziel, exist_ok=True); os.makedirs(a.cache, exist_ok=True)
    async with sitzung() as http:
        s = Studio(http, figuren(a.figuren), a)
        try:
            await alle(s.eine(nr) for nr in a.nr)
        finally:
            print(f'{s.sprache / 60:.1f} min erzeugt, {s.pruefung / 60:.1f} min geprüft, geschätzt {s.kosten():.2f} $')

if __name__ == '__main__':
    starte(main)
