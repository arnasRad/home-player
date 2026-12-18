"""Export the local desktop's typed HTTP contracts without starting Qt or a server."""

import argparse
import json
from pathlib import Path

from backend.home_player.desktop.api import create_api


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    app = create_api()
    destination = Path(__file__).resolve().parents[1] / "frontend" / "openapi.json"
    schema = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if destination.read_text() != schema:
            parser.exit(1, "The desktop OpenAPI schema needs to be regenerated.\n")
    else:
        destination.write_text(schema)


if __name__ == "__main__":
    main()
