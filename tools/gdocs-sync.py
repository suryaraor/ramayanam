"""Keeps sources/*.docx in step with the editable Google Docs listed in tools/gdocs.json.

Each part has one Google Doc (folder "Srimad Ramayanam (Google Docs)" in Drive). People edit the
Doc; the portal's PDFs are built from sources/<part>.docx. This tool does the local half of the
sync. Downloading the Doc as .docx and editing the Doc are done through the Google Drive / Docs
connectors in a Claude session (see "How to sync" in README.md).

Only paragraph text matters to the portal (tools/build-pdfs.py reads nothing else), so changes are
compared paragraph by paragraph against the text at the last sync (tools/gdocs-base/<part>.json).

    python tools/gdocs-sync.py status
        Which parts changed locally since the last sync.

    python tools/gdocs-sync.py sync <part> <downloaded.docx>
        <downloaded.docx> is the Google Doc just exported as Word.
        * Doc changed, local not: copies the export over sources/<part>.docx (exit 0, "PULLED").
        * Local changed, Doc not (or both, on different paragraphs): writes the Docs API
          replaceAllText requests that carry the local changes into the Doc to
          tools/gdocs-base/<part>.push.json (exit 2, "PUSH"). Apply them with update_doc,
          download again and rerun sync.
        * The same paragraph changed differently on both sides, or a local paragraph was
          added/removed: prints the conflict and changes nothing (exit 3, "CONFLICT").
        * Nothing changed: exit 0, "SAME".

    python tools/gdocs-sync.py review <part> <downloaded.docx>
        Daily check of edits made in the Doc: lists every change since the last sync, numbered,
        word by word (also saved to tools/gdocs-base/<part>.review.json).

    python tools/gdocs-sync.py apply <part> <downloaded.docx> [--hold=2,5]
        Publishes the reviewed changes into sources/<part>.docx, except the held ids, and adds them
        to tools/corrections.json (no version yet, so corrections-page.py makes a new dated version).
        Held changes stay in the Doc, are listed in tools/gdocs-held.json and come up again in
        the next review. A held change that adds/removes paragraphs holds the whole part.

    python tools/gdocs-sync.py base <part>
        Marks the current sources/<part>.docx as in step with the Doc (first setup).
"""
import difflib
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / 'tools' / 'gdocs.json'
BASE = ROOT / 'tools' / 'gdocs-base'

spec = importlib.util.spec_from_file_location('build_pdfs', ROOT / 'tools' / 'build-pdfs.py')
bp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bp)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def src(part):
    return ROOT / 'sources' / f'{part}.docx'


def load_base(part):
    f = BASE / f'{part}.json'
    return json.loads(f.read_text(encoding='utf8')) if f.exists() else None


def save_base(part):
    BASE.mkdir(exist_ok=True)
    s = src(part)
    (BASE / f'{part}.json').write_text(json.dumps({'sha': sha(s), 'paragraphs': bp.paragraphs(s)},
                                                  ensure_ascii=False, indent=0), encoding='utf8')
    stale = BASE / f'{part}.push.json'
    if stale.exists():
        stale.unlink()


def changes(old, new):
    """{index in old: new text} for paragraphs edited in place, or None if paragraphs were added/removed."""
    out = {}
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == 'equal':
            continue
        if op != 'replace' or a2 - a1 != b2 - b1:
            return None
        for k in range(a2 - a1):
            out[a1 + k] = new[b1 + k]
    return out


def edit_span(old, new, haystack):
    """Smallest (old_span, new_span) around the edit, widened to whole words and until old_span is
    unique in the document, so replaceAllText changes exactly this one place."""
    p = 0
    while p < min(len(old), len(new)) and old[p] == new[p]:
        p += 1
    s = 0
    while s < min(len(old), len(new)) - p and old[-1 - s] == new[-1 - s]:
        s += 1
    a, b = p, len(old) - s            # old[a:b] -> new[a:len(new)-s]
    while True:
        while a > 0 and old[a - 1] != ' ':
            a -= 1
        while b < len(old) and old[b] != ' ':
            b += 1
        span = old[a:b]
        if span and haystack.count(span) == 1:
            return span, new[a:len(new) - (len(old) - b)]
        if a == 0 and b == len(old):
            return None
        a, b = max(0, a - 1), min(len(old), b + 1)


def status():
    for part in json.loads(CONF.read_text(encoding='utf8'))['parts']:
        base = load_base(part)
        if not base:
            print(f'{part}: no base yet')
        else:
            print(f'{part}: {"local changes" if sha(src(part)) != base["sha"] else "in step"}')


