#!/usr/bin/python3
"""Check podcast publication freshness (Nagios exit codes)."""
import argparse
import re
import sys
import signal
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

UTC = timezone.utc
ATOM = "{http://www.w3.org/2005/Atom}"
LIMIT = 16 * 1024 * 1024
VERSION = "0.2.0"


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("Invalid arguments")


def duration(value):
    match = re.fullmatch(r"(\d+)([mhd])", value)
    if not match:
        raise argparse.ArgumentTypeError("Use durations such as 30m, 12h, 1d")
    return timedelta(seconds=int(match[1]) * {"m": 60, "h": 3600, "d": 86400}[match[2]])


def publication_interval(value):
    return None if value == "none" else duration(value)


def latest_episode(data):
    root = ET.fromstring(data)
    if root.tag == "rss":
        entries = [(item.findtext("pubDate"), item.find("enclosure"))
                   for item in root.findall("./channel/item")]
        parse = parsedate_to_datetime
        attr = "url"
    elif root.tag == ATOM + "feed":
        entries = [(item.findtext(ATOM + "published"),
                    next((link for link in item.findall(ATOM + "link")
                          if link.get("rel") == "enclosure"), None))
                   for item in root.findall(ATOM + "entry")]
        parse = datetime.fromisoformat
        attr = "href"
    else:
        raise ValueError("Unsupported feed")
    episodes = []
    for stamp, enclosure in entries:
        if enclosure is None:
            continue
        if not stamp or not enclosure.get(attr):
            raise ValueError("Missing episode metadata")
        date = parse(stamp)
        if date.tzinfo is None:
            raise ValueError("Missing publication timezone")
        episodes.append((date.astimezone(UTC), enclosure.get(attr)))
    if not episodes:
        raise ValueError("No dated audio enclosures")
    return max(episodes, key=lambda episode: episode[0])


