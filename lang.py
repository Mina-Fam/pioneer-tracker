"""Other languages. The program is written in English; every text goes through tr() just before it is shown. Names of items and buildings come from the game's own files in that language,
the rest from lang/<code>.txt, one a line: English text with {} for what changes = the same in that language, {} in the same order or {0} {1} in another."""
import glob, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = {'en': 'English', 'af': 'Afrikaans', 'ar': 'العربية', 'bg': 'Български', 'ca': 'Català', 'cs': 'Čeština', 'da': 'Dansk', 'de': 'Deutsch', 'el': 'Ελληνικά', 'eo': 'Esperanto', 'es-419': 'Español (LatAm)', 'es-ES': 'Español', 'et': 'Eesti', 'fa': 'فارسی', 'fi': 'Suomi', 'fr': 'Français',
         'he': 'עברית', 'hi': 'हिन्दी', 'hr': 'Hrvatski', 'hu': 'Magyar', 'ia-001': 'English (plain joke)', 'id': 'Indonesia', 'it': 'Italiano', 'ja': '日本語', 'ko': '한국어', 'kw': 'Kernewek', 'lb': 'Lëtzebuergesch', 'lt': 'Lietuvių', 'lv': 'Latviešu', 'mt': 'Malti', 'nl': 'Nederlands',
         'no': 'Norsk', 'pl': 'Polski', 'pt-BR': 'Português (BR)', 'pt-PT': 'Português', 'ro': 'Română', 'ru': 'Русский', 'sk': 'Slovenčina', 'sr-Cyrl': 'Српски', 'sr-Latn': 'Srpski', 'sv': 'Svenska', 'th': 'ไทย', 'tr': 'Türkçe', 'uk': 'Українська', 'vi': 'Tiếng Việt', 'vo': 'English (Shakespeare)', 'zh-Hans': '简体中文', 'zh-Hant': '繁體中文'}
now, exact, shapes, memo, missing = 'en', {}, [], {}, set()


def full():
    """Languages whose texts are translated, not only the names."""
    return ['en'] + sorted(os.path.basename(p)[:-4] for p in glob.glob(os.path.join(HERE, 'lang', '*.txt')))


def read_docs(path):
    with open(path, encoding='utf-16') as f: groups = json.load(f)
    return {x['ClassName']: (x.get('mDisplayName') or '').replace('\xa0', ' ').strip() for g in groups for x in g['Classes'] if x.get('mDisplayName')}


def game_names(code, docs, keep):
    """{English name: name in this language} from the game files next to docs (en-US.json). Kept in the folder keep, because reading them takes a moment."""
    if not docs: return {}
    other = os.path.join(os.path.dirname(docs), code + '.json'); store = os.path.join(keep, f'names_{code}.json')
    try: stamp = [os.path.getmtime(docs), os.path.getmtime(other)]
    except OSError: return {}
    try:
        with open(store, encoding='utf-8') as f: old = json.load(f)
        if old['stamp'] == stamp: return old['names']
    except (OSError, ValueError, KeyError): pass
    a, b = read_docs(docs), read_docs(other); out = {}
    for k, n in a.items():
        if '" or "' in b.get(k, ''): continue      # a note of a translator that was left in the game (Estonian)
        if b.get(k) and (n not in out or k.startswith('Desc_')): out[n] = b[k]
        if n.startswith('Alternate: ') and b.get(k): out.setdefault(n[11:], re.split(r'\s*[:\uff1a]\s*', b[k], maxsplit=1)[-1])      # special recipes, without the word in front
    try:
        with open(store, 'w', encoding='utf-8') as f: json.dump({'stamp': stamp, 'names': out}, f, ensure_ascii=False)
    except OSError: pass
    return out


def use(code, docs=None, keep=None):
    """Switches to a language."""
    global now
    now = code if code in NAMES else 'en'; exact.clear(); shapes.clear(); memo.clear(); missing.clear()
    if now == 'en': return
    try: exact.update({k: v for k, v in game_names(now, docs, keep).items() if v})
    except Exception: pass                        # the game files look different than expected: names stay English
    try:
        with open(os.path.join(HERE, 'lang', now + '.txt'), encoding='utf-8') as f: texts = dict(l.rstrip('\n').split(' = ', 1) for l in f if ' = ' in l)
    except (OSError, ValueError): texts = {}
    for k, v in texts.items():
        if '{}' not in k: exact[k] = v
        else:
            n = iter(range(99)); v = re.sub(r'\{\}', lambda m: '{%d}' % next(n), v)
            gap = r'((?:(?!\. |\n|  -  ).)+?)'; p = gap.join(map(re.escape, k.split('{}')))      # one gap never runs into the next sentence
            if k.startswith('{} {}'): p = r'([^A-Za-z]+?)' + p[len(gap):]      # 30 Copper Ore a minute: a number first, never half a name
            shapes.append((len(k), re.compile(p, re.S), v))
    shapes.sort(key=lambda x: -x[0])


def tr(t):
    """The text in the chosen language. What is not known stays English."""
    if now == 'en' or not isinstance(t, str) or not re.search('[A-Za-z]', t): return t
    if t not in memo:
        if len(memo) > 5000: memo.clear()
        memo[t] = find(t)
    return memo[t]


