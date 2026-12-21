# Engineering workflow

This repository is a pilot for a personal software engineering lab, not a live production system.

## Branches
- feature/* or fix/*: branch from develop; submit PR to develop.
- develop: integration branch; successful pushes deploy to the development environment.
- main: release branch; promote reviewed changes using a pull request from develop to main. Successful pushes deploy to production.

## CI/CD
Every supported push or PR runs unit tests and builds a Docker image. Environment jobs download that image, run the two services on an isolated Linux GitHub-hosted runner, execute an HTTP smoke test, upload logs and remove containers. The environment and deployment records are real GitHub records, but the runtime is temporary and not publicly hosted. Images are rebuilt for each workflow run, not promoted byte-for-byte across separate branch runs.

## Protection setup (repository administrator)
Under Settings > Rules > Rulesets, require pull requests and passing test/build checks for develop and main. For main also require the develop deployment to be verified before promotion as a manual checklist. Under Settings > Environments, restrict development to develop and production to main; configure a required reviewer where appropriate (a solo owner may approve their own deployment if self-review prevention is disabled). These settings are not provisioned by workflow YAML.

## Rollback
Revert the offending change through a PR to develop and then main. Verify the new deployment and smoke test. This is a simulation; no persistent server is modified.

## Reuse for future projects
Create a GitHub organization or keep repositories under the personal account and group their issues/PRs in a GitHub Project. Create a dedicated template repository or mark this repository as a template in Settings. For new Python services adapt the Dockerfile, tests, smoke test and ports; create develop from main, then configure branch/environment protections per repository. Do not copy application-specific secrets or customer data.
