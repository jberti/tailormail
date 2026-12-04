"""Write the OpenAPI schema: ``python -m app.export_openapi ../packages/api-client/openapi.json``."""

import json
import os
import sys

# The schema does not depend on secrets, so the exporter works without a configured environment.
for name, value in {
    "DATABASE_URL": "postgresql+psycopg://x/x",
    "SECRET_KEY": "schema-export",
    "ENCRYPTION_KEY": "schema-export",
    "UNSUBSCRIBE_SECRET": "schema-export",
}.items():
    os.environ.setdefault(name, value)

from app.main import app  # noqa: E402


def main(path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(app.openapi(), fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
