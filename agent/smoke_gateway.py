"""Manual check against a running backend: python -m agent.smoke_gateway

Reads only. Prints IDs and counts, never email text.
"""

import sys

from agent.config import load_settings
from agent.gateway_client import GatewayError, HandrailGateway


def main() -> int:
    try:
        with HandrailGateway.from_settings(load_settings()) as gateway:
            run = gateway.create_run(
                "Gateway smoke test", user_inputs={"calendar_id": "primary"}
            )
            print(f"run created: {run.run_id}")
            listing = gateway.list_messages(run.run_id)
            print(f"messages listed: {len(listing.messages)}")
            if not listing.messages:
                print("FAILED: the backend returned no messages")
                return 1
            email = gateway.read_message(run.run_id, listing.messages[0].id)
            print(
                f"message read: {email.message.id} source={email.source_id} "
                f"body_chars={len(email.message.body_text)}"
            )
    except GatewayError as exc:
        print(f"FAILED: {exc}")
        return 1
    print("SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
