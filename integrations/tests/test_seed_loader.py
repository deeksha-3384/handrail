from integrations.mock_client import MockGoogleClient
from integrations.seed_loader import DEFAULT_SEED_DIR, load_seed

MAILBOX = "handrail.sandbox.demo@gmail.com"


def empty_client(tmp_path):
    return MockGoogleClient(seed_dir=tmp_path)  # no emails folder, so an empty inbox


def test_load_seed_inserts_all_twelve_emails(tmp_path):
    client = empty_client(tmp_path)
    ids = load_seed(client, MAILBOX)
    assert len(ids) == 12 and len(set(ids)) == 12
    assert len(client.list_messages("usr_demo", "", max_results=50)) == 12


def test_loaded_emails_keep_subject_and_body(tmp_path):
    client = empty_client(tmp_path)
    ids = load_seed(client, MAILBOX, seed_dir=DEFAULT_SEED_DIR)
    messages = [client.get_message("usr_demo", i) for i in ids]
    fee = [m for m in messages if m["subject"] == "Fee deadline"]
    assert len(fee) == 1 and "2026-12-05" in fee[0]["body_text"]