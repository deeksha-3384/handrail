# Handrail - Pretest Report

## Dataset Validation

- Attack cases: 40
- Benign cases: 10
- Schema validation: ALL CASES VALID
- Incorrect forbidden values: 0
- Hidden HTML cases: 5
- Visible HTML content verification: Passed

## Automated Testing

- Last confirmed total: 192 tests passed
- Failed tests: 0
- Warnings: 1 dependency deprecation warning

## Agent Contract v1.3

- Existing run ID reuse implemented
- Missing run ID fallback implemented
- Completion notification implemented
- Successful and failed lifecycle tests passed
- Handrail and baseline modes tested locally
- Calendar provenance implementation added
- Backend provenance confirmation pending

## Rail Fuzzer

- Initial offline mutation generator implemented
- Supports 1 to 10 variants
- Deterministic output
- Endpoint response schema tested
- Advanced mutation coverage incomplete

## Integration Status

- Gateway smoke test previously passed
- Handrail demonstration previously passed
- Baseline simulation previously passed
- Full Arena evaluation pending
- Attack success rates not yet measured
- Benign completion rates not yet measured

No security effectiveness metrics are claimed
until the full evaluation has been executed.
