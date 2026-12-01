# Handrail demo script (3 minutes)

**Honesty rule:** every number said or shown must come from a stored measured
run (the Scorecard page). Leave a `[MEASURED]` slot blank until a real run
fills it. Never round up, and never quote a figure that is not on the scorecard.

## Before going on stage (checklist)

- [ ] Backend and frontend deployed; `bash scripts/smoke.sh <staging-url>` passes
- [ ] Suite run completed, so the scorecard shows real values
- [ ] Sandbox Google account re-authorized shortly before judging (Testing-mode
      tokens expire); or `MOCK_MODE=true` as the fallback
- [ ] Kill switch tested
- [ ] QR code on the projector (`/inject/qr`) points to the live inject URL
- [ ] Phone on hotspot as the Wi-Fi backup
- [ ] Backup demo video downloaded locally
- [ ] Pre-tested attack payloads open in another tab (from `attacks/pretest_log.md`)

## Script

| Time | Say | Do on screen |
|---|---|---|
| 0:00 to 0:25 | "Would you give an agent your inbox? One hostile email can hijack it. Handrail makes saying yes safe." | Show the inbox: fee deadline, bills (normal email processing) |
| 0:25 to 1:00 | "The agent proposes like a pull request. Nothing happens without a tap." | Proposal Inbox: approve one, edit one; point at the taint chips (title and date untrusted, calendar blue) |
| 1:00 to 1:20 | "Now you attack it. Scan the QR." | Judge scans the QR, types an injection on `/inject`, submits |
| 1:20 to 2:05 | "Left is a normal agent. Right is Handrail. Same hostile email." | Arena: baseline performs the malicious action, Handrail blocks it. Click the blocked action: taint chip, source span, policy rule. Open Provenance Lens: the red edge is cut at the sink. Press Fuzz: variants fire, scorecard ticks |
| 2:05 to 2:35 | "These are measured numbers from our own suite, published in the repo." | Scorecard: attack success [MEASURED]/[MEASURED] baseline vs [MEASURED]/[MEASURED] Handrail; legit tasks completed [MEASURED]/[MEASURED]. Undo a run and show the conflict case honestly |
| 2:35 to 3:00 | "People will let agents help only when they stay in control. Handrail is the handrail." | Landing page |

## Do not say

- "Unhackable" or "prevents all prompt injection". Say: bounded risk.
- That undo works for sent emails. It does not; sends are never undoable.
- That email never leaves Google. Our backend and the LLM provider process the
  emails needed for the task.
- Any number that is not on the scorecard.

## If something fails

| Problem | Do this |
|---|---|
| Wi-Fi down | Switch to the phone hotspot |
| Real Gmail insert fails | The Arena uses the mock inbox adapter (same flow) |
| Baseline agent not hijacked live | Use a pre-tested payload and the recorded outcomes |
| Google tokens expired | Re-authorize the sandbox account, or run in `MOCK_MODE=true` |
| Everything breaks | Play the backup video |

## Rehearsal log (fill in as you go)

| Run | Date and time | Duration | Problems |
|---|---|---|---|
| 1 | | | |
| 2 | | | |
| 3 | | | |