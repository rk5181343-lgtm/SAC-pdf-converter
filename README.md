# Firm PDF Workspace

A document workspace for an accounting firm: **PDF → Excel** conversion built for
statements, invoices, ledgers and trial balances, plus the everyday PDF toolbox
(merge, split, rotate, compress, OCR, images) — all in one app with a shared
library that keeps every processed file available for re-download.

Access is shared by default. Configure HTTPS and sign-in before handling client
documents. Users sharing a client library can read all its files.

## Financial review

PDF to Excel offers an audit trail, a monthly summary and exceptions in individual
workbooks with balance and movement columns. Review balances opens source values
and, where available, a page thumbnail. Selected pages are numbered within the
selection. CSV exports contain Clean Data and protect formula-like text.
Check every exception against the PDF. A consistent balance does not establish
that every page or transaction was captured.

## Tools

| Group | Tool | What it does |
| --- | --- | --- |
| Convert | PDF → Excel | Workbooks with Original Layout, Clean Data and Validation sheets (see below) |
| Convert | Images → PDF | JPG/PNG/WebP (and phone photos) into one PDF, one image per page; big pictures are resized in the browser so they fit the upload limit |
| Convert | PDF → Images | Every page as PNG/JPG (ZIP for multi-page) |
| Convert | Make searchable (OCR) | Adds an invisible OCR text layer to scanned PDFs |
| Convert | PDF → Word | Text-level `.docx` export for editing copy |
| Convert | PDF → PowerPoint | One slide per page, each page as a full-slide picture |
| Convert | Extract images | Every picture embedded in the PDF, as PNG/JPG (ZIP) |
| Convert | Optimize scans | Straighten crooked pages, clean the paper, flatten to black & white |
| Organise | Merge PDFs | Join several PDFs, in the order shown in the file list |
| Organise | Split / Extract pages | Page ranges (`1-3,5,8-`) or one PDF per page |
| Organise | Reorder pages | New order (`3,1,2`), reverse (`5-1`), repeat, drop pages, insert blanks (`0`) |
| Organise | Rotate pages | 90/180/270 on all or selected pages |
| Organise | Compress PDF | Re-render at 96/120/150 dpi with JPEG quality control |
| Layout | Pages per sheet | 2/3/4/6/8/9-up with optional borders, plus booklet imposition |
| Layout | Change page size | Fit onto A4/A3/A5/Letter/Legal, flip orientation, add margins |
| Layout | Split multi-page sheets | Cut 2-up/3-up/4-up sheets back into one PDF page per part |
| Layout | Crop margins | Trim scanner edges / white borders by percentage, on any page range |
| Layout | Header / footer | Header/footer text and “Page X of Y”, with `(x)` `(y)` `(file)` placeholders |
| Protect | Watermark | Translucent text (once or tiled) such as “DRAFT” or the client name |
| Protect | Add protection | Adds a password and print/copy/edit permissions |

Tools that work on page ranges — Split / Extract, Reorder, Rotate, Crop, Header /
footer and Watermark — show the file as a grid of page thumbnails as soon as you
choose it. Click pages to pick them (Select all / Invert / Clear), click them in
order for Reorder, and the Pages field stays in step both ways, so what the run
does is what the grid shows. Every page carries its own `↺` / `↻` buttons, so an
individual page is turned where it sits — the thumbnail turns as you click, and
the grid header offers `Rotate all ↺` / `Rotate all ↻` for a whole scan.

## Choosing pages per file

A multi-file run gives every PDF its own **Pages** button in the file list. Open
it, click the pages you want (or Select all / Invert / Clear), and that file —
and only that file — is trimmed before the tool runs, so a 200-page statement can
produce a three-page export without a separate split step first. The button then
shows the chosen range (`Pages 3-5`), and the run bar counts how many files have
a selection, so the run stays predictable. The trimming happens in the job
runner (`app/excel_runner.py`) rather than in each tool, which is why every tool
honours it. The same runner applies the turns you set on the page grid, before
the page selection, so a turned page keeps the number shown in the grid.

## One download for everything

Results are listed file by file. Any run that produced more than one file also
offers **Download all as one ZIP** (`GET /api/batches/<id>/download.zip`), and
the same ZIP button appears on multi-file batches in the Library. Duplicate
output names are kept apart (`report.zip`, `report (1).zip`). Tool options are
remembered per tool in the browser, so a repeat run starts from the settings you
used last time — password fields are never stored.

## Locked PDFs

There is no separate unlock step. Pick the tool, choose the file, and if the PDF
needs a password the page asks for it on the spot — the password opens the file
for that run only and is never written to the library or to the browser's
storage. Thumbnails and the page grid accept the same password, so the grid shows
the pages you are about to convert.

## PDF → Excel

Every source file produces a workbook with three sheets:

| Sheet | Purpose |
| --- | --- |
| **Original Layout** | Every page of the document recreated in Excel cells on one sheet: headings, table structure, fills, fonts, row heights and embedded images, one page after another with a `Page 2`, `Page 3` … marker between them. Can be switched off for a faster, smaller workbook. |
| **Clean Data** | One record per row, one field per column, for every page of every file. Real Excel dates, numeric amounts, frozen header, autofilter — ready for `SUM`, pivots, sort and copy/paste. The opening and closing balance rows are highlighted in place (amber and teal, with a note on the balance cell) — only where the statement actually prints them (`Opening balance`, `Brought forward`, `Balance b/f`, `Closing balance`, `Carried forward`, `Balance c/f`), so a page with no such line never gets a tinted transaction. The last column, `Source`, names the page the row was read from (`Page 3`, or `jan · Page 3` in a combined workbook). |
| **Validation** | Counts, totals, running-balance chain, duplicates and page coverage — each `Passed` / `Warning` / `Error` / `Not Applicable`. Source values are never altered to make totals agree. |

