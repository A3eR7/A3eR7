
"""Obsidian Snake Engine.

Generate an animated contribution matrix using the anonymous
public GitHub contribution calendar.
"""

import re
import xml.etree.ElementTree as ET

from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen


USERNAME = "A3eR7"

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "snake.svg"

MAX_RESPONSE_SIZE = 2_000_000

PALETTE = [
    "#18121f",
    "#38234f",
    "#63349b",
    "#8954c2",
    "#c084fc",
]


class ContributionParser(HTMLParser):
    """Extract activity levels from the public calendar."""

    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        if tag != "td":
            return

        attributes = dict(attrs)

        raw_date = attributes.get("data-date")
        raw_level = attributes.get("data-level")

        if raw_date is None or raw_level is None:
            return

        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            raise ValueError("Invalid contribution date")

        if raw_level not in {"0", "1", "2", "3", "4"}:
            raise ValueError("Invalid contribution level")

        day = date.fromisoformat(raw_date)
        level = int(raw_level)

        if day in self.days and self.days[day] != level:
            raise ValueError("Conflicting contribution data")

        self.days[day] = level


def get_calendar():
    """Retrieve the anonymous public contribution calendar."""

    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", USERNAME):
        raise ValueError("Invalid GitHub username")

    url = (
        f"https://github.com/users/"
        f"{USERNAME}/contributions"
    )

    request = Request(
        url,
        headers={
            "User-Agent": "Obsidian-Public-Snake",
            "Accept": "text/html",
        },
    )

    with urlopen(request, timeout=30) as response:
        if response.geturl() != url:
            raise RuntimeError("Unexpected calendar redirect")

        html = response.read(MAX_RESPONSE_SIZE + 1)

    if len(html) > MAX_RESPONSE_SIZE:
        raise ValueError("Unexpected response size")

    parser = ContributionParser()
    parser.feed(html.decode("utf-8"))
    parser.close()

    if not 350 <= len(parser.days) <= 371:
        raise RuntimeError(
            "Unexpected public calendar format"
        )

    ordered_days = sorted(parser.days.items())

    for index in range(1, len(ordered_days)):
        previous_day = ordered_days[index - 1][0]
        current_day = ordered_days[index][0]

        if current_day - previous_day != timedelta(days=1):
            raise ValueError("Calendar contains missing days")

    weeks = []
    previous_week = None

    for day, level in ordered_days:

        weekday = (day.weekday() + 1) % 7
        week = day.toordinal() - weekday

        if week != previous_week:
            weeks.append({
                "contributionDays": []
            })

            previous_week = week

        weeks[-1]["contributionDays"].append({
            "date": day.isoformat(),
            "contributionLevel": level,
            "weekday": weekday,
        })

    active_days = sum(
        level > 0
        for level in parser.days.values()
    )

    return {
        "activeDays": active_days,
        "weeks": weeks,
    }


