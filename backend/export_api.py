"""Export the shared contract without loading the owner's .env or data."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.api import create_app
from backend.config import Settings

if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        settings = Settings(_env_file=None, api_token="schema-only"*4,
                            sqlite_path=Path(directory)/"schema.db")
        spec = create_app(settings).openapi()
        Path(".wood").mkdir(exist_ok=True)
        Path(".wood/openapi.json").write_text(json.dumps(spec), encoding="utf8")
