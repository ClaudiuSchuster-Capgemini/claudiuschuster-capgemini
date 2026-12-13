# Reading my GitHub activity

[Claudiu Schuster](https://github.com/claudiuschuster-capgemini) · [Activity report](https://github.com/claudiuschuster-capgemini/claudiuschuster-capgemini/blob/main/figures/README.md) · [Refresh history](https://github.com/claudiuschuster-capgemini/claudiuschuster-capgemini/actions/workflows/profile.yml)

The calendar answers **when** I contributed. GitHub can include work in private and internal repositories without revealing the projects behind it. The category counts answer a narrower question about the **kinds of work** visible to the workflow.

For example, a day with several contributions and no visible commits can be perfectly consistent. The calendar can include private activity, reviews or issues. The charts never guess which category an anonymous contribution belongs to.

## What each chart shows

| Chart | How to read it |
| --- | --- |
| **Contribution mix** | The ring shows the full calendar total. When GitHub supplies a separate private and internal count, **Other** is the remainder. A blue ring shows the total without a split. An empty calendar has a grey ring. |
| **Weekly rhythm** | Each bar adds up one weekday across the full calendar. Monday combines all Mondays, including those with no activity. |
| **Visible work** | GitHub counts commits, pull requests, issues, reviews and new repositories separately. A zero applies only to activity visible in that category. |
| **Last 28 days** | Each point represents a calendar day. The four weeks end on the latest date GitHub returned. The last day can still be in progress. |
| **Monthly contributions** | Each bar covers one of twelve calendar months, ending with the month of the latest date. The last bar grows as the month progresses. |

An **active day** has at least one contribution. Counts describe activity on this account. They cannot tell you how much time a change took or how valuable it was.

## Comparing time periods

The [activity report](https://github.com/claudiuschuster-capgemini/claudiuschuster-capgemini/blob/main/figures/README.md) gives the underlying figures in text.

- **Profile calendar.** GitHub supplies the dates. Its calendar can span more than 365 days and touch 13 months. The report lists each month it touches, including partial months.
- **Rolling totals.** The 7, 28, 90, 180 and 365-day rows all end on the same date. The windows overlap.
- **Calendar years.** A separate query covers each year from January through December in UTC. The current year shows progress to date.
- **Account snapshot.** Open, closed and merged counts describe the state of visible items at refresh time, regardless of when they were created.

GitHub explains [which contributions count](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference) and [how private activity is shared](https://docs.github.com/en/account-and-profile/how-tos/contribution-settings/manage-visibility-settings-for-private-contributions-and-achievements).

## How the figures are published

The [workflow](../.github/workflows/profile.yml) runs on request, after source changes on `main` and on a daily schedule at 05:41 UTC. A queued run can start later.

1. [Read the counts](../scripts/activity.py). The query checks the account name and ID, then reads calendar dates, contribution counts and account totals. It requests no project names, issue titles, commit messages or repository contents.
2. [Draw the charts](../scripts/charts.py). After checking for missing dates and reconciling daily counts with the calendar total, the runner builds five SVGs and the text report. No external statistics service receives the data.
3. [Publish changes](../scripts/publish.py). The job uses GitHub’s temporary repository token to commit changed files in [`figures/`](../figures/) on `main`. Updates that touch only this directory do not trigger another run. If `main` has moved, the job leaves that revision alone.

GitHub Actions now creates [refresh commits](https://github.com/claudiuschuster-capgemini/claudiuschuster-capgemini/commits/main/figures) as `github-actions[bot]`. They stay in the repository history. Earlier updates under my name may still count toward my activity. Each report reflects the data GitHub returned before that update. Changing profile visibility later does not remove previously published counts. A failed data check leaves the last successful report in place.

<details>
<summary>Testing and maintenance</summary>

Run the offline tests from the repository root with Python 3 and Git.

```sh
python3 -IB -m unittest discover -s tests
```

For a local preview, authenticate the GitHub CLI and choose a new output directory.

```sh
python3 -IB scripts/activity.py ../profile-preview
```

A local session may have access to more activity than the workflow. Keep its output private. To refresh the published report, open [Refresh profile figures](https://github.com/claudiuschuster-capgemini/claudiuschuster-capgemini/actions/workflows/profile.yml), select **Run workflow** and choose `main`.

</details>

## Reuse

The profile tools and their documentation are available under the [MIT License](../LICENSE). The [chart renderer](../scripts/charts.py) works with daily counts and needs no external chart service. The workflow and queries in this repository are specific to my account.
