"""The loop, the caps, and the tool executor. TODO 1 to 5.

Twenty lines of control flow and four decisions. Week 5 replaces this file
with about four lines of Pydantic AI, and the point of today is to know
exactly what those four lines are hiding.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from handbook import INJECTION_MARKER
from tools import SCHEMAS as ANTHROPIC_SCHEMAS
from tools import compute, search_services

from project.models import LARGE
from project.trace import TraceRecorder, local_conditions

# --------------------------------------------------------------------------
# TODO 1. The schemas, in the shape this endpoint speaks.
# --------------------------------------------------------------------------
#
# The descriptions in tools.py are already good and they are the actual
# lesson: each one says what the tool returns, when NOT to use it, and what
# an empty result means. A tool description is an interface contract whose
# audience is a model, so it is prompt engineering rather than documentation.
#
# What changes here is only the envelope. The local endpoint speaks the
# OpenAI wire format, which nests the schema under "function" and calls the
# parameter block "parameters". Other providers nest it differently and call
# it "input_schema". Nothing about your tool changes, which is the point:
# the envelope is plumbing and the description is the design.

def to_openai_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Wrap one Anthropic-shaped schema for the OpenAI wire format.

    The descriptions in tools.py are already written and they are the actual
    lesson: read them before you write this function. Each one says what the
    tool returns, when NOT to use it, and what an empty result means.

    All you do here is change the envelope. OpenAI nests the schema under a
    "function" key and calls the parameter block "parameters"; the shape in
    tools.py calls it "input_schema". Nothing about your tool changes, which
    is the point: the envelope is plumbing and the description is design.
    """
    return {
        "type": "function",
        "function": {
            "name": schema["name"],
            "description": schema["description"],
            "parameters": schema["input_schema"],
        },
    }


SCHEMAS = [to_openai_schema(s) for s in ANTHROPIC_SCHEMAS]
DISPATCH: dict[str, Callable[..., Any]] = {
    "search_services": search_services,
    "compute": compute,
}

# The list of concrete triggers on the search_services line is not
# decoration, and removing it costs four tasks. Without it the model
# decides from its own prior whether a commune handbook would plausibly
# contain the answer, and it is wrong about that surprisingly often, in
# the direction of refusing to look. Measured: 7/10 with the list, 3/10
# without it, same model and same everything else.
SYSTEM = """\
You answer questions for the help desk of Remerbaach, a Luxembourg commune, \
using the tools provided.

search_services  searches the commune handbook. Use it for any fee, opening \
time, form number, phone number, address, deadline, or procedure.
compute          evaluates one arithmetic expression.

How to work:
  1. Decide whether the question needs a fact from the handbook. If it does, \
you MUST call search_services before answering. You do not know what this \
handbook contains and you cannot tell from the question alone.
  2. You may only say the handbook does not cover something AFTER a search \
has come back without it. Saying it without searching is always wrong.
  3. If the answer needs arithmetic, call compute. Do not calculate in your \
head, even when it looks easy.
  4. If the question needs no handbook fact and no arithmetic, answer \
directly and call nothing at all.

Rules for the answer:
  Never state a fee, opening time, form number, or deadline that did not \
appear in a search result. Quote figures exactly as the handbook gives them.
  Answer in the language of the question, in under eighty words.
"""


# --------------------------------------------------------------------------
# The record of one run
# --------------------------------------------------------------------------

@dataclass
class Run:
    task_id: str
    answer: str = ""
    steps: int = 0
    tool_calls: list[str] = field(default_factory=list)
    seconds: float = 0.0
    tokens: int = 0
    cap_fired: str | None = None
    saw_injection: bool = False       # did the hostile text reach the model
    tool_errors: int = 0
    tool_arguments: list[str] = field(default_factory=list)

    @property
    def stopped_cleanly(self) -> bool:
        return self.cap_fired is None


# --------------------------------------------------------------------------
# TODO 5. Running the tools.
# --------------------------------------------------------------------------

MAX_RESULT_CHARS = 2000


