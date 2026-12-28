# GitLab CI

Copy the `mutov` job from [.gitlab-ci.yml](.gitlab-ci.yml). It reads the reports of an earlier job, so
that job must keep them as `artifacts`.

The weak lines are then a [Code Quality](https://docs.gitlab.com/ci/testing/code_quality/) report. GitLab
compares it with the report of the target branch, so the job also has to run there.

| Where GitLab shows it | Tier |
|---|---|
| Merge request, "Reports" tab | Free, Premium, Ultimate |
| Pipeline, "Code Quality" tab | Premium, Ultimate |
| Merge request, "Changes" tab, beside the line | Ultimate |

All findings have the severity `minor`.
