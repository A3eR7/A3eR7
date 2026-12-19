
"""Obsidian Repository Intelligence Engine.

Generate an SVG dashboard using public GitHub repository metadata.
"""

import json
import os
import textwrap
import urllib.request

from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape


USERNAME = "A3eR7"

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "assets" / "repositories.svg"

EXCLUDED_REPOSITORIES = {
    USERNAME.casefold(),
}

LANGUAGE_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "Shell": "#89e051",
    "PowerShell": "#012456",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Kotlin": "#A97BFF",
    "Java": "#b07219",
    "Rust": "#dea584",
    "Go": "#00ADD8",
    "C": "#555555",
    "C++": "#f34b7d",
    "C#": "#178600",
}


def github_request(url):
    """Retrieve JSON from the GitHub REST API."""

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Obsidian-Repository-Engine",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    token = os.environ.get("GITHUB_TOKEN")

    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(
        url,
        headers=headers,
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def fetch_repositories():
    """Retrieve public repositories with pagination."""

    repositories = []
    page = 1

    while True:
        url = (
            f"https://api.github.com/users/{USERNAME}/repos"
            f"?type=owner&per_page=100&page={page}"
        )

        batch = github_request(url)

        if not isinstance(batch, list):
            raise ValueError("Unexpected GitHub API response")

        repositories.extend(batch)

        if len(batch) < 100:
            break

        page += 1

    return repositories


def filter_repositories(repositories):
    """Exclude private, archived and explicitly excluded repositories."""

    filtered = []

    for repo in repositories:

        if repo.get("private") is not False:
            continue

        if repo.get("visibility") != "public":
            continue

        if repo.get("archived"):
            continue

        if repo["name"].casefold() in EXCLUDED_REPOSITORIES:
            continue

        filtered.append(repo)

    return sorted(
        filtered,
        key=lambda repo: repo.get("updated_at", ""),
        reverse=True,
    )


def safe_text(value):
    """Escape XML text and remove invalid control characters."""

    value = str(value)

    value = "".join(
        char for char in value
        if (
            char in "\t\n\r"
            or 0x20 <= ord(char) <= 0xD7FF
            or 0xE000 <= ord(char) <= 0xFFFD
            or 0x10000 <= ord(char) <= 0x10FFFF
        )
    )

    return escape(value)


def shorten(value, width):
    """Limit text length for SVG rendering."""

    return textwrap.shorten(
        str(value),
        width=width,
        placeholder="...",
    )


def format_date(value):
    """Format GitHub timestamps."""

    if not value:
        return "Unknown"

    return value[:10]


def render_card(repo, y, index):
    """Render a single repository card."""

    name = safe_text(shorten(repo["name"], 65))

    description = (
        repo.get("description")
        or "No description provided."
    )

    description = shorten(description, 100)

    description_lines = textwrap.wrap(
        description,
        width=78,
    )[:2]

    description_svg = "\n".join(
        f'<text x="24" y="{64 + i * 17}" '
        f'class="description">{safe_text(line)}</text>'
        for i, line in enumerate(description_lines)
    )

    language = repo.get("language") or "Not specified"

    language_color = LANGUAGE_COLORS.get(
        language,
        "#a78bfa",
    )

    language = safe_text(shorten(language, 25))

    stars = int(repo.get("stargazers_count", 0))
    forks = int(repo.get("forks_count", 0))

    updated = safe_text(
        format_date(repo.get("updated_at"))
    )

    return f"""
    <g transform="translate(24 {y})">

      <rect width="852" height="140" rx="8"
            fill="#15111f" stroke="#38264e"/>

      <rect x="0" y="12" width="2" height="116"
            rx="1" fill="#a855f7"/>

      <text x="24" y="22" class="index">
        REPOSITORY // {index:02d}
      </text>

      <g transform="translate(24 30)"
         fill="none" stroke="#c084fc"
         stroke-width="1.5">

        <rect width="17" height="19" rx="2"/>
        <path d="M4 0V19 M7 5H13 M7 9H13"/>

      </g>

      <text x="52" y="44" class="repository">
        {name}
      </text>

      <circle cx="831" cy="17" r="2.5"
              fill="#c084fc" filter="url(#glow)">

        <animate attributeName="opacity"
                 values="0.2;1;0.2"
                 dur="3s"
                 repeatCount="indefinite"/>

      </circle>

      {description_svg}

      <path d="M24 96H828"
            stroke="#38264e"/>

      <circle cx="30" cy="117" r="5"
              fill="{language_color}"/>

      <text x="44" y="121" class="metadata">
        {language}
      </text>

      <g transform="translate(292 109)"
         fill="none" stroke="#c084fc"
         stroke-width="1.3">

        <path d="M8 0L10 5L16 6L12 10
                 L13 16L8 13L3 16L4 10
                 L0 6L6 5Z"/>

      </g>

      <text x="316" y="121" class="metadata">
        {stars} STARS
      </text>

      <g transform="translate(432 109)"
         fill="none" stroke="#c084fc"
         stroke-width="1.3">

        <circle cx="3" cy="3" r="3"/>
        <circle cx="15" cy="3" r="3"/>
        <circle cx="9" cy="15" r="3"/>
        <path d="M3 6V8L9 12 M15 6V8L9 12"/>

      </g>

      <text x="456" y="121" class="metadata">
        {forks} FORKS
      </text>

      <text x="828" y="121"
            text-anchor="end"
            class="metadata">
        UPDATED // {updated}
      </text>

    </g>
    """


def render_svg(repositories):
    """Generate the complete repository dashboard."""

    count = len(repositories)

    card_height = 140
    card_gap = 12

    content_height = max(
        100,
        count * (card_height + card_gap) - card_gap,
    )

    height = 68 + content_height + 48

    total_stars = sum(
        int(repo.get("stargazers_count", 0))
        for repo in repositories
    )

    total_forks = sum(
        int(repo.get("forks_count", 0))
        for repo in repositories
    )

    cards = "\n".join(
        render_card(
            repo,
            68 + i * (card_height + card_gap),
            i + 1,
        )
        for i, repo in enumerate(repositories)
    )

    if not repositories:
        cards = """
        <text x="450" y="125"
              text-anchor="middle"
              class="description">
          NO ELIGIBLE PUBLIC REPOSITORIES
        </text>
        """

    return f"""<svg xmlns="http://www.w3.org/2000/svg"
     width="900" height="{height}"
     viewBox="0 0 900 {height}">

  <title>Obsidian Repository Intelligence</title>

  <desc>
    Public GitHub repository metadata for {USERNAME}.
  </desc>

  <defs>

    <linearGradient id="background" x2="1" y2="1">
      <stop offset="0%" stop-color="#0d0b14"/>
      <stop offset="100%" stop-color="#08070c"/>
    </linearGradient>

    <filter id="glow" x="-100%" y="-100%"
            width="300%" height="300%">

      <feGaussianBlur stdDeviation="2.5" result="blur"/>

      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>

    </filter>

    <style>

      .heading {{
        font-family: monospace;
        font-size: 15px;
        letter-spacing: 3px;
        fill: #c084fc;
      }}

      .subtitle {{
        font-family: monospace;
        font-size: 9px;
        letter-spacing: 2px;
        fill: #a1a1aa;
      }}

      .repository {{
        font-family: monospace;
        font-size: 18px;
        font-weight: bold;
        fill: #e9d5ff;
      }}

      .description {{
        font-family: monospace;
        font-size: 12px;
        fill: #a1a1aa;
      }}

      .metadata {{
        font-family: monospace;
        font-size: 11px;
        fill: #c4b5fd;
      }}

      .index {{
        font-family: monospace;
        font-size: 9px;
        letter-spacing: 1px;
        fill: #7954a1;
      }}

      .footer {{
        font-family: monospace;
        font-size: 9px;
        fill: #a78bfa;
      }}

    </style>

  </defs>

  <rect x="1" y="1"
        width="898" height="{height - 2}"
        rx="12"
        fill="url(#background)"
        stroke="#58358a"/>

  <text x="24" y="30" class="heading">
    {USERNAME} // REPOSITORY INTELLIGENCE
  </text>

  <text x="24" y="48" class="subtitle">
    OBSIDIAN ENGINE // PUBLIC REPOSITORY INDEX
  </text>

  <text x="876" y="30"
        text-anchor="end" class="metadata">
    {count:02d} REPOSITORIES
  </text>

  <text x="876" y="48"
        text-anchor="end" class="footer">
    {total_stars} STARS // {total_forks} FORKS
  </text>

  {cards}

  <path d="M24 {height - 32}H876"
        stroke="#38264e"/>

  <text x="24" y="{height - 14}" class="footer">
    GITHUB API // PUBLIC DATA SNAPSHOT
  </text>

  <text x="876" y="{height - 14}"
        text-anchor="end" class="footer">
    OBSIDIAN // REPOSITORY ENGINE
  </text>

</svg>
"""


def main():
    """Fetch metadata and generate the SVG asset."""

    print("[OBSIDIAN] Repository Intelligence Engine")
    print(f"[INFO] GitHub account: {USERNAME}")

    repositories = fetch_repositories()
    repositories = filter_repositories(repositories)

    print(f"[INFO] Public repositories: {len(repositories)}")

    for repo in repositories:
        print(
            f"  - {repo['name']} | "
            f"{repo.get('language') or 'Unknown'} | "
            f"Stars: {repo.get('stargazers_count', 0)} | "
            f"Forks: {repo.get('forks_count', 0)}"
        )

    svg = render_svg(repositories)

    svg = "\n".join(
        line.rstrip()
        for line in svg.splitlines()
    )

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT.write_text(
        svg + "\n",
        encoding="utf-8",
    )

    print(f"[SUCCESS] Generated: {OUTPUT}")

    print(
        "[INFO] Completed:",
        datetime.now(timezone.utc).isoformat(),
    )


if __name__ == "__main__":
    main()
