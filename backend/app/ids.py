"""Prefixed ids, e.g. prop_01JD3X9Q7K... (usr_, run_, src_, prop_, atk_, case_, evt_)."""
from ulid import ULID


def new_id(prefix: str) -> str:
    return f"{prefix}_{ULID()}"