#!/usr/bin/env bash
# Smoke test: hit the main backend endpoints and report PASS/FAIL.
# Usage: bash scripts/smoke.sh [BASE_URL]     (default http://localhost:8000/v1)
BASE="${1:-http://localhost:8000/v1}"
pass=0
fail=0

check() {  # check <label> <method> <path> [json body]
  local label="$1" method="$2" path="$3" body="${4:-}" code
  if [ -n "$body" ]; then
    code=$(curl -s -o /dev/null -w "%{http_code}" -X "$method" \
      -H "Content-Type: application/json" -d "$body" "$BASE$path")
  else
    code=$(curl -s -o /dev/null -w "%{http_code}" -X "$method" "$BASE$path")
  fi
  case "$code" in
    2*) echo "PASS  $label ($code)"; pass=$((pass + 1)) ;;
    *)  echo "FAIL  $label ($code)"; fail=$((fail + 1)) ;;
  esac
}

check "health"            GET  /healthz
check "me"                GET  /me
check "proposals"         GET  /proposals
check "rails"             GET  /rails
check "audit"             GET  /audit
check "attack list"       GET  /arena/attacks
check "scorecard"         GET  /arena/scorecard
check "inject (arena)"    POST /arena/inject \
  '{"from_name":"Smoke Test","subject":"smoke test","body":"hello from smoke.sh"}'

echo "----"
echo "passed: $pass  failed: $fail"
[ "$fail" -eq 0 ]