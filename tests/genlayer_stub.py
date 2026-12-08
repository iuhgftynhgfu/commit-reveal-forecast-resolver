"""Stdlib-only stub of the `genlayer` package for local testing.

Injects a fake `genlayer` module into sys.modules so
contracts/forecast_contract.py can be imported and exercised in plain
local Python, without the GenLayer SDK, runtime, web access, or any
LLM call.

- gl.Contract: instances get plain-dict `rounds` / `reputations`.
- gl.message.sender_address: settable via set_sender().
- gl.nondet.web.render / web.get: scripted queues (strings, or
  Exception instances to simulate fetch failure).
- gl.nondet.exec_prompt: scripted queue; records prompts.
- gl.vm.run_nondet_unsafe: runs leader, wraps result in Return, runs
  validator; True returns leader result, False raises UserError
  (modelling "no consensus, no state modified").

Test tooling only — NOT part of the deployed contract.
"""

import sys
import types

RESPONSES = []
PROMPTS = []
RENDER_QUEUE = []
GET_QUEUE = []
SENDER = ["0x0000000000000000000000000000000000000000"]


def queue_responses(responses):
    RESPONSES.extend(responses)


def queue_render(items):
    RENDER_QUEUE.extend(items)


def queue_get(items):
    GET_QUEUE.extend(items)


def set_sender(address):
    SENDER[0] = address


def reset():
    RESPONSES.clear()
    PROMPTS.clear()
    RENDER_QUEUE.clear()
    GET_QUEUE.clear()


class UserError(Exception):
    pass


class Return:
    def __init__(self, calldata):
        self.calldata = calldata


class TreeMap(dict):
    def __class_getitem__(cls, item):
        return cls


class Contract:
    def __new__(cls, *args, **kwargs):
        inst = super().__new__(cls)
        inst.rounds = {}
        inst.reputations = {}
        return inst


def _identity_decorator(fn):
    return fn


def _exec_prompt(prompt, response_format=None):
    PROMPTS.append(prompt)
    if not RESPONSES:
        raise RuntimeError("genlayer_stub: no scripted response left")
    item = RESPONSES.pop(0)
    if isinstance(item, Exception):
        raise item
    return item


def _render(url, mode="text"):
    if not RENDER_QUEUE:
        raise RuntimeError("genlayer_stub: no scripted render left")
    item = RENDER_QUEUE.pop(0)
    if isinstance(item, Exception):
        raise item
    return item


def _get(url):
    if not GET_QUEUE:
        raise RuntimeError("genlayer_stub: no scripted get left")
    item = GET_QUEUE.pop(0)
    if isinstance(item, Exception):
        raise item
    return types.SimpleNamespace(body=item)


def _run_nondet_unsafe(leader_fn, validator_fn):
    leader_result = leader_fn()
    verdict = validator_fn(Return(leader_result))
    if verdict is True:
        return leader_result
    raise UserError("validator rejected leader result (no consensus)")


class _Message:
    @property
    def sender_address(self):
        return SENDER[0]


public = types.SimpleNamespace(write=_identity_decorator, view=_identity_decorator)
vm = types.SimpleNamespace(
    UserError=UserError, Return=Return, run_nondet_unsafe=_run_nondet_unsafe
)
nondet = types.SimpleNamespace(
    exec_prompt=_exec_prompt,
    web=types.SimpleNamespace(render=_render, get=_get),
)
gl = types.SimpleNamespace(
    Contract=Contract, public=public, vm=vm, nondet=nondet,
    message=_Message(),
)

__all__ = ["gl", "TreeMap"]
_FORECAST_STUB = True


def install():
    existing = sys.modules.get("genlayer")
    if existing is not None and getattr(existing, "_FORECAST_STUB", False):
        return existing
    sys.modules["genlayer"] = sys.modules[__name__]
    return sys.modules[__name__]
