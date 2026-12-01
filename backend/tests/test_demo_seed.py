from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from backend.app.api.demo import DEMO_USER, seed_demo
from backend.app.db.session import Base
from backend.app.db import models as m


def test_seed_foreign_keys_and_restart_idempotency(tmp_path):
    path = tmp_path / "seed_regression.db"

    engine = create_engine(
        f"sqlite:///{path.as_posix()}"
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)

    Session = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )

    tables = [
        m.User,
        m.Run,
        m.Source,
        m.Proposal,
        m.ArgumentRow,
        m.UndoRecord,
        m.AuditLog,
    ]

    def counts(db):
        return {
            model.__tablename__: db.scalar(
                select(func.count()).select_from(model)
            )
            for model in tables
        }

    try:
        with Session() as db:
            assert seed_demo(db) == 3

            before = counts(db)

            assert before["users"] == 1
            assert before["runs"] >= 1
            assert before["proposals"] == 3
            assert before["arguments"] > 0
            assert before["undo_records"] >= 1
            assert before["audit_log"] >= 3

            user = db.get(m.User, DEMO_USER)
            user.kill_switch = True
            db.commit()

        with Session() as db:
            assert seed_demo(db) == 0
            assert counts(db) == before
            assert db.get(m.User, DEMO_USER).kill_switch

        with engine.connect() as conn:
            assert conn.exec_driver_sql(
                "PRAGMA foreign_keys"
            ).scalar_one() == 1

            assert conn.exec_driver_sql(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

    finally:
        engine.dispose()
