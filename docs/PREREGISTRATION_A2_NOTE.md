# Note to amendment A2: late samples are read again

Written 25 December 2026 (SGT), before the new log had any record.

The first two tries of the new logger wrote no record: one endpoint refused, then the price table had a gap. On 10 February 2026
missed slots pushed 14 samples in a row 61 to 85 seconds off their grid time, more than A2 lets us carry forward.

Change: a sample more than 60 seconds off is read once more at a block moved by its own error (seconds / 12). A2's limits stay
as they are: a sample still more than 60 seconds off is dropped, and a price is carried for at most one hour. Nothing else changed.

Clarified later the same day: a sample that is still late after that is tried again on each hourly run, and stays dropped until it is on time.
At the start of the log no sample was late.
