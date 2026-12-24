"""Erzeugt die Farb-Variablen für Hell und Dunkel in src/index.css.

Quelle der Werte: Design 06 „Anlagenpass“. Zwei Sorten Variablen:
  1. Benannte Rollen (--frame, --paper, --cta …): die Grundwerte des Designs.
  2. Skalen 50 … 950 (--s-*, --akzent-* …): daraus gemischt. Die Seiten benutzen
     Tailwind-Paletten, tailwind.config.js lenkt sie auf diese Skalen um.
Aufruf: python scripts/theme_vars.py — schreibt zwischen die Marker
@@VARS-BEGIN@@ / @@VARS-END@@ in index.css. Alles als RGB-Kanäle, damit
Tailwinds /alpha-Modifier funktionieren.
"""
steps = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]

LIGHT = dict(frame='#dfdfd8', tab='#cdcec6', paper='#fcfcf7', ink='#232922', sub='#556057',
             line='#d5d7cd', rule='#bfc4b8', cta='#303e34', on='#ffffff', green='#236149',
             pale='#eef0e9', select='#dfeae2', draw='#e4eae4', blue='#2b587d', steel='#536257',
             gold='#855716', orange='#914220', red='#973528')
DARK = dict(frame='#191e1a', tab='#2c332e', paper='#222922', ink='#edf1e9', sub='#bcc6bd',
            line='#404940', rule='#59655b', cta='#cde2d2', on='#17271c', green='#88d7ad',
            pale='#2f3932', select='#304c3d', draw='#b7c8bd', blue='#9ccfff', steel='#c3d3c8',
            gold='#f2c887', orange='#ffae83', red='#ff998d')

# Skala → Farbrolle des Designs. „akzent“ ist das Blau (Auskunft, „im Druck“); die
# Hauptaktion und die Auswahl laufen über --cta und --select, nicht über eine Skala.
RAMPS = {'akzent': 'blue', 'rot': 'red', 'gruen': 'green', 'gelb': 'gold', 'rost': 'orange', 'lila': 'steel'}


def ch(h):
    h = h.lstrip('#')
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def mix(a, b, t):
    """a zu Anteil t, Rest b."""
    return '#' + ''.join(f'{round(x * t + y * (1 - t)):02x}' for x, y in zip(ch(a), ch(b)))


def lum(h):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (f(v) for v in ch(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def solid(c, ratio):
    """Farbe so weit abdunkeln, bis weiße Schrift darauf den Kontrast hält."""
    t = 1.0
    while contrast('#ffffff', mix(c, '#000000', t)) < ratio:
        t -= 0.01
    return mix(c, '#000000', t)


def light_ramp(c, p):
    black = '#000000'
    # 950–700 Tönung · 600 Vollton mit weißer Schrift · 500 Hover · 400–50 Schrift
    return [mix(c, black, .45), mix(c, black, .6), mix(c, black, .75), mix(c, black, .9), c,
            mix(c, black, .8), c, mix(c, p, .42), mix(c, p, .24), mix(c, p, .12), mix(c, p, .06)]


def dark_ramp(c, p):
    white = '#ffffff'
    return [mix(c, white, .2), mix(c, white, .4), mix(c, white, .6), mix(c, white, .85), c,
            mix(c, p, .72), solid(c, 5.0), solid(c, 6.6), mix(c, p, .3), mix(c, p, .17), mix(c, p, .09)]


def palettes(v, ramp):
    dark = ramp is dark_ramp
    # Flächen: 950/800 Papier · 900 Mulde · 700 Trennlinie · 600 kräftige Linie · 500/400 Zusatz · 300–50 Text
    s = [mix(v['ink'], '#ffffff' if dark else '#000000', .7), v['ink'], mix(v['ink'], v['sub'], .75),
         mix(v['ink'], v['sub'], .45), v['sub'], mix(v['sub'], v['paper'], .85),
         v['rule'], v['line'], v['paper'], v['pale'], v['paper']]
    out = {'s': s}
    for name, role in RAMPS.items():
        out[name] = ramp(v[role], v['paper'])
    # Schrift: wie s, nur 500–700 lesbar (die Seiten nutzen text-surface-600/700 als „gedämpft“).
    out['t'] = s[:5] + [mix(v['sub'], v['paper'], .96), mix(v['sub'], v['paper'], .93),
                        mix(v['sub'], v['paper'], .915)] + s[8:]
    return out


def edge(v, ratio=3.1):
    """Rand von Eingabefeldern: hellste Mischung, die 3:1 zu Papier und Mulde hält."""
    t = 0.0
    while min(contrast(mix(v['sub'], v['paper'], t), v[g]) for g in ('paper', 'pale')) < ratio:
        t += 0.01
    return mix(v['sub'], v['paper'], t)


def rgb(h):
    r, g, b = ch(h)
    return f'{r:>3} {g:>3} {b:>3}'


def block(sel, v, ramp, scheme):
    out = [f'{sel} {{']
    roles = list(v.items()) + [('edge', edge(v)), ('scrim', '#191e1a')]
    for i in range(0, len(roles), 6):
        out.append('  ' + '  '.join(f'--{k}: {rgb(c)};' for k, c in roles[i:i + 6]))
    for name, vals in palettes(v, ramp).items():
        pairs = list(zip(steps, vals))
        for part in (pairs[:6], pairs[6:]):
            out.append('  ' + '  '.join(f'--{name}-{n}: {rgb(c)};' for n, c in part))
    out += [f'  color-scheme: {scheme};', '}']
    return '\n'.join(out)


if __name__ == '__main__':
    import pathlib
    import re
    css = pathlib.Path(__file__).resolve().parent.parent / 'src' / 'index.css'
    gen = (block(':root,\n[data-theme="light"]', LIGHT, light_ramp, 'light') + '\n\n'
           + block('[data-theme="dark"]', DARK, dark_ramp, 'dark'))
    text = css.read_text(encoding='utf-8')
    if '@@VARS-BEGIN@@' not in text:
        raise SystemExit('Marker @@VARS-BEGIN@@ fehlt in index.css')
    new = re.sub(r'/\* @@VARS-BEGIN@@ \*/.*?/\* @@VARS-END@@ \*/',
                 lambda m: '/* @@VARS-BEGIN@@ */\n' + gen + '\n/* @@VARS-END@@ */', text, flags=re.S)
    css.write_text(new, encoding='utf-8')
    print('index.css aktualisiert')
