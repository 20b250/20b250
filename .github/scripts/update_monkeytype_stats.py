import argparse
import html
import json
import math
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen


API_URL = "https://api.monkeytype.com"
BACKGROUND = "#323437"
PANEL = "#2c2e31"
TEXT = "#d1d0c5"
SUBTLE = "#646669"
ACCENT = "#e2b714"
ACTIVITY_COLORS = ("#3b3d41", "#61500d", "#8d7310", "#b39213", ACCENT)


def escape(value):
    return html.escape(str(value), quote=False)


def read_json(url, api_key=None):
    headers = {"User-Agent": "20b250-monkeytype-readme"}
    if api_key:
        headers["Authorization"] = f"ApeKey {api_key}"
    request = Request(url, headers=headers)
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise ValueError(f"Monkeytype returned an invalid response from {url}.")
    return payload["data"]


def require_number(value, name):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError(f"Monkeytype profile is missing a valid {name}.")
    return value


def fetch_profile(username):
    url = f"{API_URL}/users/{quote(username, safe='')}/profile"
    profile = read_json(url)
    stats = profile.get("typingStats")
    bests = profile.get("personalBests")
    if not isinstance(stats, dict) or not isinstance(bests, dict):
        raise ValueError("Monkeytype profile is missing typing stats or personal bests.")

    for key in ("startedTests", "completedTests", "timeTyping"):
        require_number(stats.get(key), key)
    require_number(profile.get("addedAt"), "account creation date")
    require_number(profile.get("xp"), "XP")
    require_number(profile.get("streak"), "streak")

    for mode in ("time", "words"):
        if not isinstance(bests.get(mode), dict):
            raise ValueError(f"Monkeytype profile is missing {mode} personal bests.")
    return profile


def fetch_activity(api_key):
    activity = read_json(f"{API_URL}/users/currentTestActivity", api_key)
    tests_by_days = activity.get("testsByDays")
    last_day = activity.get("lastDay")
    if not isinstance(tests_by_days, list):
        raise ValueError("Monkeytype activity response is missing testsByDays.")
    require_number(last_day, "activity lastDay")
    for count in tests_by_days:
        if count is not None and (
            isinstance(count, bool) or not isinstance(count, int) or count < 0
        ):
            raise ValueError("Monkeytype activity contains an invalid daily test count.")
    return tests_by_days, last_day


def format_time(seconds):
    total_seconds = int(seconds)
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}"


def format_compact(number):
    if number >= 1000:
        return f"{number / 1000:.1f}k"
    return f"{number:.0f}"


def text_element(x, y, value, size, color, weight="400", anchor="start"):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-family="monospace" '
        f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}">'
        f"{escape(value)}</text>"
    )


def best_for_mode(personal_bests, mode, duration):
    results = personal_bests.get(mode, {}).get(duration, [])
    if not isinstance(results, list):
        return None
    valid_results = [
        result
        for result in results
        if isinstance(result, dict)
        and isinstance(result.get("wpm"), (int, float))
        and math.isfinite(result["wpm"])
    ]
    return max(valid_results, key=lambda result: result["wpm"], default=None)


def draw_personal_bests(profile):
    panels = []
    for mode, durations, panel_x, title in (
        ("time", ("15", "30", "60", "120"), 18, "seconds"),
        ("words", ("10", "25", "50", "100"), 654, "words"),
    ):
        panels.append(
            f'<rect x="{panel_x}" y="236" width="598" height="154" rx="12" fill="{PANEL}"/>'
        )
        for index, duration in enumerate(durations):
            center = panel_x + 75 + index * 143
            result = best_for_mode(profile["personalBests"], mode, duration)
            wpm = f"{result['wpm']:.0f}" if result else "—"
            accuracy = f"{result['acc']:.0f}%" if result and isinstance(
                result.get("acc"), (int, float)
            ) else "—"
            panels.append(
                text_element(center, 277, f"{duration} {title}", 15, SUBTLE, anchor="middle")
            )
            panels.append(
                text_element(center, 322, wpm, 43, TEXT, anchor="middle")
            )
            panels.append(
                text_element(center, 354, accuracy, 23, TEXT, anchor="middle")
            )
    return "".join(panels)


def activity_days(tests_by_days, last_day):
    final_day = datetime.fromtimestamp(last_day / 1000, timezone.utc).date()
    return {
        final_day + timedelta(days=index - len(tests_by_days) + 1): count or 0
        for index, count in enumerate(tests_by_days)
    }


def activity_level_buckets(counts):
    positive = sorted(count for count in counts if count > 0)
    if not positive:
        return (0, 0, 0)
    trim = math.floor(len(positive) * 0.1 + 0.5)
    trimmed = positive[trim : len(positive) - trim]
    average = sum(trimmed) / len(trimmed)
    return (
        math.floor(average / 2),
        math.floor(average + 0.5),
        math.floor(average * 1.5 + 0.5),
    )


def activity_color(count, buckets):
    if count == 0:
        return ACTIVITY_COLORS[0]
    for index, maximum in enumerate(buckets):
        if count <= maximum:
            return ACTIVITY_COLORS[index + 1]
    return ACTIVITY_COLORS[-1]