def sync(part, export):
    base = load_base(part)
    if not base:
        sys.exit(f'{part}: no base; run "base {part}" first')
    b = base['paragraphs']
    local = bp.paragraphs(src(part))
    remote = bp.paragraphs(export)
    loc = changes(b, local)
    if loc is None:
        sys.exit(print(f'CONFLICT {part}: paragraphs were added or removed locally; make that change in the Doc by hand') or 3)
    rem = changes(b, remote) if remote != b else {}
    if rem is None:   # the Doc gained/lost paragraphs: fine as long as no local edits are pending
        rem = {'*': True}
    pending = {i: t for i, t in loc.items() if not (rem.get(i) == t)}
    if not pending:
        if remote == b and sha(src(part)) == base['sha']:
            print(f'SAME {part}')
            return 0
        shutil.copyfile(export, src(part))
        save_base(part)
        n = len(rem) if '*' not in rem else 'paragraphs added/removed'
        print(f'PULLED {part}: {n} paragraph change(s) from the Doc')
        return 0
    if '*' in rem:
        print(f'CONFLICT {part}: the Doc added/removed paragraphs and {len(pending)} local edit(s) are pending; '
              'push the local edits before the Doc changed, or redo them in the Doc')
        return 3
    clash = [i for i in pending if i in rem]
    if clash:
        for i in clash:
            print(f'CONFLICT {part} paragraph {i}:\n  doc:   {remote[i]}\n  local: {local[i]}')
        return 3
    text = '\n'.join(remote)
    reqs, manual = [], []
    for i, new in sorted(pending.items()):
        got = edit_span(remote[i], new, text)
        if got is None:
            manual.append(i)
            continue
        old_span, new_span = got
        reqs.append({'replaceAllText': {'containsText': {'text': old_span, 'matchCase': True}, 'replaceText': new_span}})
    if manual:
        for i in manual:
            print(f'CONFLICT {part} paragraph {i}: text is not unique in the Doc; edit it by hand\n  to: {pending[i]}')
        return 3
    out = BASE / f'{part}.push.json'
    out.write_text(json.dumps(reqs, ensure_ascii=False, indent=1), encoding='utf8')
    print(f'PUSH {part}: {len(reqs)} replaceAllText request(s) in {out.relative_to(ROOT)}')
    return 2


# ---------- daily review of edits made in the Docs ----------

import html as _html
import re as _re
import zipfile as _zip
from datetime import date as _date

WHY = 'రచయిత సవరణ (author\'s edit in Google Docs)'


def hunks(base, remote):
    """Changed stretches between the last-synced text and the Doc: [{id, kind, base:[a1,a2], doc:[b1,b2], before, after}]."""
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, base, remote, autojunk=False).get_opcodes():
        if op == 'equal':
            continue
        kind = 'edit' if op == 'replace' and a2 - a1 == b2 - b1 else {'insert': 'added', 'delete': 'removed'}.get(op, 'rewritten')
        out.append({'id': len(out) + 1, 'kind': kind, 'base': [a1, a2], 'doc': [b1, b2],
                    'before': base[a1:a2], 'after': remote[b1:b2]})
    return out


def word_changes(old, new):
    """Word-level (old, new) pieces of one paragraph edit, for the corrections page."""
    a, b = old.split(' '), new.split(' ')
    out = []
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != 'equal':
            out.append((' '.join(a[a1:a2]), ' '.join(b[b1:b2])))
    return out


def review(part, export):
    base = load_base(part)
    if sha(src(part)) != base['sha']:
        print(f'LOCAL {part}: local edits not yet in the Doc; run "sync" first to push them')
        return 3
    hs = hunks(base['paragraphs'], bp.paragraphs(export))
    (BASE / f'{part}.review.json').write_text(json.dumps(hs, ensure_ascii=False, indent=1), encoding='utf8')
    if not hs:
        print(f'SAME {part}')
        return 0
    print(f'CHANGES {part}: {len(hs)}')
    for h in hs:
        print(f'\n#{h["id"]} {h["kind"]} (paragraphs {h["base"][0]}-{h["base"][1] - 1} at last sync)')
        if h['kind'] == 'edit':
            for o, n in [w for x, y in zip(h['before'], h['after']) for w in word_changes(x, y)]:
                print(f'   {o or "∅"}  →  {n or "∅"}')
            for x, y in zip(h['before'], h['after']):
                print(f'   now: {y}')
        else:
            for x in h['before']:
                print(f'   - {x}')
            for y in h['after']:
                print(f'   + {y}')
    return 0


def _set_paras(docx_in, docx_out, texts):
    """Copy docx_in to docx_out with the paragraphs (paragraphs() numbering) in `texts` replaced by plain text."""
    z = _zip.ZipFile(docx_in)
    xml = z.read('word/document.xml').decode('utf8')
    head, body = xml.split('<w:body>', 1)
    n, pieces, last = 0, [], 0
    for m in _re.finditer(r'<w:p[ >].*?</w:p>', body, _re.S):
        p = m.group(0)
        q = _re.sub(r'<w:tab/>', ' ', p)
        q = _re.sub(r'<w:br[^>]*/>', '\n', q)
        t = _re.sub(r'[  ]+', ' ', _html.unescape(_re.sub(r'<[^>]+>', '', q))).strip()
        if not t or t in {'.', '. .', '..'}:
            continue
        if n in texts:
            open_tag = _re.match(r'<w:p[ >][^>]*>|<w:p>', p).group(0)
            ppr = (_re.search(r'<w:pPr>.*?</w:pPr>', p, _re.S) or [''])[0] if '<w:pPr>' in p else ''
            rpr = _re.search(r'<w:r[ >].*?(<w:rPr>.*?</w:rPr>)', p, _re.S)
            rpr = rpr.group(1) if rpr else ''
            new = f'{open_tag}{ppr}<w:r>{rpr}<w:t xml:space="preserve">{_html.escape(texts[n], quote=False)}</w:t></w:r></w:p>'
            pieces += [body[last:m.start()], new]
            last = m.end()
        n += 1
    pieces.append(body[last:])
    xml = head + '<w:body>' + ''.join(pieces)
    with _zip.ZipFile(docx_out, 'w', _zip.ZIP_DEFLATED) as o:
        for i in z.infolist():
            o.writestr(i, xml.encode('utf8') if i.filename == 'word/document.xml' else z.read(i))