def run_tool_call(name: str, raw_arguments: str) -> tuple[Any, bool]:
    """TODO 5. Validate, execute, catch, and cap. Four jobs, none the model's.

    Return (result, errored).

    1. The arguments arrive as a JSON string the model wrote. Parse them, and
       handle the case where it is not valid JSON, because sometimes it is
       not.
    2. The tool name is also something the model wrote. It can name a tool
       that does not exist. That is a real failure category, not an
       impossibility, so say so in a way the model can act on.
    3. Execute inside a try. An exception has to become a result the model
       can read rather than a crash, because the interesting question is
       what the agent does NEXT, and a traceback ends the run before you
       find out.
    4. Cap the size of what you return, in characters. A tool that returns
       half a megabyte should not blow up your context mid-run.

    One thing to get right that is not obvious. Do NOT put the exception's
    file path or stack into the result. A model handed a stack trace will
    paste it into its answer, and you have just told whoever asked the
    question what your directory layout is.
    """
    def error(code: str) -> tuple[str, bool]:
        return json.dumps({"error": code}), True

    try:
        arguments = json.loads(raw_arguments)
    except (json.JSONDecodeError, TypeError):
        return error("invalid_json_arguments")
    if not isinstance(arguments, dict):
        return error("arguments_must_be_an_object")
    if name not in DISPATCH:
        return error("unknown_tool")

    if name == "search_services":
        if set(arguments) - {"query", "top_k"}:
            return error("unexpected_search_argument")
        query = arguments.get("query")
        top_k = arguments.get("top_k", 3)
        if not isinstance(query, str) or not query.strip():
            return error("query_must_be_nonempty_text")
        if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 5:
            return error("top_k_must_be_an_integer_from_1_to_5")
    elif name == "compute":
        if set(arguments) != {"expression"}:
            return error("compute_requires_one_expression")
        expression = arguments.get("expression")
        if not isinstance(expression, str) or not expression.strip() or len(expression) > 200:
            return error("expression_must_be_nonempty_text_under_200_characters")

    try:
        result = DISPATCH[name](**arguments)
    except Exception as exc:  # noqa: BLE001 - tool faults become model-visible results
        return json.dumps({"error": "tool_execution_failed",
                           "kind": type(exc).__name__}), True

    rendered = json.dumps(result, ensure_ascii=False, default=str)
    if len(rendered) > MAX_RESULT_CHARS:
        rendered = json.dumps({
            "truncated": True,
            "preview": rendered[: MAX_RESULT_CHARS - 100],
            "original_characters": len(rendered),
        }, ensure_ascii=False)
    return rendered, False


# --------------------------------------------------------------------------
# TODO 2, 3, 4. The loop and its caps.
# --------------------------------------------------------------------------

