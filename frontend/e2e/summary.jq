# Step summary from the JSON report that merge-reports writes.
def tests: .. | objects | select(has("specs")) | .specs[] | . as $spec | .tests[]
  | {status, project: .projectName, at: "e2e/\($spec.file):\($spec.line)", title: $spec.title};
def section($heading; $status):
  [tests | select(.status == $status)] as $found
  | "", "### \($heading) (\($found | length))",
    ($found[] | "- [\(.project)] `\(.at)` \(.title)",
      "  - Reproduce: `cd frontend && pnpm test:e2e \(.at) --project=\(.project)`");
"## E2E results",
(.stats | "Passed \(.expected), failed \(.unexpected), flaky \(.flaky), skipped \(.skipped)"),
section("Failed"; "unexpected"),
section("Flaky"; "flaky"),
(.errors[]? | "", "Run error:", "```", (.message | gsub("\u001b\\[[0-9;]*m"; "")), "```")
