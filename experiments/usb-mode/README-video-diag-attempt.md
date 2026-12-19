# Offline limited attempt instrumentation

Templates are independent examples, not an installed `autoexec.ash`. Never
replace an owner's script or automatically copy these files. The `enable`
template requests ON; missing script or gate other than 1 is OFF. `disable`
does not reset records, synchronize with in-flight callbacks, or guarantee
quiescence. `export` may overwrite `c:\video-diag.bin` and can capture torn
data. It is not automatically run and is not a trusted complete snapshot.
There is no config parser or content validation for a root SD script.

Cold image state is 256 bytes at `0xa064e600`, little-endian u32 words:
gate, version=1, count (0..16), incomplete=1 always, overflow_lost, lock;
then 16 pairs of event/one-based sequence. Event 1 means START_POST_ATTEMPT;
2 means FIFO_CREATE_ATTEMPT. Neither is success or evidence of descriptor,
frame, host receipt, or cause. The producer uses one trylock attempt and does
not wait; contention is not included in overflow_lost, so incomplete remains
1 and absence of an event never proves the attempt did not occur. No reset or
session rollover is provided. Timestamp, build/session correlation, safe
startup/reboot initialization, export consistency and other stages are not
implemented. No execution on hardware is authorized by this fixture.
