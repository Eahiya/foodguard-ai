"""Write the OpenAPI schema used to generate the frontend's typed client.

python -m app.openapi_dump ../frontend/lib/api/openapi.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


def schema() -> dict[str, Any]:
    from app.main import create_app

    return create_app().openapi()


def render() -> str:
    return json.dumps(schema(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    target = Path(args[0] if args else "../frontend/lib/api/openapi.json")
    target.write_text(render())
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
