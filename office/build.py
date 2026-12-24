"""Build the self-contained HTML using npm packages installed under office/."""
from base64 import b64encode
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
deps = Path(sys.argv[1]) if len(sys.argv)>1 else root / "node_modules"
pdf = deps / "pdfjs-dist"
excel = deps / "exceljs"
worker = b64encode((pdf / "build/pdf.worker.min.mjs").read_bytes()).decode()
bundle = f"""
<!-- {(pdf/'LICENSE').read_text()} -->
<!-- {(excel/'LICENSE').read_text()} -->
<script>{(excel/'dist/exceljs.min.js').read_text()}</script>
<script type="module">
{(pdf/'build/pdf.min.mjs').read_text()}
</script>
<script type="module">
const src = Uint8Array.from(atob("{worker}"), ch => ch.charCodeAt(0));
pdfjsLib.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([src], {{type:"text/javascript"}}));
{(root/'money.js').read_text()}
{(root/'structure.js').read_text()}
{(root/'converter.js').read_text()}
</script>
"""
target = root.parent/'app/static/SAC-Offline.html'
target.write_text((root/'index.html').read_text().replace("<!--BUNDLE-->", bundle))