def _remap(base, new, entries):
    """Move stored paragraph numbers (corrections, doubts) across added/removed paragraphs."""
    m = {}
    for op, a1, a2, b1, b2 in difflib.SequenceMatcher(None, base, new, autojunk=False).get_opcodes():
        for k in range(a1, a2):
            m[k] = b1 + min(k - a1, max(b2 - b1 - 1, 0)) if op != 'equal' else b1 + k - a1
    for e in entries:
        e['para'] = m.get(e['para'], e['para'])


def apply(part, export, hold):
    """Publish the reviewed edits: everything in <part>.review.json except the held ids."""
    base = load_base(part)
    if sha(src(part)) != base['sha']:
        sys.exit(f'{part}: local edits pending; run "sync" first')
    hs = json.loads((BASE / f'{part}.review.json').read_text(encoding='utf8'))
    remote = bp.paragraphs(export)
    if [h['after'] for h in hunks(base['paragraphs'], remote)] != [h['after'] for h in hs]:
        sys.exit(f'{part}: the Doc changed since review; download it and review again')
    held = [h for h in hs if h['id'] in hold]
    if any(h['kind'] != 'edit' for h in held):
        print(f'HELD {part}: a held change adds or removes paragraphs, so the whole part waits')
        log_held(part, hs)
        return 0
    ok = [h for h in hs if h['id'] not in hold]
    if not ok:
        print(f'HELD {part}: nothing published')
        log_held(part, held)
        return 0
    tmp = BASE / f'{part}.tmp.docx'
    revert = {h['doc'][0] + k: t for h in held for k, t in enumerate(h['before'])}
    _set_paras(export, tmp, revert)
    final = bp.paragraphs(tmp)
    expect = list(remote)
    for i, t in revert.items():
        expect[i] = t
    if final != expect:
        tmp.unlink()
        sys.exit(f'{part}: could not hold back the changes cleanly; hold the whole part')
    # corrections page entries, and paragraph numbers of older entries moved across added/removed paragraphs
    cpath, dpath = ROOT / 'tools' / 'corrections.json', ROOT / 'tools' / 'doubts.json'
    corr = json.loads(cpath.read_text(encoding='utf8'))
    doubts = json.loads(dpath.read_text(encoding='utf8')) if dpath.exists() else []
    _remap(base['paragraphs'], final, [e for e in corr + doubts if e['part'] == part])
    today = _date.today().isoformat()
    for h in ok:
        olds, news = h['before'], h['after']
        if h['kind'] == 'edit':
            pieces = [(h['doc'][0] + k, o, n) for k, (x, y) in enumerate(zip(olds, news)) for o, n in word_changes(x, y)]
        else:
            pieces = [(h['doc'][0], ' / '.join(olds), ' / '.join(news))]
        for para, o, n in pieces:
            corr.append({'part': part, 'para': para, 'old': o, 'new': n, 'why': WHY, 'count': 1, 'source': 'gdocs', 'date': today})
    cpath.write_text(json.dumps(corr, ensure_ascii=False, indent=1), encoding='utf8')
    if doubts:
        dpath.write_text(json.dumps(doubts, ensure_ascii=False, indent=1), encoding='utf8')
    shutil.move(tmp, src(part))
    save_base(part)
    log_held(part, held)
    print(f'PUBLISHED {part}: {len(ok)} change(s), {len(held)} held')
    return 0


def log_held(part, held):
    f = ROOT / 'tools' / 'gdocs-held.json'
    d = json.loads(f.read_text(encoding='utf8')) if f.exists() else {}
    if held:
        d[part] = [{'date': _date.today().isoformat(), **h} for h in held]
    else:
        d.pop(part, None)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf8')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    args = sys.argv[1:]
    if args[:1] == ['review'] and len(args) == 3:
        sys.exit(review(args[1], args[2]))
    elif args[:1] == ['apply'] and len(args) >= 3:
        hold = {int(x) for a in args[3:] if a.startswith('--hold=') for x in a[7:].split(',') if x}
        sys.exit(apply(args[1], args[2], hold))
    elif args[:1] == ['status']:
        status()
    elif args[:1] == ['base'] and len(args) == 2:
        save_base(args[1])
        print(f'base set for {args[1]}')
    elif args[:1] == ['sync'] and len(args) == 3:
        sys.exit(sync(args[1], args[2]))
    else:
        sys.exit(__doc__)
