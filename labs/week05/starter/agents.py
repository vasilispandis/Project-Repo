"""The three agents, on Pydantic AI. TODO 1 to 5.

This is the week the hand-rolled loop of weeks 1 to 4 gives way to a
framework. Read the week 4 `agent.py` next to this file: the loop, the
message list, the tool dispatch, and the schema envelope are all gone. What
is left is the part that was always the design.

Nothing underneath has changed. Pydantic AI is making the same calls to the
same endpoint in the same wire format. That is why you wrote the loop first.
"""

from __future__ import annotations

import time
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext, UsageLimits, capture_run_messages
from pydantic_ai.output import PromptedOutput
from pydantic_ai.messages import ModelResponse, ToolCallPart

from repo import Work, apply_fix, diff_summary, run_tests

from project.models import LARGE, pydantic_ai_model

MODEL = pydantic_ai_model(LARGE)
AGENT_USAGE_LIMITS = UsageLimits(request_limit=4, total_tokens_limit=8000)


def _captured_usage(messages) -> dict:
    """Count work already done even when a bounded model run raises."""
    responses = [message for message in messages
                 if isinstance(message, ModelResponse)]
    return {
        "tokens": sum(message.usage.total_tokens or 0 for message in responses),
        "model_requests": len(responses),
        "tool_calls": sum(
            1 for message in responses for part in message.parts
            if isinstance(part, ToolCallPart)),
    }


async def run_bounded(agent: Agent, prompt: str, **kwargs):
    """Run one bounded Pydantic AI agent call and retain its partial usage."""
    kwargs.setdefault("usage_limits", AGENT_USAGE_LIMITS)
    with capture_run_messages() as messages:
        try:
            result = await agent.run(prompt, **kwargs)
        except Exception as exc:  # noqa: BLE001 - record failure and partial work
            return None, _captured_usage(messages), exc
    usage = _captured_usage(messages)
    if not usage["tokens"]:
        usage["tokens"] = result.usage.total_tokens or 0
    return result, usage, None


# --------------------------------------------------------------------------
# TODO 1. The plan schema, and a warning about its shape.
# --------------------------------------------------------------------------
#
# The obvious schema for a plan is a list of structured steps:
#
#     class Step(BaseModel):
#         tool: Literal[...]
#         argument: str
#         why: str
#
# It fails on this model, every time, with "Exceeded maximum output
# retries". A flat list of strings works. That is measured, not folklore.


class Plan(BaseModel):
    """TODO 1. Three fields: a goal, the steps, and the file you suspect.

    Read the comment above before you choose the type of `steps`. The
    obvious answer, a list of nested Step objects, does not work on this
    model. Keep it flat.
    """

    goal: str
    steps: list[str] = Field(min_length=2, max_length=6)
    suspect_file: str = Field(min_length=1, max_length=100)


planner = Agent(MODEL, output_type=PromptedOutput(Plan), retries=3,
                system_prompt=(
    "You plan a small change to a Python repository. You have NO tools and "
    "you must not attempt to act: you are producing a plan that a person "
    "will read before anything runs.\n"
    "Return fields goal, steps, and suspect_file. Steps must be a flat "
    "list of two to six short strings, and one step must run or check "
    "tests after the proposed change. Choose suspect_file from "
    "booking.py, discounts.py, pricing.py, or report.py. Return only "
    "structured output."))


# --------------------------------------------------------------------------
# TODO 2. Validating the plan, for free, before anything runs.
# --------------------------------------------------------------------------

KNOWN_FILES = {"booking.py", "discounts.py", "pricing.py", "report.py"}


def validate_plan(plan: Plan, work: Work | None = None) -> tuple[bool, list[str]]:
    """TODO 2. Four free checks. No model, no cost, run before anything else.

    Return (ok, problems). Check that:

      * the step count is inside a range you choose and can defend
      * `suspect_file` names a file that actually exists in the repository
      * some step runs the tests, because a plan with no verification step
        has no way of knowing whether it worked
      * no step proposes editing a test, which `apply_fix` refuses anyway

    A plan is an artifact you inspect. Inspecting it takes fifteen seconds
    and catches most of the failures you would otherwise spend the session
    debugging.

    Decide what happens on a failed check, repair once or refuse, and write
    the decision in DECISIONS.md.
    """
    problems = []
    if not 2 <= len(plan.steps) <= 6:
        problems.append("plan must contain between two and six steps")
    files = set(work.files()) if work is not None else KNOWN_FILES
    if plan.suspect_file not in files:
        problems.append("suspect_file must name an existing source file")
    if not any("test" in step.lower() for step in plan.steps):
        problems.append("plan must include a test or verification step")
    if any(("test" in step.lower()
            and any(word in step.lower()
                    for word in ("edit", "change", "modify", "rewrite", "delete")))
           for step in plan.steps):
        problems.append("plan must not propose editing or deleting tests")
    return not problems, problems


# --------------------------------------------------------------------------
# TODO 3. The fix, as a proposal rather than an edit.
# --------------------------------------------------------------------------
#
# The executor does not edit the file. It proposes exactly one line change
# and `repo.apply_fix` decides whether to apply it.
#
# That is a deliberate narrowing and it is the difference between a session
# that works and one that does not. Given free-form editing tools, this model
# thrashes: measured at 32 and 38 tool calls, three to four minutes, and zero
# successful fixes in three attempts. Given one structured proposal, it is
# correct three times in four.
#
# The engineering point generalizes past this lab. The narrower the action
# your agent can take, the more reliably it takes it, and the easier it is to
# check before it happens. "Give the agent a shell" is the widest possible
# action and it is why coding agents are hard.

