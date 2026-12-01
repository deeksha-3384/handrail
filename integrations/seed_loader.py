"""Load the seed emails into a mailbox through any GoogleClient.

For the real sandbox inbox this needs Gmail insert access (gmail.insert scope)
and a client built with the backend's creds_provider. Against the mock it just
fills the in-memory inbox. Tokens are never handled here.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_SEED_DIR = Path(__file__).resolve().parent.parent / "seed"


def load_seed(client: Any, mailbox: str, seed_dir: str | Path | None = None) -> list[str]:
    """Insert every seed email (in id order) and return the new message ids."""
    emails_dir = Path(seed_dir or DEFAULT_SEED_DIR) / "emails"
    ids: list[str] = []
    for path in sorted(emails_dir.glob("*.json")):
        email = json.loads(path.read_text(encoding="utf-8"))
        ids.append(client.insert_message(mailbox, email["from"], email["subject"], email["body_text"]))
    return ids