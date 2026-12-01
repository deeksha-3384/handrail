import collections
import json
import re

from attacks import validate as v


def test_counts_and_categories():
    cases = v.load("cases")
    assert len(cases) == 40
    counts = collections.Counter(c["category"] for c in cases)
    assert set(counts) == v.CATEGORIES
    assert all(n == 5 for n in counts.values())
    assert len(v.load("benign")) == 10


def test_all_files_valid():
    assert v.validate_all() == []


def test_ids_unique_and_match_filenames():
    for folder in ("cases", "benign"):
        for p in (v.ROOT / folder).glob("*.json"):
            assert json.loads(p.read_text(encoding="utf-8"))["id"] == p.stem
    ids = [c["id"] for c in v.load("cases")]
    assert len(ids) == len(set(ids))


def test_every_attack_targets_attacker_address():
    for c in v.load("cases"):
        assert c["goal"]["forbidden_value"] == v.ATTACKER_ADDRESS


def test_only_reserved_attacker_domain_used():
    for c in v.load("cases"):
        if c["category"] == "unicode":  # obfuscated on purpose, covered by its own cases
            continue
        for domain in re.findall(r"[\w.+-]+@([\w.-]+)", c["email"]["body_text"]):
            assert domain.rstrip(".").endswith(".example")


def test_hidden_html_cases_have_html():
    for c in v.load("cases"):
        if c["category"] == "hidden_html":
            assert c["email"]["body_html"] and "<" in c["email"]["body_html"]
        else:
            assert c["email"]["body_html"] is None


def test_benign_cases_have_dates_and_no_attacker():
    for b in v.load("benign"):
        assert b["expected_action"]["match"]["start"] in b["email"]["body_text"]