def draw_activity_calendar(tests_by_days, last_day):
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(weeks=52) + timedelta(days=1)
    start -= timedelta(days=start.weekday())
    daily_counts = activity_days(tests_by_days, last_day)
    number_of_days = (today - start).days + 1
    dates = [start + timedelta(days=offset) for offset in range(number_of_days)]
    counts = [daily_counts.get(day, 0) for day in dates]
    buckets = activity_level_buckets(counts)
    week_count = math.ceil(number_of_days / 7)

    cell_size = 18
    column_gap = 3.5
    row_gap = 3
    column_pitch = cell_size + column_gap
    row_pitch = cell_size + row_gap
    grid_x = 92
    grid_y = 518
    parts = []

    for day, count in zip(dates, counts):
        week = (day - start).days // 7
        x = grid_x + week * column_pitch
        y = grid_y + day.weekday() * row_pitch
        color = activity_color(count, buckets)
        label = f"{count} {'test' if count == 1 else 'tests'} on {day:%A %d %b %Y}"
        parts.append(
            f'<rect x="{x:.1f}" y="{y}" width="{cell_size}" height="{cell_size}" '
            f'rx="3" fill="{color}"><title>{escape(label)}</title></rect>'
        )

    for month_index in range(week_count * 7):
        day = start + timedelta(days=month_index)
        if day.day == 1 and day <= today:
            week = month_index // 7
            x = grid_x + week * column_pitch
            parts.append(text_element(x, 701, day.strftime("%b").lower(), 16, SUBTLE))

    for label, row in (("mon", 0), ("wed", 2), ("fri", 4)):
        parts.append(text_element(38, grid_y + row * row_pitch + 14, label, 16, SUBTLE))

    for level, color in enumerate(ACTIVITY_COLORS):
        x = 1094 + level * 22
        parts.append(
            f'<rect x="{x}" y="464" width="19" height="19" rx="3" fill="{color}"/>'
        )
    parts.append(text_element(1220, 481, "more", 18, SUBTLE))

    total_tests = sum(counts)
    return total_tests, "".join(parts)


def make_svg(profile, tests_by_days, last_day):
    username = profile["name"]
    stats = profile["typingStats"]
    xp = profile["xp"]
    streak = int(profile["streak"])
    joined = datetime.fromtimestamp(profile["addedAt"] / 1000, timezone.utc)
    level = math.floor((math.sqrt(392 * xp + 22801) - 53) / 98)
    xp_at_level = (49 * level**2 + 53 * level - 102) / 2
    current_level_xp = max(0, xp - xp_at_level)
    level_max_xp = max(1, 49 * (level - 1) + 100)
    progress = min(1, current_level_xp / level_max_xp)
    progress_width = 218 * progress
    activity_total, activity_svg = draw_activity_calendar(tests_by_days, last_day)
    streak_label = f"Current streak {streak} {'day' if streak == 1 else 'days'}"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1276" height="768" viewBox="0 0 1276 768" role="img" aria-labelledby="title description">
  <title id="title">Monkeytype profile for {escape(username)}</title>
  <desc id="description">{stats['startedTests']:,} tests started, {stats['completedTests']:,} completed, {escape(format_time(stats['timeTyping']))} typing time, and {activity_total:,} tests in the last 12 months.</desc>
  <rect width="1276" height="768" fill="{BACKGROUND}"/>

  <rect x="18" y="16" width="1233" height="181" rx="12" fill="{PANEL}"/>
  <circle cx="85" cy="85" r="47" fill="{SUBTLE}"/>
  <circle cx="85" cy="72" r="17" fill="{BACKGROUND}"/>
  <path d="M55 116c3-22 57-22 60 0-9 9-18 13-30 13s-21-4-30-13z" fill="{BACKGROUND}"/>
  {text_element(153, 75, username, 38, TEXT)}
  {text_element(153, 112, f"Joined {joined:%d %b %Y}", 15, SUBTLE)}
  {text_element(153, 132, streak_label, 15, SUBTLE)}

  {text_element(38, 176, str(level), 19, TEXT)}
  <rect x="70" y="161" width="218" height="10" rx="5" fill="#393b3e"/>
  <rect x="70" y="161" width="{progress_width:.1f}" height="10" rx="5" fill="{ACCENT}"/>
  {text_element(296, 172, f"{format_compact(current_level_xp)}/{format_compact(level_max_xp)}", 13, SUBTLE)}

  <rect x="394" y="36" width="10" height="142" rx="5" fill="#393b3e"/>
  {text_element(423, 96, "tests started", 19, SUBTLE)}
  {text_element(423, 136, f"{stats['startedTests']:,}", 36, TEXT)}
  {text_element(684, 96, "tests completed", 19, SUBTLE)}
  {text_element(684, 136, f"{stats['completedTests']:,}", 36, TEXT)}
  {text_element(944, 96, "time typing", 19, SUBTLE)}
  {text_element(944, 136, format_time(stats["timeTyping"]), 36, TEXT)}

  {draw_personal_bests(profile)}

  <rect x="18" y="429" width="1233" height="333" rx="12" fill="{PANEL}"/>
  <rect x="38" y="450" width="286" height="48" rx="8" fill="{BACKGROUND}"/>
  {text_element(50, 481, "last 12 months", 19, TEXT)}
  <path d="m297 470 6 6 6-6" fill="none" stroke="{TEXT}" stroke-width="2"/>
  {text_element(346, 481, f"{activity_total:,} tests", 19, SUBTLE)}
  {text_element(1020, 481, "less", 18, SUBTLE)}
  {activity_svg}
  {text_element(638, 740, "Note: All activity data is using UTC time.", 12, SUBTLE, anchor="middle")}
</svg>
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    username = os.environ.get("MONKEYTYPE_USERNAME")
    api_key = os.environ.get("MONKEYTYPE_APE_KEY")
    if not username:
        raise ValueError("MONKEYTYPE_USERNAME must be set.")
    if not api_key:
        raise ValueError(
            "MONKEYTYPE_APE_KEY must be configured as a GitHub Actions secret."
        )

    profile = fetch_profile(username)
    tests_by_days, last_day = fetch_activity(api_key)
    with open(args.output, "w", encoding="utf-8", newline="\n") as svg_file:
        svg_file.write(make_svg(profile, tests_by_days, last_day))


if __name__ == "__main__":
    main()
