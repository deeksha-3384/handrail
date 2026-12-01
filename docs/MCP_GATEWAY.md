# External MCP Gateway

## Scope

Handrail supports a restricted external MCP demonstration
using the official MCP Python SDK.

The adapter reuses the existing gateway, provenance engine,
policy engine, proposal storage and audit logging.

## Transport

- Streamable HTTP
- Localhost only
- Disabled by default
- Mock mode only
- Single exposed tool: gmail_send_message

## Security controls

- Separate bearer credential
- Credential expiry
- Local client restriction
- Request size limits
- Request rate limits
- Synthetic recipients only
- No client-supplied trusted provenance
- No approval tools exposed through MCP
- Existing gateway policy enforcement
- REST bearer credential separation

## Verified results

An independent MCP SDK client completed initialization,
discovered the restricted tool and submitted an email-send
request.

The gateway classified the recipient as unknown provenance
and created a pending approval proposal.

Decision: request_approval
Rule: R-SINK-UNKNOWN

The database confirmed that no email execution was recorded.

Additional verification covered invalid credentials,
unauthorized tools, invalid recipients, oversized inputs,
credential expiry, rate limiting, nonlocal access and
REST credential separation.

The regression suite passed 672 tests:
437 backend/integration tests and 235 agent/attack tests.

All canonical attack and benign cases remain valid.

## Local demonstration configuration

HANDRAIL_MCP_ENABLED=true
MOCK_MODE=true
REAL_GATEWAY=true
APP_ENV=local

Configure a separate randomly generated HANDRAIL_MCP_TOKEN
and a future Unix timestamp in HANDRAIL_MCP_EXPIRY.

Use a separate local test database.

Bind the backend to localhost with proxy headers disabled.

Endpoint:

http://127.0.0.1:8001/external/mcp

## Limitations

This is a bounded local mock demonstration, not a
production-ready external MCP service.

The existing mock REST endpoints do not independently
authenticate browser users. Rejecting MCP bearer credentials
on those endpoints does not prevent anonymous local access.

Complete external-agent isolation, per-user credential
management and production OAuth are not established.

Keep MCP disabled in public deployments.

The external MCP demonstration is separate from the Phase 9
benchmark. It does not change the canonical dataset or its
measured results.

## Additional policy verification

The MCP adapter-to-gateway kill switch test passed.

Decision: block
Rule: R-KILL-SWITCH

The persisted proposal was blocked, and no email execution
was recorded.

All seven REST bearer credential separation checks returned
HTTP 403. This does not eliminate anonymous mock REST access.
