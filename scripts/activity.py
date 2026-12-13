"""Fetch only GitHub's aggregate contribution counters and render local files."""

import argparse
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import runpy
import subprocess

LOGIN = "claudiuschuster-capgemini"
ACCOUNT = "U_kgDOFavy-Q"
KINDS = {
    "commits": ("Commits", "totalCommitContributions"),
    "prs": ("Pull requests", "totalPullRequestContributions"),
    "reviews": ("Reviews", "totalPullRequestReviewContributions"),
    "issues": ("Issues", "totalIssueContributions"),
    "repositories": ("Repositories created", "totalRepositoryContributions"),
}
REACH = {
    "commits": "totalRepositoriesWithContributedCommits",
    "prs": "totalRepositoriesWithContributedPullRequests",
    "reviews": "totalRepositoriesWithContributedPullRequestReviews",
    "issues": "totalRepositoriesWithContributedIssues",
}
PROFILE = {
    "repositories": "Public repositories owned",
    "originals": "Owned public repositories excluding forks",
    "openPRs": "Open pull requests",
    "mergedPRs": "Merged pull requests",
    "closedPRs": "Pull requests closed without a merge",
    "openIssues": "Open issues",
    "closedIssues": "Closed issues",
    "starredRepositories": "Repositories starred",
    "followers": "Followers",
    "following": "Following",
}
# Keep the query independent of repository access. Do not select contribution
# nodes, repository names, email addresses, messages or organization metadata.
QUERY = """
query ProfileActivity($login: String!) {
  user(login: $login) {
    id
    login
    repositories(privacy: PUBLIC, ownerAffiliations: [OWNER]) { totalCount }
    originals: repositories(privacy: PUBLIC, ownerAffiliations: [OWNER], isFork: false) { totalCount }
    openPRs: pullRequests(states: [OPEN]) { totalCount }
    mergedPRs: pullRequests(states: [MERGED]) { totalCount }
    closedPRs: pullRequests(states: [CLOSED]) { totalCount }
    openIssues: issues(states: [OPEN]) { totalCount }
    closedIssues: issues(states: [CLOSED]) { totalCount }
    starredRepositories { totalCount }
    followers { totalCount }
    following { totalCount }
    contributionsCollection {
      contributionYears
      totalRepositoriesWithContributedCommits
      totalRepositoriesWithContributedIssues
      totalRepositoriesWithContributedPullRequests
      totalRepositoriesWithContributedPullRequestReviews
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      totalRepositoryContributions
      restrictedContributionsCount
      hasAnyRestrictedContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

YEAR_QUERY = """
query ProfileYear($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    login
    id
    contributionsCollection(from: $from, to: $to) {
      restrictedContributionsCount
      contributionCalendar { totalContributions }
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      totalRepositoryContributions
    }
  }
}
"""


def number(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid contribution counter")
    return value


def account(response):
    if response.get("errors"):
        raise ValueError("Incomplete GraphQL response")
    user = response["data"]["user"]
    login = user.get("login") if user else None
    if not isinstance(login, str) or not login.isascii() or login.lower() != LOGIN or user["id"] != ACCOUNT:
        raise ValueError("Unexpected profile")
    return user


def calendar(response):
    user = account(response)
    collection = user["contributionsCollection"]
    restricted = number(collection["restrictedContributionsCount"])
    visible = collection["hasAnyRestrictedContributions"]
    if type(visible) is not bool or visible != (restricted > 0):
        raise ValueError("Inconsistent restricted contribution counts")
    data = collection["contributionCalendar"]
    total = number(data["totalContributions"])
    days = []
    for week in data["weeks"]:
        entries = week["contributionDays"]
        if not 1 <= len(entries) <= 7:
            raise ValueError("Missing or invalid week")
        for entry in entries:
            day = date.fromisoformat(entry["date"])
            if day.isoformat() != entry["date"] or (days and day != days[-1][0] + timedelta(days=1)):
                raise ValueError("Missing, repeated or out-of-order calendar day")
            days.append((day, number(entry["contributionCount"])))
    if not 365 <= len(days) <= 378 or restricted > total or sum(n for _, n in days) != total:
        raise ValueError("Incomplete calendar or mismatched contribution totals")
    counts = {key: number(collection[field]) for key, (_, field) in KINDS.items()}
    reach = {key: number(collection[field]) for key, field in REACH.items()}
    profile = {key: number(user[key]["totalCount"]) for key in PROFILE}
    if profile["originals"] > profile["repositories"]:
        raise ValueError("Inconsistent public repository counts")
    return days, restricted, counts, reach, profile


def graphql(query, *variables):
    # gh uses the temporary repository token supplied by Actions.
    result = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "graphql",
         "-f", "query=" + query, "-F", "login=" + LOGIN, *variables],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45,
    )
    if result.returncode or len(result.stdout) > 250_000:
        raise ValueError("GitHub contribution data unavailable")
    return json.loads(result.stdout)


def read_public_counts():
    response = graphql(QUERY)
    window = calendar(response)
    years = account(response)["contributionsCollection"]["contributionYears"]
    latest = window[0][-1][0].year
    if not isinstance(years, list) or any(type(y) is not int or not 1970 <= y <= latest for y in years):
        raise ValueError("Invalid calendar years")
    history = {}
    for year in sorted(set(years) | {latest}, reverse=True):
        data = graphql(YEAR_QUERY, "-F", f"from={year}-01-01T00:00:00Z",
                       "-F", f"to={year}-12-31T23:59:59Z")
        collection = account(data)["contributionsCollection"]
        total = number(collection["contributionCalendar"]["totalContributions"])
        private = number(collection["restrictedContributionsCount"])
        if private > total:
            raise ValueError("Inconsistent annual count")
        history[year] = (total, private, *(number(collection[f]) for _, f in KINDS.values()))
    return (*window, history)


def duration(days):
    return f"{days[0][0].isoformat()} through {days[-1][0].isoformat()}"


def readable(days, restricted, work, reach, profile, history):
    total = sum(n for _, n in days)
    counts = [0] * 7
    months = Counter()
    active = Counter()
    weeks = set()
    streak = longest = 0
    for day, n in days:
        counts[day.weekday()] += n
        month = day.isoformat()[:7]
        months[month] += n
        active[month] += n > 0
        if n:
            weeks.add(day.isocalendar()[:2])
        streak = streak + 1 if n else 0
        longest = max(streak, longest)
    root = f"https://github.com/{LOGIN}"
    guide = f"{root}/{LOGIN}/blob/main/docs/activity.md"
    summary = [
        "# GitHub activity · Claudiu Schuster", "",
        f"[Profile]({root}) · [How to read the charts]({guide}) · [Calendar years](#calendar-years)", "",
        f"**Profile calendar** · {duration(days)}", "",
        "| Contributions | Active days | Peak in one day |",
        "| ---: | ---: | ---: |",
        f"| {total:,} | {sum(n > 0 for _, n in days):,} | {max(n for _, n in days):,} |", "",
    ]
    if restricted:
        summary += [
            f"GitHub includes **{restricted:,}** private and internal contributions as anonymous counts. "
            f"The remaining **{total - restricted:,}** appear as **Other** in the chart."
        ]
    else:
        summary.append("No separate private contribution count is available for this period.")
    summary += [
        "", "## Visible work", "",
        "GitHub reports each category separately. Anonymous contributions count towards the "
        "calendar total without being assigned to a category.", "",
        "| Category | Contributions | Distinct repositories |", "| --- | ---: | ---: |",
    ]
    for key, (label, _) in KINDS.items():
        breadth = f"{reach[key]:,}" if key in reach else "—"
        summary.append(f"| {label} | {work[key]:,} | {breadth} |")
    summary += [
        "", "A repository can appear in more than one category. The last row counts repositories themselves.",
        "", "## Calendar years", "",
        "Each year uses UTC dates from January through December. The current year is in progress. "
        "A dash means GitHub provides no separate private count.", "",
        "| Year | All contributions | Private and internal |", "| --- | ---: | ---: |",
    ]
    for year, (annual, private, *_) in history.items():
        shared = f"{private:,}" if private else "—"
        summary.append(f"| {year} | {annual:,} | {shared} |")
    summary += [
        "", "### Visible contributions by year", "",
        "| Year | Commits | Pull requests | Reviews | Issues | Repositories created |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for year, values in history.items():
        summary.append(f"| {year} | " + " | ".join(f"{n:,}" for n in values[2:]) + " |")
    summary += [
        "", "## Recent activity", "",
        f"Each period ends on {days[-1][0].isoformat()}. An active day has at least one contribution.", "",
        "| Period | Contributions | Active days |", "| --- | ---: | ---: |",
    ]
    for n in (7, 28, 90, 180, 365):
        window = days[-n:]
        summary.append(f"| {n} days | {sum(v for _, v in window):,} | {sum(v > 0 for _, v in window)} |")
    summary += [
        "", "Across the full profile calendar", "",
        f"- Active weeks (Monday through Sunday) — {len(weeks)}",
        f"- Longest run of consecutive active days — {longest}",
        f"- Consecutive active days through {days[-1][0].isoformat()} — {streak}",
        "", "## Monthly contributions", "",
        "The chart shows the latest twelve calendar months. This table includes every month "
        "the profile calendar touches. The first and last months may be partial.", "",
        "| Month | Contributions | Active days |", "| --- | ---: | ---: |",
    ]
    summary.extend(f"| {month} | {n:,} | {active[month]} |" for month, n in reversed(months.items()))
    summary += [
        "", "## Weekly rhythm", "",
        "Each row combines the same weekday across the full profile calendar.", "",
        "| Day | Contributions |", "| --- | ---: |",
    ]
    names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    summary.extend(f"| {name} | {count:,} |" for name, count in zip(names, counts))
    summary += [
        "", "## Account snapshot", "",
        "These counts reflect the account at refresh time, regardless of the calendar dates above.", "",
        "| Metric | Count |", "| --- | ---: |",
    ]
    summary.extend(f"| {label} | {profile[key]:,} |" for key, label in PROFILE.items())
    summary.extend(["", f"[Back to my profile]({root}) · [How to read the charts]({guide})", ""])
    return "\n".join(summary)


def write_charts(destination, days, restricted, work, reach, profile, history):
    charts = runpy.run_path(str(Path(__file__).with_name("charts.py")))
    outputs = charts["render"](days, restricted)
    outputs.update(charts["more"](days, work))
    outputs["year.svg"] = charts["yearly"](days)
    if set(outputs) != {"mix.svg", "rhythm.svg", "work.svg", "pulse.svg", "year.svg"}:
        raise ValueError("Incomplete artwork")
    outputs["README.md"] = readable(days, restricted, work, reach, profile, history)
    destination.mkdir(parents=True, exist_ok=False)
    for name, value in outputs.items():
        (destination / name).write_text(value.rstrip() + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        write_charts(args.destination, *read_public_counts())
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        raise SystemExit("Profile refresh stopped. The previous figures are unchanged.") from error
