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
COLD_FIELDS = (
    0x8224, 0x82D8, 0x8210, 0x8228, 0x82A0, 0x826C, 0x828C, 0x8250,
    0x8278, 0x7D20, 0x7D0C, 0x7D28, 0x7C40, 0x7C24, 0x7C80, 0x7D14,
    0x7C8C, 0x7C3C, 0x7C44, 0x7D18, 0x7C30, 0x7D10, 0x7C34, 0x7C2C,
    0x7D1C, 0x8224,
)
COLD_REJECT = {i: f"a13c{off:04x}" for i, off in enumerate(COLD_FIELDS, 1)}
COLD_REJECT.update({27: "a06d4788", 28: "transition_guard"})
PHASE_2756 = {
    0x27560000: "not_recorded",
    0x2756D9F8: "before_create",
    0x2756DA00: "after_create",
    0x2756DA28: "before_config_vin",
    0x2756DA30: "after_config_vin",
    0x27562CEC: "before_liveview_start",
}


def cold_stop_source(tag):
    """Last REC stop error, assuming ordinary ABI and unchanged object identity."""
    names = {0: "UNKNOWN", 1: "missing_handle_or_object", 0x300: "inactive_pipe",
             0x400: "cleanup", 0xC0000000: "not_added",
             0xA19C9EC0: "primary_video", 0xA19CA010: "secondary_video",
             0xA19CA160: "video_slot_2"}
    if tag in names:
        return names[tag]
    if 2 <= tag <= 255:
        return "invalid_mode"
    if tag in range(0xA19C7250, 0xA19C7250 + 8 * 0xF0, 0xF0):
        return "auxiliary_input"
    return "unclassified"


def decode(log, *, single_boot=False, max_gap=None, expected_rows=None,
           rec49_outcome=False, rec49_cold=False, rec49_phase=False):
    """Return bounded modular deltas only under an explicit single-boot assumption."""
    if sum((rec49_outcome, rec49_cold, rec49_phase)) > 1:
        raise ValueError("select only one REC49 layout")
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
        if rec49_cold or rec49_phase:
            stop, start, stamp, *reserved = values
            valid = stamp in PHASE_2756 if rec49_phase else stamp == 0x27550002
            if (not valid or any(reserved)
                    or (mask not in (0, 33) and mask not in COLD_REJECT)
                    or start not in (0, 0x100, U32)):
                reason = "invalid_2756r_row" if rec49_phase else "invalid_2755r_row"
                return {"format": "UNKNOWN", "reason": reason, "offset": offset}
            rows.append({
                "tick": tick,
                "empty_check": {0: "UNKNOWN", 33: "accepted"}.get(mask, "rejected"),
                "check_word": mask,
                "rejected_at": COLD_REJECT.get(mask),
                "last_stop_error": cold_stop_source(stop),
                "stop_tag": f"{stop:08x}",
                "last_liveview_start": {0: "UNKNOWN", 0x100: "returned_zero",
                                        U32: "returned_minus_one"}[start],
            })
            if rec49_phase:
                rows[-1].update(last_phase=PHASE_2756[stamp], phase_word=f"{stamp:08x}")
            continue
        if mask >= (128 if rec49_outcome else 64) or any(
                value and not (mask & (1 << i)) for i, value in enumerate(values)):
            return {"format": "UNKNOWN", "reason": "inconsistent_mask", "offset": offset}
        rows.append({"tick": tick, "mask": mask, "raw_r0": values})

    result = {"format": "tick_rows", "rows": rows, "timing": "UNKNOWN",
              "series": "UNKNOWN"}
    if rec49_cold or rec49_phase:
        result.update(layout="rec49-phase" if rec49_phase else "rec49-cold",
                      scope="independent last values; no shared attempt ID")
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
    parser.add_argument("--layout", choices=("raw", "2753r-early", "rec49-outcome", "rec49-cold", "rec49-phase"), default="raw",
                        help="non-default layouts require independently identified fresh rows")
    args = parser.parse_args()
    try:
        with args.saved_log.open("rb") as stream:
            result = decode(stream.read(ROW_SIZE * MAX_ROWS + 1),
                            single_boot=args.single_boot, max_gap=args.max_gap,
                            expected_rows=args.expected_rows,
                            rec49_outcome=args.layout == "rec49-outcome",
                            rec49_cold=args.layout == "rec49-cold",
                            rec49_phase=args.layout == "rec49-phase")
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