def expected_slot(now, interval, baseline, zone):
    # Wall-clock schedules; ambiguous times use first occurrence,
    # nonexistent times move forward by the DST gap.
    local = now.astimezone(zone)
    match = re.fullmatch(r"(?:(Mon|Tue|Wed|Thu|Fri|Sat|Sun) )?([01]\d|2[0-3]):([0-5]\d)", baseline)
    if not match:
        raise ValueError("Invalid baseline")
    weekday, hour, minute = match.groups()
    if weekday:
        if interval != timedelta(days=7):
            raise ValueError("Weekday baseline requires 7d")
        day = local.date() - timedelta(days=(local.weekday() - ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].index(weekday)) % 7)
    else:
        if interval not in (timedelta(hours=12), timedelta(days=1)):
            raise ValueError("Time baseline requires 12h or 1d")
        day = local.date()
    slot = datetime.combine(day, datetime.min.time()).replace(hour=int(hour), minute=int(minute))
    wall = local.replace(tzinfo=None)
    slot += ((wall - slot) // interval) * interval
    result = slot.replace(tzinfo=zone).astimezone(UTC)
    if result > now:
        result = (slot - interval).replace(tzinfo=zone).astimezone(UTC)
    return result


def publication_window(interval):
    minutes = interval // timedelta(minutes=1)
    for unit, length in (("d", 1440), ("h", 60), ("m", 1)):
        if minutes % length == 0:
            return f"{minutes // length}{unit} +10%"


def freshness(now, published, interval, baseline, zone, warning, critical):
    if published > now + timedelta(minutes=5):
        raise ValueError("Publication date is in the future")
    if interval is None:
        return 0, "off"
    grace = interval / 10
    window = publication_window(interval)
    if baseline:
        slot = expected_slot(now, interval, baseline, zone)
        # Allow early arrivals without changing the nominal wall-clock schedule.
        if published >= slot - grace:
            return 0, f"OK ({window})"
        overdue = now - slot - grace
    else:
        overdue = now - published - interval - grace
    if overdue >= critical:
        return 2, f"overdue ({window})"
    if overdue >= warning:
        return 1, f"overdue ({window})"
    return 0, f"OK ({window})"


def request(url, timeout, headers=None, method=None):
    if not url.lower().startswith(("https://", "http://")):
        raise ValueError("HTTP(S) URL required")
    return urllib.request.urlopen(urllib.request.Request(
        url, headers={"User-Agent": f"check_podcast/{VERSION}", **(headers or {})}, method=method), timeout=timeout)


def audio_signature(data):
    # ID3-tagged MP3, MPEG Layer III frame, or ISO BMFF audio container.
    if len(data) >= 10 and data[:3] == b"ID3" and data[3] in (2, 3, 4) and all(b < 128 for b in data[6:10]):
        return True
    if len(data) >= 4 and data[0] == 255 and data[1] & 0xe0 == 0xe0:
        if data[1] & 0x18 != 0x08 and data[1] & 0x06 == 0x02 and data[2] & 0xf0 not in (0, 0xf0) and data[2] & 0x0c != 0x0c:
            return True
    return (len(data) >= 16 and data[4:8] == b"ftyp"
            and int.from_bytes(data[:4], "big") >= 16
            and data[8:12] in (b"M4A ", b"M4B ", b"isom", b"iso2", b"mp41", b"mp42"))


def deadline_expired(*_):
    raise TimeoutError("total feed/audio deadline exceeded")


def print_result(status, checks, published, zone, reason=None):
    details = [f"{name}: {result}" for name, result in checks.items()]
    if published is not None:
        details.append(f"latest: {published.astimezone(zone):%Y-%m-%d %H:%M %Z}")
    if reason:
        details.append(f"Reason: {reason}")
    # Nagios treats a pipe as the start of performance data.
    print(f"{['OK', 'WARNING', 'CRITICAL'][status]} - " + ", ".join(details))


def main():
    parser = Parser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--url", required=True)
    parser.add_argument("--interval", required=True, type=publication_interval)
    parser.add_argument("--baseline")
    parser.add_argument("--warning", type=duration, default=timedelta(hours=2))
    parser.add_argument("--critical", type=duration, default=timedelta(hours=4))
    parser.add_argument("--timezone", default="Europe/Amsterdam")
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument("--check-head", action="store_true", help="Check latest enclosure with HEAD only")
    parser.add_argument("--check-audio", action="store_true")
    parser.add_argument("--check-range", action="store_true")
    try:
        args = parser.parse_args()
        if (args.interval is not None and args.interval <= timedelta(0)) or not timedelta(0) <= args.warning < args.critical or args.timeout <= 0:
            raise ValueError("Invalid thresholds")
        zone = ZoneInfo(args.timezone)
        if args.baseline:
            if args.interval is None:
                raise ValueError("Baseline requires interval")
            expected_slot(datetime.now(UTC), args.interval, args.baseline, zone)
    except (ValueError, KeyError, OverflowError, SystemExit) as exc:
        if isinstance(exc, SystemExit) and exc.code == 0:
            return 0
        print("UNKNOWN - Invalid configuration")
        return 3
    checks = {"Feed": "skipped",
              "Audio": "skipped" if args.check_audio or args.check_range else "off",
              "Freshness": "skipped" if args.interval is not None else "off"}
    if args.check_head:
        checks["HEAD"] = "skipped"
    if args.check_range:
        checks["Range"] = "skipped"
    published = None
    stage = "Feed"
    previous = signal.signal(signal.SIGALRM, deadline_expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, args.timeout)
        with request(args.url, args.timeout) as response:
            data = response.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("Feed too large")
        published, audio = latest_episode(data)
        checks["Feed"] = "OK"
        stage = "Freshness"
        status, checks["Freshness"] = freshness(datetime.now(UTC), published, args.interval,
                                                args.baseline, zone, args.warning, args.critical)
        if args.check_head and not (args.check_audio or args.check_range):
            stage = "HEAD"
            with request(audio, args.timeout, method="HEAD") as response:
                if response.status not in (200, 206) or response.headers.get_content_type() not in ("audio/mpeg", "audio/mp4", "audio/x-m4a", "audio/m4a", "audio/aac", "audio/aacp", "application/octet-stream"):
                    raise ValueError("Unexpected audio HEAD response")
            checks["HEAD"] = "OK"
        if args.check_audio or args.check_range:
            stage = "Audio"
            with request(audio, args.timeout, {"Range": "bytes=0-4095"}) as response:
                if not audio_signature(response.read(4096)):
                    raise ValueError("Unrecognized MP3/M4A audio header")
                checks["Audio"] = "OK"
                if args.check_range:
                    stage = "Range"
                    if response.status != 206 or not response.headers.get("Content-Range", "").startswith("bytes 0-"):
                        raise ValueError("Audio range unsupported")
                    checks["Range"] = "OK"
        print_result(status, checks, published, zone)
        return status
    except Exception as exc:
        # Never print exception details: URLs can contain private feed tokens.
        checks[stage] = "failed"
        print_result(2, checks, published, zone, type(exc).__name__)
        return 2
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


if __name__ == "__main__":
    sys.exit(main())
