"""Generate both dashboards from the same public GitHub snapshot."""

if __package__:
    from . import generate_repositories, generate_stats
    from .github_api import APIUnavailable, fetch_profile, fetch_repositories
    from .svg_assets import validate_svg
else:
    import generate_repositories
    import generate_stats
    from github_api import APIUnavailable, fetch_profile, fetch_repositories
    from svg_assets import validate_svg


def main():
    try:
        profile = fetch_profile()
        repositories = fetch_repositories()
        if len(repositories) != profile["public_repos"]:
            raise APIUnavailable("Incomplete or inconsistent repository snapshot")
    except APIUnavailable as error:
        # Let the independent contribution calendar run only with valid fallbacks.
        for path in (generate_stats.OUTPUT, generate_repositories.OUTPUT):
            validate_svg(path)
        print(f"::warning::{error}. Keeping both previous dashboards.")
        return

    generate_stats.generate(profile, repositories)
    generate_repositories.generate(repositories)


if __name__ == "__main__":
    main()