SIGNS = re.compile('^([\\s\u25b8\u25be\u25b4\u2713\u2610\u2611]*)(.*?[^\\s\u25b8\u25be\u25b4\u2713\u2610\u2611])([\\s\u25b8\u25be\u25b4\u2713\u2610\u2611]*)$')


def flow(t, width=None, room=0):
    """Text for a widget. Windows lays every line out from left to right, so in Arabic, Persian and Hebrew each line gets a hidden mark
    that turns it around. To mark every line the text is wrapped here: width measures a piece of text, room is how wide a line may be."""
    if now not in ('ar', 'fa', 'he') or not re.search('[\u0590-\u08ff]', t): return t
    out = []
    for l in t.split('\n'):
        line = None
        for w in l.split(' '):
            more = w if line is None else line + ' ' + w
            if line and line.strip() and room and width(more) > room: out.append(line); line = w
            else: line = more
        out.append(line)
    return '\n'.join(re.sub(SIGNS, '\\1\u202b\\2\u202c\\3', x) for x in out)      # arrows and ticks come from another font and are drawn apart


def known(t):
    if t in exact: return exact[t]
    if t.isupper() and len(t) > 2:
        for k, v in exact.items():
            if len(k) == len(t) and k.upper() == t: return v.upper()
    if t.endswith('s') and t[:-1] in exact: return exact[t[:-1]]      # 8 Constructors: the name as the game writes it
    for _, p, v in shapes:
        m = p.fullmatch(t)
        if m:
            g = [tr(x) for x in m.groups()]; return re.sub(r'\{(\d+)\}', lambda x: g[int(x.group(1))], v)


def find(t):
    v = exact.get(t) or (known(t[:-1]) if len(t) > 9 and t[-1] in '.:' else None)      # without the dot, so it cannot end up in the middle
    m = v is None and re.match('[\u2713\u25b8\u25be] +(?=.)', t)      # the tick of a lit button, the arrow of a line that opens
    if m: return m.group() + tr(t[m.end():])
    if t[:5] == 'FIX: ': return tr('FIX') + ': ' + tr(t[5:])      # else a general sentence swallows it
    if v is not None: return v if t in exact else v + ('\u3002' if t[-1] == '.' and now[:2] in ('ja', 'zh') else t[-1])
    m = re.fullmatch(r'(\W*\d+\.\s+)?(\d[\d.,]* [^+.:]+(?: \+ \d[\d.,]* [^+.:]+)+)', t)      # 3.  2 Coal Generators + 1 Water Extractor
    if m: return (m.group(1) or '') + ' + '.join(tr(x) for x in m.group(2).split(' + '))
    m = re.fullmatch(r'([^:.]+: )(-?[\d.,]+ x [^:]+)', t)      # Machines for the fuel: 2 x Blender, 1 x Refinery
    if m and m.group(1)[:-2] in exact: return exact[m.group(1)[:-2]] + ': ' + ', '.join(tr(x) for x in m.group(2).split(', '))
    m = re.fullmatch(r'(\s*-?[\d.,]+ x )(.+)', t)
    if m and m.group(2) in exact: return m.group(1) + exact[m.group(2)]
    v = known(t)
    if v is not None: return v
    m = re.fullmatch(r'([\W\d_]*)(.*?)((?:\s+[\d.,]+)?[\s:.!\u25b4\u25be\u25b8\u2713]*)', t, re.S)      # arrows, numbers and dots around it
    if (m.group(1) or m.group(3)) and m.group(2):
        v = known(m.group(2))
        if v is not None: return m.group(1) + v + m.group(3)
    if re.fullmatch(r'\([^()]+\)', t): return '(' + tr(t[1:-1]) + ')'
    m = re.fullmatch(r'(\s*(?:-?[\d.,]+ )?x )(.+)', t)
    if m: return m.group(1) + tr(m.group(2))
    for cut in ('\n', '  -  ', '   ', '  or  ', '. ', ': ', ' + ', ',  ', ', '):      # sentence by sentence, then piece by piece
        if cut in t.strip(): return (('  ' + tr('or') + '  ') if cut == '  or  ' else '\u3002' if cut == '. ' and now[:2] in ('ja', 'zh') else cut).join(tr(x) if x.strip() else x for x in t.split(cut))
    m = re.fullmatch(r'([\d.,]+ m (?:up|down))\)', t)      # the end of: 962 (530 m NW, 38 m up)
    if m: return tr(m.group(1)) + ')'
    m = re.fullmatch(r'(-?[\d.,]+ \()([\d.,]+) m ([NESW]+)', t)      # and its middle
    if m: far = tr('1 m aside').split('1', 1)[-1].split() or ['m']; return m.group(1) + m.group(2) + ' ' + (far[0] if len(far[0]) < 4 else 'm') + ' ' + m.group(3)
    m = re.fullmatch(r'([\d.,]+) of ([\d.,]+)', t)
    if m: return f'{m.group(1)} / {m.group(2)}'
    m = re.fullmatch(r'([^()]+) (\([^()]+\))', t)      # 30 coupons (not open yet)
    if m: return tr(m.group(1)) + ' ' + tr(m.group(2))
    if re.search('[A-Za-z]{2}', t): missing.add(t)
    return t
