# Behind the figures

The [profile workflow](https://github.com/claudiuschuster-capgemini/claudiuschuster-capgemini/actions/workflows/profile.yml) refreshes the charts daily at 05:41 UTC, on a push to main, or when started manually. A scheduled run can start later if the runner queue is busy.

## What the numbers mean

- **Contribution mix** compares the restricted count GitHub shares with the rest of the profile calendar. Private and internal contributions stay together. If GitHub reports no restricted count, the chart leaves the split out.
- **Weekly rhythm** combines all Mondays, all Tuesdays and so on across the displayed calendar. An active day is a day with at least one contribution.
- **Visible work** uses GitHub's separate counters for commits, pull requests, issues, reviews and created repositories. A zero describes the visible counter. No private work is assigned to a category.
- **Last 28 days** uses the most recent 28 dates of that same calendar. The final day can still be in progress.
- **Yearly view** shows the twelve calendar months ending on the last date in the profile calendar. GitHub’s annual totals use January through December in UTC.

The [text report](https://github.com/claudiuschuster-capgemini/claudiuschuster-capgemini/tree/oss-oo/profile-figures) also includes each available contribution year, repository counts per category, activity streaks, monthly totals and visible account statistics. Pull request and issue states are snapshot counts across the profile’s history.

GitHub sets the calendar boundaries. The [profile contribution rules](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference) determine what counts. The [visibility setting](https://docs.github.com/en/account-and-profile/how-tos/contribution-settings/manage-visibility-settings-for-private-contributions-and-achievements) controls anonymous contributions.

## Where the data goes

The query requests only the account identifier, calendar dates and counts. It does not read repository contents, client names, issue titles or commit messages. Rendering runs locally on the workflow runner, without a third-party statistics service. The job uses GitHub's temporary token for this repository.

The generated SVGs and text summary are public on the [figures branch](https://github.com/claudiuschuster-capgemini/claudiuschuster-capgemini/tree/oss-oo/profile-figures). Keeping automated commits off main avoids adding a profile edit to the contribution calendar on every refresh. Earlier snapshots remain in the branch history even if you later change your visibility settings.

## Maintenance

Run `python3 -IB -m unittest discover -s tests` for the offline checks. To preview, use an authenticated GitHub CLI with access to the public profile and run `python3 -IB scripts/activity.py preview` with a new output directory.

An incomplete response stops publication. The previous figures remain in place. If the dates stop advancing, check the last Actions run. To request a refresh, choose **Refresh profile figures** and **Run workflow** on main.