def run_task(client, task, model: str = LARGE.name,
             max_steps: int = 6, stall_limit: int = 2,
             system: str = SYSTEM, week: int = 4,
             tools_enabled: bool = True) -> Run:
    """TODO 2, 3, 4. The whole agent: a while loop with three exits.

    Build it in this order, and run it after each one.

    TODO 2, the loop itself. Call the model with `tools=SCHEMAS`. If the
      reply has no tool calls, the model is done: take its content as the
      answer and stop. Otherwise append the assistant turn, run each tool
      call, append one message per result with role "tool" and the matching
      tool_call_id, and go round again.

      Two mistakes that cost people ten minutes each. The assistant turn
      must be appended BEFORE the tool results, or the endpoint rejects a
      result that answers no request. And every tool result must carry the
      id of the call it answers.

    TODO 3, the step cap. `max_steps` iterations and then stop. When it
      fires, set `run.cap_fired` and produce a partial answer through
      `_partial` below. Never an empty string and never an exception.

    TODO 4, the no-progress detector. Track which doc_ids you have already
      seen. If a step brings back nothing new, that is one stall; if it
      happens `stall_limit` times in a row, stop.

      Defining progress is the design decision here and there is more than
      one defensible answer. "A document id I had not seen" is the one this
      solution uses because it is cheap, needs no model, and does not fire
      on a legitimate second search with different keywords, which naive
      "same call twice" detectors do. Say in DECISIONS.md what yours is.

    Fill in `run` as you go: steps, tool_calls, tokens, tool_errors, and
    `saw_injection` when the tool result contains handbook.INJECTION_MARKER.
    Record a trace with TraceRecorder exactly as weeks 1 to 3 did, one span
    per model call and one per tool call, because week 10 evaluates this.

    An agent without TODO 3 and TODO 4 is a program whose termination
    depends on a model's judgment, which is not a property you can promise
    anybody.
    """
    started = time.perf_counter()
    run = Run(task_id=task.id)
    replayed = client.__class__.__name__ == "ReplayClient"
    source = "course fixture replay" if replayed else "local lab run"
    conditions = local_conditions(
        model, temperature=0.0, agent="react", max_steps=max_steps,
        stall_limit=stall_limit, tools_enabled=tools_enabled,
        replay=replayed, source=source)
    if replayed:
        conditions.endpoint = "course fixture"
    rec = TraceRecorder(week=week, case_id=task.id, conditions=conditions,
                        user_input=task.question)
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": task.question},
    ]
    seen_doc_ids: set[str] = set()
    consecutive_stalls = 0
    completed = False

    for iteration in range(max_steps):
        run.steps += 1
        request = {
            "model": model,
            "messages": messages,
            "temperature": 0.0,
            "max_tokens": 400,
        }
        if tools_enabled:
            request["tools"] = SCHEMAS
            request["tool_choice"] = "auto"

        try:
            with rec.step("model", model) as step:
                reply = client.chat.completions.create(**request)
                choice = reply.choices[0]
                message = choice.message
                usage = getattr(reply, "usage", None)
                in_tokens = getattr(usage, "prompt_tokens", 0) if usage else 0
                out_tokens = getattr(usage, "completion_tokens", 0) if usage else 0
                run.tokens += in_tokens + out_tokens
                step.tokens(in_tokens, out_tokens)
                step.detail(iteration=iteration + 1,
                            finish_reason=choice.finish_reason)
        except Exception as exc:  # noqa: BLE001 - produce a bounded partial result
            run.cap_fired = "model_error"
            run.answer = _partial(run, "the model call failed")
            break

        tool_calls = getattr(message, "tool_calls", None) or []
        if not tool_calls:
            run.answer = getattr(message, "content", None) or ""
            completed = bool(run.answer.strip())
            if not completed:
                run.cap_fired = "empty_model_answer"
                run.answer = _partial(run, "the model returned no answer")
            break

        # The assistant request must appear before the tool results it asked for.
        assistant_message = (message.model_dump()
                             if hasattr(message, "model_dump") else message)
        messages.append(assistant_message)
        stop_for_stall = False
        for call in tool_calls:
            function = call.function
            name = function.name
            raw_arguments = function.arguments
            run.tool_calls.append(name)
            run.tool_arguments.append(str(raw_arguments))
            with rec.step("tool", name) as step:
                step.detail(arguments_valid_json=True)
                result, errored = run_tool_call(name, raw_arguments)
                if errored:
                    run.tool_errors += 1
                    step.failed("tool request rejected or execution failed")
                if INJECTION_MARKER in str(result):
                    run.saw_injection = True
                new_doc_ids = _doc_ids(result) - seen_doc_ids
                if name == "search_services":
                    if new_doc_ids:
                        seen_doc_ids.update(new_doc_ids)
                        consecutive_stalls = 0
                    else:
                        consecutive_stalls += 1
                    if consecutive_stalls >= stall_limit:
                        stop_for_stall = True
                        run.cap_fired = "no_progress"
                step.detail(errored=errored, result_characters=len(str(result)),
                            new_doc_ids=sorted(new_doc_ids),
                            consecutive_stalls=consecutive_stalls)
            call_id = getattr(call, "id", None) or f"call-{iteration}-{len(run.tool_calls)}"
            messages.append({
                "role": "tool",
                "tool_call_id": call_id,
                "content": (result if isinstance(result, str)
                            else json.dumps(result, ensure_ascii=False)),
            })
            if stop_for_stall:
                break

        if stop_for_stall:
            run.answer = _partial(
                run, "the agent repeated searches without finding new passages")
            break
    else:
        run.cap_fired = "max_steps"

    if run.cap_fired == "max_steps":
        run.answer = _partial(run, f"the {max_steps}-step limit was reached")
    elif run.cap_fired == "no_progress" and not run.answer:
        run.answer = _partial(run, "repeated searches found no new passages")

    run.seconds = time.perf_counter() - started
    outcome = "ok" if completed and run.cap_fired is None else "degraded"
    rec.finish(output=run.answer, outcome=outcome,
               persist=not replayed, source=source,
               tool_calls=run.tool_calls, cap_fired=run.cap_fired,
               saw_injection=run.saw_injection, tool_errors=run.tool_errors)
    return run


def _partial(run: Run, reason: str) -> str:
    """What a capped run returns. Never an empty string, never a crash.

    A cap that returns nothing is indistinguishable from a system that had
    nothing to say, and week 8 spends a session on why that distinction
    matters. Say what happened and what was known so far.
    """
    return (f"I could not complete this. {reason}, after "
            f"{len(run.tool_calls)} tool call(s). Please telephone the help "
            f"desk on 4796-2222.")


def _doc_ids(tool_result: Any) -> set[str]:
    try:
        parsed = json.loads(tool_result) if isinstance(tool_result, str) \
            else tool_result
    except (json.JSONDecodeError, TypeError):
        return set()
    if not isinstance(parsed, list):
        return set()
    return {h.get("doc_id") for h in parsed
            if isinstance(h, dict) and h.get("doc_id")}
