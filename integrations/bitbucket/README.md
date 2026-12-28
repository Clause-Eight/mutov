# Bitbucket Pipelines

1. Copy [report.py](report.py) to `ci/mutov-report.py` in your repository.
2. Copy the `mutov` step from [bitbucket-pipelines.yml](bitbucket-pipelines.yml). The step before it must
   keep the coverage and mutation reports as `artifacts`.

The pull request then has a [Code Insights](https://support.atlassian.com/bitbucket-cloud/docs/code-insights/)
report with the scores, and an annotation for each missed change. Bitbucket takes at most 1000 annotations
in one report; the script says when there are more.

No password or token is needed: Pipelines signs the requests of the script. This is for Bitbucket
Cloud, not for Bitbucket Data Center.
