# GitHub Actions operations

- Inspect GitHub Actions runs, job status, failure logs, and test results independently through the available GitHub API or official `gh` CLI with existing authorization.
- Check whether `gh workflow run` can dispatch the requested workflow before reporting that dispatch is unavailable. Do not request broader permissions when existing authorization suffices.
- Do not ask the owner for screenshots or logs that are accessible through GitHub APIs.
- Resume from the latest checkpoint and read only the jobs and log lines necessary for the current issue. Keep tokens, credentials, OAuth URLs, and raw sensitive CLI output out of public logs and reports.
