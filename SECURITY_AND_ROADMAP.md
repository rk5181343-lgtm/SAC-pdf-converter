# SAC deployment security

## Access model

Sign-in is optional. Without SAC_USERS the original library is open to anyone
who can reach the application. Require HTTPS, a protected deployment and a
rate-limited gateway. See README.md for hashed credentials, client assignments,
role permissions and session configuration. Protect server logs containing
actor names and object IDs. Configure application logging at INFO level for
authenticated request logs. These logs are not a tamper-proof audit ledger.

Legacy records stay in the original library. Named libraries use batch_clients
assignments and server-side checks on document, job and batch routes. All staff
within one library can read its entire contents. Database maintenance and
workers span clients. Do not expose the database or storage paths to browsers.

## Input handling

- Uploads are limited by `MAX_UPLOAD_MB` (Flask `MAX_CONTENT_LENGTH`), and by
  extension, PDF signature and Pillow image verification. A valid header alone
  does not guarantee a valid or safe PDF.
- Page counts are limited by `MAX_PAGES`; files per run by `MAX_FILES_PER_RUN`.
- Every file is parsed as bytes: nothing is written to disk under a user-supplied
  name. `library.safe_filename` strips directories and control characters, and
  stored files use generated ids.
- Text beginning with `=` is written with a quote prefix in the workbook so a
  document cannot smuggle a formula into a spreadsheet (CSV/Excel injection).
- HTML is never rendered from user input: the UI sets `textContent`, not
  `innerHTML`, for filenames and job messages.
- Passwords may exist in pending job payloads. New terminal jobs discard
  password fields. Restrict database access and protect snapshots and backups.

## Data at rest

- `STORAGE_MODE=fs` keeps files under `STORAGE_DIR` on the host; back that
  directory up and restrict its permissions.
- `STORAGE_MODE=db` keeps bytes in the database; encrypt the database volume and
  restrict access to it.
- Deleting a batch removes its documents and its job records. There is no
  soft-delete. Schedule expire-batches only after reviewing the retention policy.

## Optional network calls

`EXA_API_KEY` enables the “look something up” panel, which sends **only the text
you type into that box** to `api.exa.ai`. Conversion never sends document content
anywhere. Leave the key unset to disable the panel entirely.

## Known limits

- OCR requires `rapidocr-onnxruntime`. Without it, scanned pages are reproduced
  visually but produce no records.
- Very large or heavily graphical PDFs can hit the serverless bundle and memory
  limits. Split them first.
- The poll-driven job model advances one step per request; a single huge file is
  one step, so very large conversions are still bounded by the function timeout.
- Poll mode locks are process-local. Prefer dedicated workers for shared
  production deployments. Do not run recovery while a job is still active.
- No virus scanning. If untrusted parties can reach the URL, add ClamAV or an
  upload scanner in front of `POST /api/uploads`.

## Remaining work

- Configure storage quotas, off-site encrypted backups and deletion schedules.
- Test recovery, role revocation and worker failures in the target infrastructure.
- Benchmark OCR and statement extraction with anonymized, independently checked
  transactions before allowing unattended processing.
