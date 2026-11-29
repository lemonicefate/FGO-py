# Issue tracker: GitHub

Issues and specs live in GitHub Issues on `lemonicefate/FGO-py`. Always use `gh -R` where supported (e.g. `gh issue list -R lemonicefate/FGO-py`), or an explicit repository path for `gh api`. Never rely on the default remote for writes; upstream is not the target.

## Conventions

- Create: `gh issue create -R lemonicefate/FGO-py --title ... --body-file ...`.
- Read: `gh issue view <number> -R lemonicefate/FGO-py --json number,title,body,labels,comments`.
- List: `gh issue list -R lemonicefate/FGO-py --state open`.
- Parent: attach each ticket as a native sub-issue using `gh api --method POST repos/lemonicefate/FGO-py/issues/<parent>/sub_issues -F sub_issue_id=<child-db-id>`; use a parent reference in its body if unavailable.
- Blocking: use native GitHub issue dependencies: `gh api --method POST repos/lemonicefate/FGO-py/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`. Obtain the numeric database ID using `gh api repos/lemonicefate/FGO-py/issues/<number> --jq .id`. If unavailable, use a Blocked by section with issue references. A ticket can start when all its blockers are closed.
- Labels: `gh issue edit <number> -R lemonicefate/FGO-py --add-label ...`.
- Close: first comment with verification evidence, then close; never close a parent merely because tickets were created.
- Public tracker: never include credentials, private endpoints, local machine identifiers, or real account screenshots.

**PRs as a request surface: no.**

## Skill workflow

Publish specs and tickets as GitHub issues. For wayfinder, use a parent map issue, native child issues and dependencies where available. Claim an unassigned, unblocked ticket, verify the result, comment and close it. Keep the parent open until its acceptance criteria are satisfied.
