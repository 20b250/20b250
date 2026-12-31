import argparse
import html
import json
import math
import os
from urllib.parse import quote
from urllib.request import Request, urlopen


def fetch_profile(username):
    url = f"https://api.monkeytype.com/users/{quote(username, safe='')}/profile"
    request = Request(url, headers={"User-Agent": "20b250-monkeytype-readme"})
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)

    profile = payload.get("data")
    if not isinstance(profile, dict):
        raise ValueError("Monkeytype returned a profile response without data.")

    stats = profile.get("typingStats")
    if not isinstance(stats, dict):
        raise ValueError("Monkeytype profile is missing typing statistics.")

    completed_tests = stats.get("completedTests")
    xp = profile.get("xp")
    if not isinstance(completed_tests, int) or not isinstance(xp, (int, float)):
        raise ValueError("Monkeytype profile is missing completed tests or XP.")

    personal_bests = profile.get("personalBests", {})
    time_bests = personal_bests.get("time", {}) if isinstance(personal_bests, dict) else {}
    best = None
    if isinstance(time_bests, dict):
        candidates = (
            (duration, result)
            for duration, results in time_bests.items()
            if isinstance(results, list)
            for result in results
            if isinstance(result, dict)
            and isinstance(result.get("wpm"), (int, float))
            and math.isfinite(result["wpm"])
        )
        best_result = max(candidates, key=lambda item: item[1]["wpm"], default=None)
        if best_result:
            best = dict(best_result[1], duration=best_result[0])

    return completed_tests, xp, best


def escape(value):
    return html.escape(str(value), quote=False)


def make_svg(username, completed_tests, xp, best):
    if best:
        wpm = f"{best['wpm']:.1f}".rstrip("0").rstrip(".")
        accuracy_value = best.get("acc")
        accuracy = (
            f"{accuracy_value:.1f}".rstrip("0").rstrip(".")
            if isinstance(accuracy_value, (int, float)) and math.isfinite(accuracy_value)
            else "N/A"
        )
        duration = f"{escape(best.get('duration', ''))}s " if best.get("duration") else ""
    else:
        wpm = accuracy = "N/A"
        duration = ""

    stats = [
        ("BEST WPM", wpm, duration.strip() or "personal best"),
        ("ACCURACY", f"{accuracy}%" if accuracy != "N/A" else accuracy, "personal best"),
        ("COMPLETED TESTS", f"{completed_tests:,}", "all time"),
        ("XP", f"{xp:,}", "all time"),
    ]

    cards = []
    for index, (label, value, detail) in enumerate(stats):
        x = 32 + index * 166
        cards.append(
            f'<rect x="{x}" y="94" width="150" height="112" rx="12" fill="#202127"/>'
            f'<text x="{x + 16}" y="122" fill="#a1a1aa" font-size="11" '
            f'font-weight="600" letter-spacing="1">{escape(label)}</text>'
            f'<text x="{x + 16}" y="164" fill="#f4f4f5" font-size="27" '
            f'font-weight="700">{escape(value)}</text>'
            f'<text x="{x + 16}" y="188" fill="#a1a1aa" font-size="11">'
            f'{escape(detail)}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="720" height="238" viewBox="0 0 720 238" role="img" aria-labelledby="title description">
  <title id="title">Monkeytype stats for {escape(username)}</title>
  <desc id="description">Personal best: {escape(wpm)} words per minute at {escape(accuracy)} accuracy. {completed_tests:,} completed tests and {xp:,} XP.</desc>
  <rect width="720" height="238" rx="18" fill="#17181c"/>
  <text x="32" y="48" fill="#e4e4e7" font-size="15" font-weight="700">MONKEYTYPE</text>
  <text x="32" y="72" fill="#a1a1aa" font-size="12">@{escape(username)}</text>
  {''.join(cards)}
</svg>
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    username = os.environ.get("MONKEYTYPE_USERNAME")
    if not username:
        raise ValueError("MONKEYTYPE_USERNAME must be set.")

    completed_tests, xp, best = fetch_profile(username)
    with open(args.output, "w", encoding="utf-8", newline="\n") as svg_file:
        svg_file.write(make_svg(username, completed_tests, xp, best))


if __name__ == "__main__":
    main()