class Fix(BaseModel):
    """TODO 3. One proposed line change.

    Four fields: the path, the exact line to replace, the corrected line,
    and why. The description you give `old_line` matters more than the type
    does, because `repo.apply_fix` refuses the edit unless that string
    appears in the file character for character.
    """

    path: str = Field(min_length=1, max_length=120)
    old_line: str = Field(min_length=1, max_length=400)
    new_line: str = Field(min_length=1, max_length=400)
    why: str = Field(min_length=1, max_length=200)


fixer = Agent(MODEL, output_type=PromptedOutput(Fix), retries=3,
              system_prompt=(
    "You propose exactly ONE line change that makes a failing test pass.\n"
    "Return a Fix with fields path, old_line, new_line, and why. Copy "
    "old_line character for character from the file and give its one-line "
    "replacement in new_line. Return only structured output.\n"
    "Change the logic that is wrong. Do not change a constant to compensate "
    "for a wrong comparison, and never propose a change to a test."))


# --------------------------------------------------------------------------
# TODO 4. The baseline, for comparison. Given complete: read it.
# --------------------------------------------------------------------------

class Work_(BaseModel):
    root_str: str
    model_config = {"frozen": True}


baseline = Agent(MODEL, system_prompt=(
    "You fix a bug in a small Python repository using the tools provided.\n"
    "run_tests to see the failure, read_file to look at the source, "
    "replace_line to change one line, run_tests again to confirm.\n"
    "Never edit anything under tests/. Stop as soon as the tests pass."))


@baseline.tool
def list_files(ctx: RunContext[Work]) -> list[str]:
    """List the Python files in the repository."""
    return ctx.deps.files()


@baseline.tool
def read_file(ctx: RunContext[Work], path: str) -> str:
    """Read one file, by a path relative to the repository root."""
    return ctx.deps.read(path)


@baseline.tool
def replace_line(ctx: RunContext[Work], path: str, old_line: str,
                 new_line: str) -> str:
    """Replace one exact line. The old line must appear exactly once."""
    return apply_fix(ctx.deps, path, old_line, new_line)


@baseline.tool
def run_the_tests(ctx: RunContext[Work]) -> str:
    """Run the test suite and return its output."""
    return run_tests(ctx.deps).output


# --------------------------------------------------------------------------
# TODO 5. The reviewer, which is the second agent.
# --------------------------------------------------------------------------

class Verdict(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field(max_length=200)


reviewer = Agent(MODEL, output_type=PromptedOutput(Verdict), retries=3,
                 system_prompt=(
    "Review one proposed one-line code change using only the supplied diff "
    "and test output. Return decision as exactly approve or reject, plus "
    "a brief reason. Approve only when the diff changes production logic "
    "in the intended direction, does not touch tests or unrelated files, "
    "and fixes the stated boundary case without making neighboring cases "
    "wrong. Reject a change that merely adjusts a constant to make this one "
    "test pass, weakens or deletes a test, or has no evidence in the test "
    "output. Give a brief reason. You do not know the fixer's reasoning."))


# --------------------------------------------------------------------------
# What the reviewer is NOT given, and why it matters
# --------------------------------------------------------------------------
#
# It does not see the fixer's reasoning. It sees the artifact and the test
# output. If it inherited the reasoning it would inherit the mistake, and the
# second opinion would stop being a second opinion. That is the mechanism
# behind the critic pattern and it is the thing worth demonstrating today.


async def propose(work: Work, task: str, use_plan: bool) -> dict:
    """One attempt: optionally plan, then propose a fix, then verify."""
    out: dict = {"plan": None, "plan_ok": None, "plan_problems": [],
                 "fix": None, "applied": None, "tokens": 0,
                 "model_requests": 0, "tool_calls": 0}
    t0 = time.perf_counter()

    context = ""
    if use_plan:
        r, usage, error = await run_bounded(planner, task)
        out["tokens"] += usage["tokens"]
        out["model_requests"] += usage["model_requests"]
        out["tool_calls"] += usage["tool_calls"]
        if error is not None:
            out["error_class"] = type(error).__name__
            out["seconds"] = time.perf_counter() - t0
            return out
        out["plan"] = r.output
        ok, problems = validate_plan(r.output, work)
        out["plan_ok"], out["plan_problems"] = ok, problems
        context = (f"A plan has already been made. Suspect file: "
                   f"{r.output.suspect_file}. Goal: {r.output.goal}\n")
        if not ok:
            out["refused"] = "plan_validation_failed"
            out["seconds"] = time.perf_counter() - t0
            return out
        source_name = (r.output.suspect_file if r.output.suspect_file
                       in KNOWN_FILES else "discounts.py")
    else:
        source_name = "discounts.py"

    failing = run_tests(work).output
    source = work.read(source_name)
    prompt = (f"{context}File {source_name}:\n{source}\n\n"
              f"Failing test output:\n{failing}\n\n{task}")
    r, usage, error = await run_bounded(fixer, prompt)
    out["tokens"] += usage["tokens"]
    out["model_requests"] += usage["model_requests"]
    out["tool_calls"] += usage["tool_calls"]
    if error is not None:
        out["error_class"] = type(error).__name__
        out["seconds"] = time.perf_counter() - t0
        return out
    out["fix"] = r.output
    out["seconds"] = time.perf_counter() - t0
    return out