def render_svg(calendar):
    """Render the animated Obsidian contribution matrix."""

    cells = []
    route = []

    weeks = calendar["weeks"]
    active_days = calendar["activeDays"]

    step = 15
    cell_size = 12

    width = max(
        900,
        48 + len(weeks) * step,
    )

    for column, week in enumerate(weeks):

        days = week["contributionDays"]

        for day in days:

            row = day["weekday"]

            x = 24 + column * step
            y = 65 + row * step

            level = day["contributionLevel"]
            color = PALETTE[level]

            cells.append(
                f'<rect x="{x}" y="{y}" '
                f'width="{cell_size}" '
                f'height="{cell_size}" '
                f'rx="2" fill="{color}">'
                f'<title>{day["date"]}: '
                f'Activity level: {level}/4'
                '</title>'
                '</rect>'
            )

        ordered = sorted(
            days,
            key=lambda day: day["weekday"],
            reverse=bool(column % 2),
        )

        for day in ordered:

            route.append((
                30 + column * step,
                71 + day["weekday"] * step,
            ))

    if not route:
        raise RuntimeError("Empty animation route")

    path = "M " + " L ".join(
        f"{x},{y}"
        for x, y in route
    )

    snake = []

    for index in range(10):

        opacity = max(
            0.15,
            1 - index * 0.085,
        )

        radius = max(
            2,
            5 - index * 0.25,
        )

        snake.append(f"""
        <circle r="{radius:.2f}"
                fill="#d8b4fe"
                opacity="{opacity:.3f}">

            <animateMotion
                dur="45s"
                begin="-{(10-index)*0.12:.2f}s"
                repeatCount="indefinite"
                path="{path}"/>

        </circle>
        """)

    svg = f"""
    <svg xmlns="http://www.w3.org/2000/svg"
         width="{width}" height="230"
         viewBox="0 0 {width} 230">

        <title>Obsidian Contribution Matrix</title>

        <desc>
            Animated visualization of activity levels
            from the public GitHub contribution calendar.
        </desc>

        <defs>

            <filter id="glow">

                <feGaussianBlur
                    stdDeviation="2"
                    result="blur"/>

                <feMerge>
                    <feMergeNode in="blur"/>
                    <feMergeNode in="SourceGraphic"/>
                </feMerge>

            </filter>

        </defs>

        <!-- MAIN PANEL -->

        <rect x="1" y="1"
              width="{width-2}"
              height="228"
              rx="12"
              fill="#09090e"
              stroke="#63349b"/>

        <g font-family="monospace">

            <!-- HEADER -->

            <text x="24" y="30"
                  fill="#c084fc"
                  font-size="16"
                  letter-spacing="3">
                {USERNAME} // CONTRIBUTION MATRIX
            </text>

            <text x="24" y="48"
                  fill="#a1a1aa"
                  font-size="10"
                  letter-spacing="2">
                OBSIDIAN SNAKE ENGINE
            </text>

            <!-- CONTRIBUTION CELLS -->

            {"".join(cells)}

            <!-- ANIMATED SNAKE -->

            <g filter="url(#glow)">
                {"".join(snake)}
            </g>

            <!-- FOOTER DIVIDER -->

            <path d="M24 188H{width-24}"
                  stroke="#38234f"/>

            <!-- PUBLIC ACTIVITY METRICS -->

            <text x="24" y="211"
                  fill="#a78bfa"
                  font-size="11">
                PUBLIC ACTIVE DAYS: {active_days}
            </text>

            <text x="{width-24}" y="211"
                  text-anchor="end"
                  fill="#a78bfa"
                  font-size="10">
                GITHUB // PUBLIC DATA SNAPSHOT
            </text>

        </g>

    </svg>
    """

    return "\n".join(
        line.rstrip()
        for line in svg.strip().splitlines()
    ) + "\n"


def main():
    """Generate and validate the public SVG asset."""

    print("[OBSIDIAN] Public Snake Engine")
    print(f"[INFO] GitHub account: {USERNAME}")
    print("[INFO] Authentication: None")
    print("[INFO] Source: Public contribution calendar")

    calendar = get_calendar()

    svg = render_svg(calendar)

    # Validate XML before replacing the existing asset.
    ET.fromstring(svg)

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Write to a temporary file before replacing the SVG.
    temporary = OUTPUT.with_suffix(".svg.tmp")

    try:
        temporary.write_text(
            svg,
            encoding="utf-8",
        )

        temporary.replace(OUTPUT)

    finally:
        if temporary.exists():
            temporary.unlink()

    print("[VALID] SVG XML structure")
    print(f"[SUCCESS] Generated: {OUTPUT.name}")

    print(
        f"[INFO] Public active days: "
        f"{calendar['activeDays']}"
    )

    print(
        f"[INFO] Calendar weeks: "
        f"{len(calendar['weeks'])}"
    )


if __name__ == "__main__":
    main()
