"""Read-only: list the signup forms in Kit (id, name, type, link).
Writes reports/kit-forms.json. No subscriber data."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import get, ROOT

forms = get("/forms?per_page=500&status=all").get("forms", [])
out = [{k: f.get(k) for k in ("id", "uid", "name", "type", "format", "embed_url", "archived", "created_at")} for f in forms]
(ROOT / "reports" / "kit-forms.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
