# check_podcast

Minimal Nagios podcast freshness check. Python 3.9+ with system timezone data; no third-party dependencies.

```sh
./check_podcast.py --url 'https://example.org/feed.xml' --interval 1d --baseline 06:00 --check-range
./check_podcast.py --url 'https://example.org/feed.xml' --interval 7d --baseline 'Mon 12:00'
./check_podcast.py --url 'https://example.org/feed.xml' --interval 12h
```

RSS 2.0 and Atom feeds with dated enclosures are supported. The newest publication timestamp is used, not the feed order.

Without a baseline, the next episode is due one interval after the latest publication. With a baseline, the most recent scheduled slot must have an episode published at or after that slot. Early releases do not satisfy the next slot. Baselines support 12h and 1d with HH:MM, or 7d with a weekday (Mon through Sun) and HH:MM. Schedules follow local wall time.

Options:
- --warning: grace period before WARNING (default 2h)
- --critical: grace period before CRITICAL (default 4h)
- --timezone: IANA timezone (default Europe/Amsterdam)
- --timeout: Total feed/audio timeout in seconds (default 15)
- --check-head: check the latest enclosure with HEAD and validate HTTP status and audio content type, without downloading audio; superseded by --check-audio or --check-range
- --check-audio: read up to 4096 bytes of the latest enclosure and recognize MP3 or M4A headers (not full decoding)
- --check-range: additionally require HTTP 206 and a Content-Range starting at byte zero

Durations accept integer minutes, hours or days (30m, 12h, 7d). Exit codes: 0 OK, 1 WARNING, 2 CRITICAL, 3 UNKNOWN (invalid configuration). No performance data.

Only configure trusted feed URLs: audio checks follow enclosure URLs and HTTP redirects. Private feed URLs may contain credentials; protect Nagios configuration and remember that command-line arguments can be visible to local users. Exception details are suppressed.

Run tests with `python3 -m unittest discover -v`.

Use `--interval none` to validate the feed and optionally its latest audio without enforcing publication freshness. `--baseline` requires an interval.

## Runtime bounds

On Unix, `--timeout` is a total feed/audio budget, including redirects and response reads, not a separate budget for each request.

## License

GPL-3.0-or-later; see [LICENSE](LICENSE).

## Example Nagios status

![Anonymized Nagios status example](docs/images/nagios-status.png)

*Illustration reconstructed from a hardware or live-monitoring screenshot for privacy; unrelated checks and identifying details were removed.*

## Upstream references

- [RSS 2.0 specification](https://www.rssboard.org/rss-specification)
- [Atom Syndication Format (RFC 4287)](https://www.rfc-editor.org/rfc/rfc4287)
