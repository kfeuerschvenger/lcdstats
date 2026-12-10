<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/header-strip-dark.svg">
    <img src="assets/brand/header-strip-light.svg" alt="lcdstats" width="100%">
  </picture>
</p>

# CI

The GitHub Actions workflow, its jobs and matrices, the ruff pin, Dependabot and the branch flow.

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#FFD23F", "primaryTextColor": "#0E1116", "primaryBorderColor": "#FF8C1A", "lineColor": "#2196F3", "fontFamily": "monospace"}}}%%
graph LR
  F["feature, fix, docs branches"] -->|"pull request, squash merge"| D[develop]
  D -->|"pull request, merge commit"| M[main]
  DB[Dependabot] -->|"pull request"| D
  D -.->|"push and pull request"| CI[ci.yml]
  M -.->|"push and pull request"| CI
  CI --> L[lint]
  CI --> K["docker x2"]
  CI --> T["test x3"]
```

## Workflow

One file, `.github/workflows/ci.yml`, named `CI`.

| Item | Value |
|---|---|
| Triggers | `push` and `pull_request` on `main` and `develop` |
| Permissions | `contents: read` |
| Runner | `ubuntu-latest` for every job |
| Actions | `actions/checkout@v7`, `actions/setup-python@v7`, `docker/setup-qemu-action@v4`, `docker/setup-buildx-action@v4`, `docker/build-push-action@v7`, `actions/upload-artifact@v7`, all referenced by tag |
| Cache | pip keyed on `pyproject.toml`, and the Docker layer cache in the GitHub Actions cache, one scope per platform |
| Not present | Concurrency groups, job timeouts, compose validation, firmware compile, deploy |

### Job `lint`

Python 3.13. Installs `.[dev]`, then runs `python -m ruff check .` and `python -m ruff format --check .`.

### Job `docker`

Name `docker (<platform>)`, `fail-fast: false`, matrix `linux/amd64` and `linux/arm64`. It builds the image without pushing it, using BuildKit. The arm64 build runs under QEMU on the amd64 runner, because arm64 is what the Raspberry Pi 5 runs. This job is what catches a broken `Dockerfile`, including the `spidev` wheel build.

### Job `test`

`fail-fast: false`. Name `test (Python <version>, Pillow <version or latest>)`.

| Python | Pillow |
|---|---|
| 3.11 | latest allowed by `pyproject.toml` (`>=12.0,<14`) |
| 3.13 | latest allowed, and this row runs `pytest --cov --cov-report=xml` and uploads `coverage.xml` as the `coverage` artifact |
| 3.11 | pinned to `12.0.0`, the oldest version the project claims to support |

Steps: `python -m pip install -e ".[dev]"`, the Pillow pin for the third row, `python -m pip list`, then the tests. Python 3.12 is not in the matrix. The job names are what branch protection matches: renaming a job or changing a matrix changes them.

## Ruff

- Pinned exactly as `ruff==0.17.6` in the `dev` extra. Bump it on purpose and in its own commit, since a newer ruff can change `ruff format` output and fail `format --check` on untouched files.
- Configuration in `pyproject.toml`: line length 110, target `py311`, rule sets `E F W I B UP SIM`, first-party packages `config`, `devices`, `providers`, `utils`, `views`. The firmware folder and `.venv` are excluded.
- Local equivalents: `python -m ruff check .`, `python -m ruff format --check .` (drop `--check` to fix), `python -m pytest`.

## Dependabot

| Ecosystem | Directory | Target branch | Schedule | Open PR limit | Commit prefix |
|---|---|---|---|---|---|
| `pip` | `/` | `develop` | weekly | 5 | `build`, development dependencies `chore` |
| `github-actions` | `/` | `develop` | weekly | 5 | `ci` |

The pip ecosystem reads `pyproject.toml` and the `requirements*.txt` files, which must stay in step. Dependabot security updates ignore `target-branch` and open against the default branch: close those and redo the bump on `develop`.

## Branch flow

- `main` is the default branch and `develop` is the integration branch.
- Work happens on a typed branch (`feature/`, `fix/`, `chore/`, `docs/`, `refactor/`, `test/`) and is opened as a pull request into `develop`. Feature pull requests are squash-merged, so each lands as one conventional commit with the PR number appended.
- Promotion from `develop` to `main` is a pull request merged with a merge commit, so `main` records each release as one merge.
- Nothing is pushed straight to either branch.

## Before pushing

1. `python -m ruff check .`
2. `python -m ruff format --check .`
3. `python -m pytest`
4. For a Dockerfile or compose change, build once locally with `docker build -t lcdstats .`. CI builds the image but does not start it.
5. For a change to `esp32_display_server/`, compile and flash it by hand in the Arduino IDE. CI has no firmware step.

---

[Back to the README](../README.md) · Previous: [TESTING.md](TESTING.md) · Next: [ROADMAP.md](ROADMAP.md)