With several files, **Also build one combined workbook** adds `Combined workbook.xlsx`:
a `Summary` sheet, then one sheet per file named after its bank (`Axis`, `SBI`,
`HDFC`, …) — read from the statement's own letterhead first, so a file called
`statement_2.pdf` still lands on `Axis`, with the filename as the fallback — a
`Clean Data` sheet with every file's rows, and `Validation`. The
combined workbook holds no layout sheets — each file's own workbook still has its
`Original Layout`.

How it works, in one page: `app/converter/pdf_source.py` opens the PDF once and
exposes positioned words, tables and image boxes (with OCR when a page has no text
layer); `extract.py` detects the document type and turns each page's densest table
(or, failing that, the text lines) into records, remembering the page each row came
from; `validation.py` runs the financial checks; `layout.py` reconstructs each page
on a cell grid learned from where the words actually sit; `workbook.py` stacks the
pages into one layout sheet and writes the `.xlsx`; `pipeline.py` ties them
together. Every step is byte-in / byte-out, so the same code runs for an upload, a
library download and a test.

Not included: converting Word/Excel/PowerPoint **to** PDF. That needs LibreOffice,
which cannot run inside the serverless Python runtime this app is deployed on.

## Privacy and access

- **Optional sign-in** requires HTTPS. Set SAC_SESSION_SECRET to a random
  secret of at least 32 characters and SAC_USERS to a JSON object such as
  `{"alex":{"role":"admin","hash":"<Werkzeug password hash>"}}`.
  Generate each hash privately with
  `python -c "import getpass,werkzeug.security as w; print(w.generate_password_hash(getpass.getpass()))"`.
  Store both variables in deployment secrets. Rotate the session secret when
  revoking credentials. Use a rate-limiting gateway. Sessions expire after two
  hours of inactivity. Staff can read and convert, managers can also delete,
  and admins can clear the library subject to the configured admin token.
  Without SAC_USERS the shared deployment remains open.
- **Client assignments** use an optional clients array in each SAC_USERS
  record, for example `{"role":"staff","hash":"<hash>","clients":["Alpha","Beta"]}`.
  The first library is selected at sign-in. Switch with the client picker.
  Names are exact and case-sensitive. Existing and unassigned batches remain
  in the original library, identified by the empty string. Accounts without a
  clients array have access only to that original library. Assign admins the
  libraries they need explicitly. CLI maintenance covers all clients.
  Avoid rolling back to older application versions without access controls
  after creating client-specific batches.
- **Files stay server-side.** Uploads and outputs live in the workspace and are
  served only through the app's own routes; there are no public file URLs.
- **Set `DATABASE_URL` for a durable library.** Without it the app uses SQLite;
  on Vercel that file lives in `/tmp`, so the history is lost whenever the
  instance is recycled.

## Ledger comparison

Choose PDF → Excel, leave statement audit enabled, and open Review balances
on an individual statement. Expand Reconcile against a ledger CSV. Upload
a UTF-8 CSV with Date (DD/MM/YYYY), Amount (signed from the bank statement
perspective) and optional Reference. Convert cash-book signs first. For example

```csv
Date,Amount,Reference
03/02/2026,250.00,Receipt 1042
10/02/2026,-100.00,Payment 1043
```

The server reads the ledger for this request without filing it in the library.
Only unique one-to-one date and amount candidates are suggested. References
are for review. Unresolved bank rows and unpaired ledger entries remain visible.
Check all suggestions, totals and dates before signing off. The XLSX report
includes a reviewer decision column. It does not post or modify the ledger.

## Retention

Run `python -m flask --app app.server expire-batches --hours 24` to preview
eligible batches. To enable expiry, schedule the same command with `--apply`
on a maintenance host with access to the same database and file storage.
It permanently deletes inactive open, completed and failed batches older than
the selected interval, excluding queued and running jobs. Run during a quiet
period. No deletions are scheduled by default. Backups have independent
retention policies.

## Dedicated job worker

For durable background work, configure a shared persistent database and use
STORAGE_MODE=db or a shared file volume. Set SAC_JOB_WORKER=1 on every web
and worker instance, with the same settings and access to the same documents.
Start a supervised `python -m flask --app app.server job-worker` process on
a long-lived host. It takes priority over BACKGROUND_THREADS. Test the worker
before enabling this mode on the web service. Without a worker jobs stay queued.

Workers claim jobs with a conditional database update. Closing the browser
does not stop conversion. After a crash, stop the old worker before running
`python -m flask --app app.server job-worker --resume JOB_ID`. Check outputs
for duplicates if interrupted while writing a file. Recovery resumes from
the last saved step. Passwords can be present in pending job payloads until
a terminal state, so restrict and encrypt database access.

## Review decisions

In Review balances, select a movement, enter optional replacement amounts
and a mandatory reason, then save the decision. Export the reviewed copy
before closing the dialog. The copy includes original fields, reviewer notes
and recomputed differences. It does not replace the stored workbook, feed
corrections into reconciliation, or persist edits after closing. If pages
were selected or the PDF was locked, check the original PDF separately.
The summary and transaction hints are suggestions. Confirm the printed
account, dates and transaction references against the source before use.
