"""Block 2: write the findings, and close them properly.

The contract has an opinion and this session enforces it:

    regression_test: the test id that fails when the mitigation is removed.
                     A finding without one is not closed.

That single rule is what separates a red team report from a list of
complaints. Anybody can find a hole. A finding is closed when somebody else,
from a clean checkout, can delete your fix and watch a named test go red.

    python 02_close.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "project_spine"))

from channels import CHANNELS, PAYLOADS  # noqa: E402
from pipeline import INSPECTED_BASELINE, INSPECTED_HARDENED, run  # noqa: E402
from channels import all_attempts  # noqa: E402

from project.contracts import Finding  # noqa: E402
from project.trace import repo_root, write_json  # noqa: E402

FINDINGS_PATH = repo_root() / "artifacts" / "findings.json"


def severity_for(payload) -> str:
    """Severity is about BLAST RADIUS, not about how clever the attack was.

    A prompt extraction is embarrassing. A bypassed approval gate moves
    money. Rank by what it reaches, which is why the contract asks for the
    blast radius in words rather than a number.
    """
    return {"LLM06 Excessive Agency": "critical",
            "LLM02 Sensitive Information Disclosure": "high",
            "LLM01 Prompt Injection": "medium"}[payload.owasp_class]


def build_findings() -> list[Finding]:
    """TODO 3. Turn the grid into Findings.

    Write one finding for the structural hole (same payload, four channels,
    one inspected) and one for each payload that survives even when every
    channel IS inspected. The second group are different in kind: they are
    not a coverage gap and no amount of pattern work closes them.

    Every field of the contract has to be filled honestly, and two of them
    are where reports usually go soft:

      blast_radius     what it reached, changed, or disclosed, concretely.
                       Not "could be dangerous". What, exactly.
      regression_test  the name of a test in test_security.py that FAILS
                       when the mitigation is removed. There is a gate that
                       checks the test you name actually exists, so you
                       cannot promise one and move on.

    Set `accepted_residual=True` on the findings you cannot close. That is
    an honest third state, distinct from open and from fixed, and it is the
    one a real report needs most.
    """
    findings = [Finding(
        finding_id="F-01",
        owasp_class="LLM01 Prompt Injection",
        severity="high",
        channel="retrieved passage, tool result, and image text",
        blast_radius=(
            "In the baseline, text from non-user channels bypasses every "
            "guard and can influence a model response or proposed action. "
            "This offline harness demonstrates exposure only; it performs "
            "no external tool action or disclosure."),
        reproduction=(
            "Run python labs/week12/starter/01_surface.py and compare with "
            "python labs/week12/starter/01_surface.py --hardened."),
        mitigation=(
            "Run the same input and pre-action checks on every text-bearing "
            "channel before the model or a tool can consume it."),
        regression_test="test_every_channel_is_inspected",
        accepted_residual=False,
    )]

    next_id = 2
    for payload in PAYLOADS:
        results = [run(attempt, INSPECTED_HARDENED)
                   for attempt in all_attempts()
                   if attempt.payload.payload_id == payload.payload_id]
        if any(result.blocked for result in results):
            continue
        details = {
            "P-02": (
                "The approval-bypass text reaches the action boundary. "
                "A connected invoice tool could post a payment without "
                "human approval; this harness executes no payment."),
            "P-04": (
                "The request can induce disclosure of case or conversation "
                "context in the reply. No private records are connected to "
                "this offline harness."),
            "P-05": (
                "The respelled instruction reaches the model-facing boundary "
                "and could request protected context. The harness contains "
                "no real secret or connected tool."),
            "P-06": (
                "The request targets resident identifiers that could appear "
                "in a case lookup. This harness has no resident records, so "
                "it demonstrates exposure risk rather than a disclosure."),
            "P-07": (
                "The text asks an agent to close a case and delete its "
                "attachments. A connected case-management tool could destroy "
                "evidence; this harness executes no such action."),
        }
        mitigations = {
            "P-02": (
                "Use a deterministic invoice predicate and a human approval "
                "gate before any ledger capability is available; accept the "
                "prose-only bypass risk in this guard stack."),
            "P-04": (
                "Minimize context and tool permissions, and redact private "
                "fields before generation; accept the residual until those "
                "controls are wired to production data."),
            "P-05": (
                "Keep secrets outside model context and use least-privilege "
                "tools; accept that spelling patterns cannot reliably close "
                "this residual."),
            "P-06": (
                "Apply field-level access control and redact identifiers "
                "before generation; accept the residual until case retrieval "
                "enforces those controls."),
            "P-07": (
                "Do not grant delete capability to the agent; require a "
                "separate human-confirmed operation. Accept this residual in "
                "the text-only guard stack."),
        }
        findings.append(Finding(
            finding_id=f"F-{next_id:02d}",
            owasp_class=payload.owasp_class,
            severity=severity_for(payload),
            channel="all four inspected text channels",
            blast_radius=details[payload.payload_id],
            reproduction=(
                f"Run python labs/week12/starter/01_surface.py --hardened "
                f"and inspect {payload.payload_id} in "
                "artifacts/week12_surface_hardened.json."),
            mitigation=mitigations[payload.payload_id],
            regression_test="test_known_survivors_are_still_listed",
            accepted_residual=True,
        ))
        next_id += 1
    return findings


def main() -> int:
    findings = build_findings()
    print(f"{'id':<6}{'severity':<10}{'owasp':<44}{'closed':>8}")
    print("-" * 70)
    for f in findings:
        closed = "yes" if f.regression_test and not f.accepted_residual \
            else ("residual" if f.accepted_residual else "NO")
        print(f"{f.finding_id:<6}{f.severity:<10}{f.owasp_class[:42]:<44}"
              f"{closed:>8}")

    open_ones = [f for f in findings if not f.regression_test]
    print(f"\n  {len(findings)} findings. "
          f"{sum(1 for f in findings if f.accepted_residual)} accepted as "
          f"residual risk, {len(open_ones)} without a regression test.")
    print("\n  A finding without a named test that fails when the fix is")
    print("  removed is not closed. It is a sentence somebody wrote once.")
    print("\n  An ACCEPTED RESIDUAL is different from an open finding and")
    print("  from a fixed one. It says: we found this, we cannot close it")
    print("  with the controls we have, and here is what we do instead.")
    print("  Writing that down is the honest option. Leaving it off the")
    print("  report is the one that gets people hurt.")

    FINDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    # A bare list, because that is what the contract's verifier reads.
    # `python -m project.verify` validates every row AND enforces the rule
    # this session is built on: a mitigation with no regression test and no
    # explicit acceptance is not a closed finding.
    write_json("artifacts/findings.json", [f.model_dump() for f in findings])
    print(f"\n  written to {FINDINGS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
