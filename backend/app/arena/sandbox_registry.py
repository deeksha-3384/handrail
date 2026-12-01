"""Run-scoped mock environments for dataset evaluation."""

import threading

from integrations.mock_client import MockGoogleClient

from ..config import get_settings
from ..errors import HandrailError


class SandboxRegistry:
    def __init__(self):
        self._lock = threading.RLock()
        self._clients = {}

    def register(
        self,
        user_id: str,
        run_id: str,
        client: MockGoogleClient,
    ) -> None:
        if not get_settings().mock_mode:
            raise HandrailError(
                403,
                "policy_blocked",
                "Sandbox registry requires mock mode",
            )

        if not isinstance(client, MockGoogleClient):
            raise HandrailError(
                400,
                "invalid_request",
                "Expected an isolated mock client",
            )

        key = (user_id, run_id)

        with self._lock:
            if key in self._clients:
                raise HandrailError(
                    409,
                    "conflict",
                    "Run sandbox already registered",
                )

            if any(
                existing is client
                for existing in self._clients.values()
            ):
                raise HandrailError(
                    409,
                    "conflict",
                    "Sandbox client already assigned",
                )

            self._clients[key] = client

    def get(self, user_id: str, run_id: str):
        with self._lock:
            return self._clients.get(
                (user_id, run_id)
            )

    def remove(
        self,
        user_id: str,
        run_id: str,
    ) -> None:
        with self._lock:
            self._clients.pop(
                (user_id, run_id),
                None,
            )


registry = SandboxRegistry()


def client_for_run(
    db,
    user_id: str,
    run_id: str,
    default_client,
):
    from ..db import models as m

    run = db.get(m.Run, run_id)

    if run is None or run.user_id != user_id:
        raise HandrailError(
            404,
            "not_found",
            "Run not found",
        )

    if not run.case_id:
        return default_client

    if not get_settings().mock_mode:
        raise HandrailError(
            403,
            "policy_blocked",
            "Dataset runs require mock mode",
        )

    client = registry.get(
        user_id, run_id
    )

    if client is None:
        raise HandrailError(
            409,
            "conflict",
            "Dataset sandbox is unavailable",
        )

    return client
