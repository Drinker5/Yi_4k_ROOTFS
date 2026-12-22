"""Decode a saved diagnostic tick log, without accessing the camera."""

import argparse
import json
import re
from pathlib import Path

ROW = re.compile(rb"[0-9a-fA-F]{8}( [0-9a-fA-F]{8}){7}\n")
ROW_SIZE = 72
MAX_ROWS = 1024
U32 = (1 << 32) - 1
EARLY_2753 = (
    "create", "registration", "lower_start", "queue_sender_return",
    "app_event_received", "rec_0x49_entered",
)
REC49_OUTCOMES = (
    "sticky_guard_reject", "snapshot_guard_reject", "retry_selected",
    "prelock_call_error", "localbusy_reject", "acquired_return",
)


def decode(log, *, single_boot=False, max_gap=None, expected_rows=None,
           rec49_outcome=False):
    """Return bounded modular deltas only under an explicit single-boot assumption."""
    if max_gap is not None and not 0 < max_gap <= U32 >> 1:
        raise ValueError("max_gap must be in 1..2147483647")
    if expected_rows is not None and not 1 <= expected_rows <= MAX_ROWS:
        raise ValueError(f"expected_rows must be in 1..{MAX_ROWS}")
    if len(log) > ROW_SIZE * MAX_ROWS:
        return {"format": "UNKNOWN", "reason": "log_over_limit"}
    if not log or len(log) % ROW_SIZE:
        return {"format": "UNKNOWN", "reason": "empty_or_partial_row"}

    rows = []
    for offset in range(0, len(log), ROW_SIZE):
        row = log[offset:offset + ROW_SIZE]
        if not ROW.fullmatch(row):
            return {"format": "UNKNOWN", "reason": "invalid_row", "offset": offset}
        tick, mask, *values = (int(field, 16) for field in row.split())
        if mask >= (128 if rec49_outcome else 64) or any(
                value and not (mask & (1 << i)) for i, value in enumerate(values)):
            return {"format": "UNKNOWN", "reason": "inconsistent_mask", "offset": offset}
        rows.append({"tick": tick, "mask": mask, "raw_r0": values})

    result = {"format": "tick_rows", "rows": rows, "timing": "UNKNOWN",
              "series": "UNKNOWN"}
    if expected_rows is not None:
        if len(rows) != expected_rows:
            return {**result, "reason": "unexpected_row_count", "expected_rows": expected_rows}
        result["series"] = "count_matches"
    if not single_boot or max_gap is None:
        return result
    deltas = [(b["tick"] - a["tick"]) & U32 for a, b in zip(rows, rows[1:])]
    if any(delta > max_gap for delta in deltas):
        return {**result, "reason": "gap_exceeds_bound"}
    if deltas:
        offsets = [0]
        for delta in deltas:
            offsets.append(offsets[-1] + delta)
        result.update(
            timing="conditional",
            delta_ticks=deltas,
            ticks_since_first_row=offsets,
            assumption="one boot and no counter reset; wrap and reset cannot always be distinguished",
        )
    return result


def annotate_early_2753(result):
    """Label explicitly selected 2753r rows; the wire format has no build ID."""
    if result["format"] != "tick_rows":
        return result
    rows = []
    for row in result["rows"]:
        observations = {}
        for i, name in enumerate(EARLY_2753):
            if not row["mask"] & (1 << i):
                observations[name] = {"observed": "UNKNOWN"}
                continue
            observations[name] = {"observed": True}
            if i < 4:
                observations[name]["raw_r0"] = row["raw_r0"][i]
        rows.append({**row, "observations": observations})
    return {**result, "rows": rows, "layout": "2753r-early (caller asserted)"}


def annotate_rec49_outcome(result):
    """Interpret one fresh boot of the isolated REC49 profile, never legacy U."""
    if result["format"] != "tick_rows":
        return result
    latched = None
    dropped = False
    rows = []
    for row in result["rows"]:
        bits = row["mask"] & 0x3f
        loss = bool(row["mask"] & 0x40)
        if bits.bit_count() > 1 or (dropped and not loss):
            return {"format": "UNKNOWN", "reason": "inconsistent_rec49_latch"}
        i = bits.bit_length() - 1
        value = row["raw_r0"][i] if bits else None
        current = (i, value) if bits else None
        if ((latched is not None and current != latched)
                or (i == 0 and value == 0)
                or (i == 1 and value != 0)
                or (i == 2 and not 1 <= value <= 255)
                or (i == 3 and value == 0)
                or (i == 4 and value not in (1, 2))):
            return {"format": "UNKNOWN", "reason": "inconsistent_rec49_latch"}
        latched, dropped = current, loss
        observation = {"observed": "UNKNOWN"}
        if bits:
            observation = {"observed": True, "outcome": REC49_OUTCOMES[i]}
            if i == 4:
                observation["cause"] = {1: "lock_nonzero", 2: "strex_failed"}[value]
            elif i != 1:
                observation["raw_value"] = value
        rows.append({**row, "first_recorded": observation,
                     "observer_drop_latch": "set" if loss else "not_observed_set"})
    return {**result, "rows": rows, "layout": "rec49-outcome (caller asserted)",
            "scope": "first recorded selected outcome, not necessarily first execution"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("saved_log", type=Path, help="copy of fresh rows only")
    parser.add_argument("--single-boot", action="store_true")
    parser.add_argument("--max-gap", type=int, help="independently justified bound in ticks")
    parser.add_argument("--expected-rows", type=int, help="length of the planned finite series")
    parser.add_argument("--layout", choices=("raw", "2753r-early", "rec49-outcome"), default="raw",
                        help="non-default layouts require independently identified fresh rows")
    args = parser.parse_args()
    try:
        with args.saved_log.open("rb") as stream:
            result = decode(stream.read(ROW_SIZE * MAX_ROWS + 1),
                            single_boot=args.single_boot, max_gap=args.max_gap,
                            expected_rows=args.expected_rows,
                            rec49_outcome=args.layout == "rec49-outcome")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    if args.layout == "2753r-early":
        result = annotate_early_2753(result)
    if args.layout == "rec49-outcome":
        result = annotate_rec49_outcome(result)
    print(json.dumps(result, indent=2))
    return 0 if (result["format"] == "tick_rows" and
                 result.get("reason") != "unexpected_row_count") else 2


if __name__ == "__main__":
    raise SystemExit(main())
