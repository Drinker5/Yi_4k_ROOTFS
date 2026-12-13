"""Offline two-cycle model; no camera transport or mode switching is implemented.

The injected bench supplies status(request_id), reboot(intent_id),
fresh(request_id), launch(owner), and files_start(request_id).
launch selects a separate full launch for each owner, not a live USB transition. files_root()
returns a PC copy. status/fresh return correlated responses as described below.
files_start is an independent modeled observation with owner="Files", common
run number and OS generations; it is NOT provided by the real Files API.
The source and correlation of boot evidence are bench assumptions, not proof
of a physical reset. Operations must themselves be bounded and offline.

The receipt directory must be durable PC storage, private to this experiment,
and must never be deleted or replaced to retry an intent. An exclusive receipt
is written and flushed before reboot; an uncertain result is never retried.
This module deliberately does not implement resume after interruption.
"""
import json
import os
from pathlib import Path
import re
import uuid

import files_snapshot


def _number(value):
    return type(value) is int and 0 < value < 2**64


def _evidence(response, request_id):
    if not isinstance(response, dict) or response.get("request_id") != request_id:
        raise ValueError("stale or uncorrelated response")
    # A common run number reported independently by both modeled systems.
    rtos = response.get("rtos")
    linux = response.get("linux")
    if not isinstance(rtos, dict) or not isinstance(linux, dict):
        raise ValueError("missing independent evidence")
    common = rtos.get("common")
    values = (common, linux.get("common"), rtos.get("generation"), linux.get("generation"))
    if not all(_number(v) for v in values) or common != linux["common"]:
        raise ValueError("invalid or inconsistent boot evidence")
    return common, rtos["generation"], linux["generation"]


def _request(operation, status=False, intent=None, owner=None):
    request_id = uuid.uuid4().hex
    # Never supply the expected reboot intent to the new boot's reader.
    response = operation(request_id)
    evidence = _evidence(response, request_id)
    if intent is not None and response.get("intent_id") != intent:
        raise ValueError("fresh response not associated with intent")
    if owner is not None and response.get("owner") != owner:
        raise ValueError("wrong launch owner")
    if status and (response.get("owner") != "RNDIS" or response.get("app_status") != "idle"
                   or response.get("streaming_status") != "off"
                   or response.get("transfer") is not False
                   or response.get("direct_usb_dhcp") is not True):
        raise ValueError("unsafe status or RNDIS route")
    return evidence


def _receipt(directory, intent, before):
    path = Path(directory) / ("intent-" + intent.casefold() + ".json")
    with path.open("x", encoding="utf-8") as out:
        json.dump({"intent": intent, "before": before}, out)
        out.flush()
        os.fsync(out.fileno())


def run(bench, receipt_dir, intents, manifest, backup_root):
    """Run exactly two modeled cycles; failure aborts and leaves receipts intact.

    manifest is the complete original files_snapshot.scan manifest, backup_root
    is its independent PC copy. Intents must remain stable on retries. Caller
    must protect both the receipt directory and manifest against replacement.
    """
    if (not isinstance(intents, (list, tuple)) or len(intents) != 2 or any(not isinstance(i, str) or
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", i) for i in intents)
            or intents[0].casefold() == intents[1].casefold()):
        raise ValueError("two distinct stable intents required")
    intents = tuple(intents)
    if not isinstance(manifest, dict) or not manifest:
        raise ValueError("complete manifest required")
    expected = dict(manifest)
    files_snapshot.compare(expected, files_snapshot.scan(Path(backup_root)))
    seen = [set(), set(), set()]

    def remember(evidence):
        if any(value in history for history, value in zip(seen, evidence)):
            raise ValueError("repeated common number or OS generation")
        for history, value in zip(seen, evidence):
            history.add(value)

    previous = None
    for intent in intents:
        before = _request(bench.status, status=True)
        if previous is not None and before != previous:
            raise ValueError("unexpected generation between cycles")
        if previous is None:
            remember(before)
        _receipt(receipt_dir, intent, before)
        bench.reboot(intent)  # No retry, even if this raises.
        after = _request(bench.fresh, intent=intent)
        remember(after)
        if _request(bench.status, status=True) != after:
            raise ValueError("post-reboot status generation mismatch")
        bench.launch("Files")
        remember(_request(bench.files_start, owner="Files"))
        actual = Path(bench.files_root()).resolve(strict=True)
        backup = Path(backup_root).resolve(strict=True)
        if actual == backup or actual in backup.parents or backup in actual.parents:
            raise ValueError("Files copy and backup must be independent trees")
        files_snapshot.compare(expected, files_snapshot.scan(actual))
        files_snapshot.compare(expected, files_snapshot.scan(Path(backup_root)))
        bench.launch("RNDIS")
        returned = _request(bench.status, status=True)
        remember(returned)
        previous = returned
    return previous
