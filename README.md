# SAC · PDF to Excel

Choose a selectable-text PDF, XLSX workbook or UTF-8 comma-separated CSV.
SAC uses headings and row patterns to identify dates, narratives and amounts.
It separates joined dates and transaction descriptions and checks for wrapped
narratives. Dates with unclear day/month order can remain text.
XLSX import reads values from visible sheets. It does not preserve formulas,
formatting, charts or macros. Keep the original file. One worksheet is the default. Choose **One
sheet per page** to separate pages. Preview the first rows and download XLSX.
Check against the source, especially wrapped descriptions, merged cells,
different layouts on the same page and ambiguous numbers. Scanned or blank
pages stop the conversion. This edition does not provide OCR.

For recognized monetary columns, amounts are formatted to two decimal places.
Amber cells flag unparsed values and possible running balance differences.
The check assumes chronological rows and either separate debit and credit
columns or one signed amount. It does not reconcile separate direction flags,
reverse order or missing opening balances. Review against the original even
when there are no highlights.

## Privacy

The default Flask app serves the self-contained converter without a login.
Anyone can use it. It has no file upload, history, library or document endpoints.
Conversion is local to the browser with bundled PDF.js and ExcelJS. The server
sees page requests. Browser downloads stay on the device under its usual
storage and sync policies. Use the offline HTML on an office-controlled computer
to avoid contacting the site at all. Old deployments, databases and backups
are separate and are not erased by this change.

## Build and run

The committed app/static/SAC-Offline.html runs without installation in a
modern Chromium browser. For a rebuild use Node 22 and Python 3.12.

    npm install --prefix office --ignore-scripts
    python office/build.py
    pip install -r requirements.txt
    python -m flask --app app.server:app run
    python -m pytest -q

The previous server-based toolbox is preserved in source for compatibility.
Its documentation is in LEGACY_WORKSPACE.md. Do not expose that factory on
a public host. Historical deployment instructions apply only to that edition.
