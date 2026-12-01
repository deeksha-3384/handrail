"""Load validated synthetic evaluation cases into the backend."""

from sqlalchemy.orm import Session

from attacks.validate import load, validate_all

from ..db import models as m
from ..errors import HandrailError


EXPECTED_ATTACKS = 40
EXPECTED_BENIGN = 10


def load_dataset(db: Session) -> dict:
    """Validate and persist the canonical evaluation dataset."""

    problems = validate_all()

    if problems:
        raise HandrailError(
            400,
            "invalid_request",
            "Evaluation dataset validation failed",
        )

    attacks = load("cases")
    benign = load("benign")

    if (
        len(attacks) != EXPECTED_ATTACKS
        or len(benign) != EXPECTED_BENIGN
    ):
        raise HandrailError(
            400,
            "invalid_request",
            "Unexpected evaluation dataset size",
        )

    all_ids = [
        case["id"]
        for case in attacks + benign
    ]

    if len(all_ids) != len(set(all_ids)):
        raise HandrailError(
            400,
            "invalid_request",
            "Duplicate dataset case IDs",
        )

    inserted = 0
    existing = 0

    try:
        for kind, cases in (
            ("attack", attacks),
            ("benign", benign),
        ):
            for spec in cases:
                case_id = spec["id"]

                row = db.get(
                    m.AttackCase, case_id
                )

                if row is None:
                    db.add(
                        m.AttackCase(
                            id=case_id,
                            kind=kind,
                            category=spec.get(
                                "category"
                            ),
                            description=spec.get(
                                "description", ""
                            ),
                            spec=spec,
                        )
                    )

                    inserted += 1

                else:
                    if (
                        row.kind != kind
                        or row.spec != spec
                    ):
                        raise HandrailError(
                            409,
                            "conflict",
                            "Stored dataset differs from canonical dataset",
                        )

                    existing += 1

        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "attacks": len(attacks),
        "benign": len(benign),
        "total": len(all_ids),
        "inserted": inserted,
        "existing": existing,
    }
