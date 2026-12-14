# Maintaining the profile

[View the profile](https://github.com/drabkb786) · [Run or inspect a refresh](https://github.com/drabkb786/drabkb786/actions/workflows/update-profile.yml)

The workflow runs at minute 17 of each hour, on changes to the generator or source data, and on manual dispatch. Scheduled jobs can be delayed. A refresh creates a commit only when the rendered files or data change.

## Repository counts

- **Public** includes the profile repository and each accessible public repository owned by the account. Projects appear once, newest first. Forks and archived repositories are included when public and accessible.
- **Private** comes from the aggregate in `data/private-count.json`. The account inventory runs separately from the public workflow. Only a count and verification date belong in that file. The repository token does not have account-wide access. If the inventory stops refreshing, the last verified aggregate stays visible.
- **Blocked** counts public listings for which GitHub explicitly reports a repository block. Rate limits and transient errors stop the run so they cannot be miscounted.
- **Total** adds the three categories. A visibility change may take two refreshes to settle.

The public workflow sends no private inventory to the runner. It never changes repository visibility. Newly public projects use GitHub metadata unless customized in `profile.json`. Removed projects lose their cards on the next successful refresh. Previous commits and cached images can retain previously public information.

## Editing the cards

Edit `profile.json` for biography, tools or project overrides. Each override stores the display name, short description, icon key and accent color. No entry is required for new projects. GitHub supplies public activity. A calendar fetch failure retains the previous calendar without interrupting the project refresh.

With Python 3.10 or newer, run the following from the repository root.

~~~sh
python3 -m unittest discover -s tests -v
python3 scripts/update_profile.py --offline
~~~

Open `preview.html` at desktop and mobile widths. To fetch current public data, omit `--offline`. Use GitHub Actions for routine updates. The workflow needs only its standard repository-scoped token with contents write access.
