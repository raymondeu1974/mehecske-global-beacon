# Test results

30 November 2026 · Windows · Python 3.14.7 · Python standard library only.

| Check | Observed result |
| --- | --- |
| `python -B -m unittest -v` | 4 tests passed |
| Reference agent replays | Both receipts byte-identical to the bundled examples and accepted individually |
| Team check with both valid receipts | Exit 0, distance 7, optimal gates A and B |
| Team check with the disputed east receipt | Exit 1, west passes, east gate B claims 6 and independently checks to 5 |
| Negative cases | Modified digest, wrong role, boolean distance and duplicate JSON key rejected |

The first local test attempt hit a Windows permission error when creating
test artifacts in the system temporary directory. The tests now use temporary
files in the extracted, writable package directory and clean them up after use.
The final suite passed there. The run above covers Windows with Python 3.14.7.

From the extracted package, use the commands in [README.md](README.md) to
repeat these checks with the same fixtures. No independent external run has
been recorded for this release.
