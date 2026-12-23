# Changelog

## v0.2.0

- Allow a 10% publication margin without changing the nominal cadence or baseline (including DST). Warning and critical grace periods apply after the margin; this is a change to the default freshness thresholds.
- Report individual Feed, Audio, Freshness, HEAD and Range results, including disabled/skipped checks and the latest publication in the configured time zone.
- Use commas rather than Nagios's reserved performance-data separator so the complete check status remains visible.
- Expand regression tests for publication grace, baseline/DST, status formatting and privacy.

## v0.1.0

Initial public release. RSS/Atom publication freshness, schedule baselines and optional enclosure HEAD/audio/range checks. Standard library only, bounded feed and audio reads; configure trusted feeds.
