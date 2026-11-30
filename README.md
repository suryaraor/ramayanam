# శ్రీమద్రామాయణము · Srimad Ramayanam

Srimad Ramayanam in Telugu prose by **Madhusudan Rao Santapuri**, kanda by kanda, published at **https://suryarao.in/ramayanam/**.
It uses the same reader as the [magazine](https://suryarao.in/magazine/) site: tap a part to read it
full screen with page turns, download it, or share a link.

| # | Part | File |
|---|---|---|
| 1 | బాల కాండము (Bala Kanda) | `data/01-bala-kanda.pdf` |
| 2 | అయోధ్య కాండము · ప్రథమ భాగము (Ayodhya Kanda, Part 1) | `data/02-ayodhya-kanda-part-1.pdf` |
| 3 | అయోధ్య కాండము · ద్వితీయ భాగము (Ayodhya Kanda, Part 2) | `data/03-ayodhya-kanda-part-2.pdf` |
| 4 | అరణ్య · కిష్కింధ · సుందర కాండములు (Aranya, Kishkindha and Sundara Kanda) | `data/04-aranya-kishkindha-sundara-kanda.pdf` |
| 5 | యుద్ధ కాండము · ప్రథమ భాగము (Yuddha Kanda, Part 1) | `data/05-yuddha-kanda-part-1.pdf` |
| 6 | యుద్ధ కాండము · ద్వితీయ భాగము (Yuddha Kanda, Part 2) | `data/06-yuddha-kanda-part-2.pdf` |

The original Word files are in `sources/`. The PDFs are made from them for easy reading on a phone:
book-sized (A5) pages, a large Telugu font with roomy line spacing, verses set apart, page numbers,
and a cover for each part. `sources/ayodhya-kanda-earlier-draft.docx` is an earlier draft of the
Ayodhya Kanda kept for reference; parts 2 and 3 above are the final text.

## Adding or updating a part

1. Put the Word file in `sources/` with a number first, for example `07-uttara-kanda.docx`.
2. Add its Telugu and English names to `js/books.js`.
3. Make the PDF and its cover picture (needs Python 3, Google Chrome or Microsoft Edge, and poppler's `pdftoppm`):
   ```
   python tools/build-pdfs.py                  # every part
   python tools/build-pdfs.py 07-uttara-kanda  # just one
   ```
4. Rebuild the list of parts with `node tools/build-manifest.mjs`, then commit (including
   `magazines.json`) and push to `gh-pages`. GitHub Pages serves the branch directly; the new
   part is live in a minute or two.

## Spelling corrections

`tools/proofread.py` fixes common spelling mistakes in the Word files (for example దశరధ → దశరథ,
వసిష్ట → వసిష్ఠ, యుద్ద → యుద్ధ, శతృఘ్న → శత్రుఘ్న) and records each change in
`tools/corrections.json`. `tools/corrections-page.py` finds the page of every change and writes
the list to `corrections/index.html` (https://suryarao.in/ramayanam/corrections/).

```
python tools/proofread.py            # fix sources/*.docx
python tools/build-pdfs.py           # rebuild the PDFs
python tools/corrections-page.py     # page numbers + corrections page
node tools/build-manifest.mjs
```

Add new rules to `RULES` in `tools/proofread.py`. Rerunning it only adds new changes to the list.

## Editable Google Docs

Each part is also an editable Google Doc, in the Drive folder
[Srimad Ramayanam (Google Docs)](https://drive.google.com/drive/folders/1p_Bfiy7W4QqlU3LgCXsJNiT0A1T7B2Ng)
(document IDs in `tools/gdocs.json`). Edit the text there; the portal follows. A Doc exported back to
Word gives exactly the paragraphs the PDFs are built from, so formatting in the Doc doesn't matter.

`tools/gdocs-sync.py` compares, paragraph by paragraph, three versions of each part: the text at the
last sync (`tools/gdocs-base/`), `sources/<part>.docx`, and the Doc just downloaded as Word.

### How to sync (a Claude session with the Google Drive and Docs connectors)

For each part in `tools/gdocs.json`:

1. Download the Doc as Word (Drive `download_file_content`, export type
   `application/vnd.openxmlformats-officedocument.wordprocessingml.document`).
2. `python tools/gdocs-sync.py sync <part> <downloaded.docx>`
   * `SAME`: nothing to do.
   * `PULLED`: the Doc's edits are now in `sources/<part>.docx`.
   * `PUSH`: local edits (from `proofread.py`, `tidy.py` or review-note fixes) aren't in the Doc yet.
     Send `tools/gdocs-base/<part>.push.json` to Docs `update_doc` as the request list, then go back to step 1.
   * `CONFLICT`: the same paragraph was changed on both sides, or paragraphs were added/removed locally.
     Make that change in the Doc by hand, then go back to step 1.
3. For every part that was pulled: rebuild as in "Spelling corrections" above
   (`build-pdfs.py <part>`, `corrections-page.py`, `build-manifest.mjs`), rerun `review-data.py` and
   republish the review page, then commit (including `tools/gdocs-base/`) and push.

**Every day at 9 AM** the Windows task "Ramayanam Google Docs sync" runs `tools/gdocs-daily.ps1`, which has
Claude Code follow `tools/gdocs-daily.md`: review each edit made in the Docs (`gdocs-sync.py review`),
publish the good ones (`apply`, rebuilt PDFs, a new dated version on the corrections page, commit and push)
and hold back anything that looks accidental (`tools/gdocs-held.json`). Logs: `%LOCALAPPDATA%\ramayanam-sync\`.

`python tools/gdocs-sync.py status` lists parts with local edits not yet sent to the Docs.
Edits made only to the Word files are never lost: the next sync pushes them into the Doc.

## What readers can do

| Where | Action |
|---|---|
| Home | Tap a cover or **చదవండి** (Read) to open the part full screen |
| Home / reader | **డౌన్‌లోడ్** saves the PDF; **షేర్** opens the phone's share sheet (or copies a link) |
| Reader | Tap the **right side** for the next page, **left side** for the previous one |
| Reader | **Swipe right-to-left** to go back to the list of parts |
| Reader | Tap the **middle** to show or hide the toolbar |
| Desktop | ← / → turn pages, Esc goes back, Ctrl+L switches between fit-to-page and fit-to-width |

Parts open offline once they have been read while connected.

## Local preview

```
node tools/build-manifest.mjs
python -m http.server 8000
```
Then open http://localhost:8000.

## Layout

```
index.html                 home page + reader
css/style.css
js/app.js                  catalog, PDF rendering, page turns, gestures
js/books.js                Telugu and English name of each part
sw.js                      offline reading
vendor/pdfjs/              PDF.js 4.10.38 legacy build (Mozilla, Apache-2.0)
vendor/pdfjs-old/          PDF.js 3.11.174 legacy build, used when 4.10 can't run (older iPads and iPhones)
tools/build-pdfs.py        Word files in sources/ -> PDFs in data/ and cover pictures in covers/
tools/build-manifest.mjs   writes magazines.json from data/*.pdf
magazines.json             the list of parts shown on the home page (also copied into index.html as
                           plain links, so older iPads that can't run app.js still see every part)
sources/                   original Word files
data/                      the PDFs readers see
```
