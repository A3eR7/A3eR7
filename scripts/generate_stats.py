
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape

USERNAME = "A3eR7"
TOKEN = os.getenv("GITHUB_TOKEN")

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "analytics.svg"


def github_api(endpoint):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Obsidian-Analytics"
    }

    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"

    request = Request(
        f"https://api.github.com/{endpoint}",
        headers=headers
    )

    with urlopen(request, timeout=30) as response:
        return json.load(response)


def get_repositories():
    repositories = []
    page = 1

    while True:
        batch = github_api(
            f"users/{USERNAME}/repos?per_page=100&page={page}"
        )

        repositories.extend(
            repo for repo in batch
            if repo.get("private") is False
            and repo.get("visibility") == "public"
        )

        if len(batch) < 100:
            break

        page += 1

    return repositories


def render_svg(metrics):
    cards = []

    for index, (label, value) in enumerate(metrics):
        x = 24 + index * 216

        cards.append(f"""
        <rect x="{x}" y="78" width="204" height="100"
              rx="8" fill="#14101e" stroke="#38234f"/>

        <text x="{x + 16}" y="103"
              fill="#a78bfa" font-size="12">
            {escape(label)}
        </text>

        <text x="{x + 16}" y="150"
              fill="url(#metal)" font-size="36"
              font-weight="bold">
            {value}
        </text>
        """)

    return f"""<svg xmlns="http://www.w3.org/2000/svg"
        width="900" height="240" viewBox="0 0 900 240">

        <defs>
            <linearGradient id="metal">
                <stop offset="0%" stop-color="#f4f4f5"/>
                <stop offset="100%" stop-color="#a855f7"/>
            </linearGradient>
        </defs>

        <rect x="1" y="1" width="898" height="238"
              rx="12" fill="#09090e" stroke="#63349b"/>

        <g font-family="monospace">
            <text x="24" y="32" fill="#c084fc"
                  font-size="16" letter-spacing="3">
                A3eR7 // GITHUB ANALYTICS
            </text>

            <text x="24" y="53" fill="#a1a1aa"
                  font-size="10" letter-spacing="2">
                OBSIDIAN ENGINE // PUBLIC METRICS
            </text>

            {"".join(cards)}

            <path d="M24 198H876" stroke="#38234f"/>

            <text x="24" y="220"
                  fill="#a78bfa" font-size="10">
                DATA SOURCE: GITHUB API
            </text>

            <circle cx="866" cy="216" r="4" fill="#c084fc">
                <animate attributeName="opacity"
                         values="1;0.2;1"
                         dur="3s"
                         repeatCount="indefinite"/>
            </circle>
        </g>
    </svg>"""


def main():
    profile = github_api(f"users/{USERNAME}")
    repositories = get_repositories()

    metrics = [
        ("REPOSITORIES", profile["public_repos"]),
        ("STARS", sum(r["stargazers_count"] for r in repositories)),
        ("FOLLOWERS", profile["followers"]),
        ("FORKS", sum(r["forks_count"] for r in repositories))
    ]

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    svg = render_svg(metrics)
    svg = "\n".join(line.rstrip() for line in svg.splitlines())
    OUTPUT.write_text(svg + "\n", encoding="utf-8")

    print(f"[OK] Generated: {OUTPUT.name}")

    for label, value in metrics:
        print(f"  {label}: {value}")


if __name__ == "__main__":
    main()
