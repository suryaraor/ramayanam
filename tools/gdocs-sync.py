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


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    args = sys.argv[1:]
    if args[:1] == ['status']:
        status()
    elif args[:1] == ['base'] and len(args) == 2:
        save_base(args[1])
        print(f'base set for {args[1]}')
    elif args[:1] == ['sync'] and len(args) == 3:
        sys.exit(sync(args[1], args[2]))
    else:
        sys.exit(__doc__)
