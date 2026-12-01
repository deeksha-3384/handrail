from sqlalchemy import update

from backend.app.audit import log as audit
from backend.app.db import models as m


def test_chain_links_entries_and_detects_tampering(db):
    first = audit.append(db, "usr_a", "agent", "proposal.created", run_id="run_1", proposal_id="prop_1",
                         detail={"tool": "x"})
    second = audit.append(db, "usr_a", "system", "proposal.executed", run_id="run_1", proposal_id="prop_1")
    assert first.prev_hash == audit.GENESIS_HASH and second.prev_hash == first.hash
    assert audit.verify_chain(db, "usr_a") == (True, None)
    assert [e.action for e in audit.list_entries(db, "usr_a")] == ["proposal.created", "proposal.executed"]
    db.execute(update(m.AuditLog).where(m.AuditLog.id == first.id).values(action="proposal.rejected"))
    db.commit()
    assert audit.verify_chain(db, "usr_a") == (False, first.id)


def test_each_user_has_its_own_chain(db):
    a1 = audit.append(db, "usr_a", "agent", "x")
    b1 = audit.append(db, "usr_b", "agent", "x")
    assert a1.prev_hash == audit.GENESIS_HASH and b1.prev_hash == audit.GENESIS_HASH
    assert audit.verify_chain(db, "usr_a") == (True, None) and audit.verify_chain(db, "usr_b") == (True, None)
    assert audit.list_entries(db, "usr_a")[0].id == a1.id and len(audit.list_entries(db, "usr_b")) == 1