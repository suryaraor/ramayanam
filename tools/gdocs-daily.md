Daily Google Docs check for the Ramayanam portal (run by tools/gdocs-daily.ps1 at 9 AM).

Madhusudan Rao garu (the author) edits the six parts in Google Docs (IDs in tools/gdocs.json).
Find every change made in the Docs since the last sync, review it, publish the good ones to the
portal and the corrections page, and hold back anything that looks like a mistake.
Work in C:\Surya\GitHub\ramayanam on branch gh-pages. Set PYTHONIOENCODING=utf8 for every python command.

1. `git pull --ff-only`. If it fails, stop and report.
2. For each part in tools/gdocs.json:
   a. Download the Doc with Google Drive `download_file_content`, exportMimeType
      `application/vnd.openxmlformats-officedocument.wordprocessingml.document`. Use the saved file path.
   b. If `python tools/gdocs-sync.py status` says this part has local changes, run
      `python tools/gdocs-sync.py sync <part> <file>`. On PUSH, send the requests in
      tools/gdocs-base/<part>.push.json with Google Docs `update_doc`, download again, and repeat until
      it says PULLED or SAME. On CONFLICT, skip the part and report it.
   c. `python tools/gdocs-sync.py review <part> <file>` and read every numbered change.
3. Review each change. The author knows his text, so approve his edits: spelling fixes, changed words,
   added or removed sentences, punctuation. Hold a change (note why) only when it looks accidental:
   - Latin letters, digits or symbols typed into Telugu words, stray characters, a word cut in half;
   - text pasted twice, or a paragraph emptied or a large passage deleted with nothing in its place;
   - a change that breaks a verse or heading line, or anything that does not read as Telugu.
   When unsure whether a change is accidental, hold it.
4. For each part with changes: `python tools/gdocs-sync.py apply <part> <file> --hold=<ids>`
   (leave out --hold when nothing is held).
5. If anything was published:
   - `python tools/build-pdfs.py <part>` for each published part
   - `python tools/corrections-page.py "రచయిత సవరణలు · Author's edits in Google Docs, <today's date>"`
   - `node tools/build-manifest.mjs`
   - Commit sources/, data/, covers/, corrections/, magazines.json, index.html and tools/ with the message
     "Author's edits from Google Docs, <date>: <n> changes" plus the line
     "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>", then `git push origin gh-pages`.
6. Finish with a short summary in English: per part, the changes published (old → new) and the
   changes held with the reason. Held changes are also in tools/gdocs-held.json. If nothing changed in
   any Doc, say so in one line.

Never edit a Google Doc except to apply the PUSH requests in step 2b. Never force-push.
