# Versions and Releases

**Applies to:** RF Filter Calculator 3.0.0 and later

This page says how versions are numbered, when the number changes, and how a release is
made. 3.0.0 is the first release. Versions before it were set in the code but never
released ([Earlier versions](#earlier-versions)).

## What a release is

- **A tag:** an annotated git tag `vX.Y.Z` on a commit of `main`.
- **A GitHub release** of that tag, whose notes summarize the changelog entry.
- **No uploaded files.** GitHub attaches the tagged source as zip and tar.gz archives to every
  release. A wheel would add nothing: the project is pure Python and installs from source.
- **Never PyPI.** Nothing is published to PyPI (owner decision, 2026-12-01).

People install a release from its tag. Leave out `[web]` if they don't need the web UI:

```bash
uv tool install "rf-filter-calculator[web] @ git+https://github.com/EmDecay/rf-filter-calculator@v3.0.0"
```

## Version numbers

Versions follow [Semantic Versioning](https://semver.org/): MAJOR.MINOR.PATCH. The number
protects the contract that people and programs rely on:

- the command line: commands, flags, choice values and exit status;
- the machine-readable outputs: JSON keys and enum values, CSV columns, SPICE element names,
  and the response-data fields;
- the web page's form fields, and `POST /api/design/<category>`;
- the Python API of `filter_lib.design`: `DesignRequest`, `design()`, `DesignResult`,
  `BuildConfig`, and the render and export functions.

Modules under `filter_lib.shared`, `filter_lib.bandpass` and the other packages are internal,
so changing them does not by itself change the major version. The table output is written for
people. Rewording it or adding lines is not a breaking change.

**Major** (`3.0.0` → `4.0.0`): something that worked before stops working, or now means
something else:

- **Removed or renamed:** any name in the contract;
- **New default or rule:** a default, or a rule that replaces an old one, changes what an
  existing command designs or chooses for the same inputs. In 3.0.0, tapped end coupling
  became the default and the worst-case capacitor rule replaced the nominal one;
- **Dropped Python:** a supported Python release is no longer supported.

**Minor** (`3.0.0` → `3.1.0`): something new that leaves existing commands, files and requests
working as before:

- **New interface:** a new option, preset, output, JSON key or CSV column;
- **New part data:** new parts in the packaged catalogs. A new part can become the best pick,
  because the rule picks the best part and the catalog grew. The changelog says so;
- **New Python:** a newly supported Python release.

**Patch** (`3.0.0` → `3.0.1`): fixes and speed-ups only. A fix may change a calculated value or a
chosen part. The changelog says which ones and why, and `tests/test_hf_baseline.py` lists every
such change.

The conventional commit title of each merged pull request carries its kind:

| Title | Kind |
|---|---|
| any type with `!` (`feat!:`, `fix!:`, `build!:`) | major |
| `feat:` | minor |
| `fix:` or `perf:` | patch |
| `docs:`, `test:`, `ci:`, `build:`, `refactor:`, `chore:` | no release of its own; it ships with the next one |

A release's number comes from the largest kind among the commits since the last tag.

## When the number changes

The version changes only in a release commit. Between releases:

- **The version:** `filter_lib.__version__` stays at the last release.
- **The changelog:** each change the user can see adds its entry under a `## Unreleased`
  heading at the top of [docs/project-changelog.md](project-changelog.md). The heading carries
  no version number.
- **The first change after a release** starts the `## Unreleased` heading, directly above the
  newest release's heading.
- **Entry format:** group entries under `###` headings, as the newest release does. Mark a
  breaking change **Changed (breaking):** or **Removed (breaking):**.

`tests/test_packaging.py::test_the_version_is_the_newest_release_in_the_changelog` keeps
these in step. It checks three things:

- `__version__` equals the newest dated changelog heading;
- `__version__` equals `EXPECTED_VERSION`;
- nothing but `## Unreleased` sits above that heading.

A changelog page longer than 800 lines moves its oldest release entry to the next page, as
3.0.0 and 2.x are split now, and updates the page list at the top of the changelog and in
[docs/README.md](README.md).

## When to release

A release is made when the owner asks for one. An agent never changes the version, creates a
tag, or creates a GitHub release on its own. It may suggest a release, in one line, when
`main` has a change users can see since the last tag and the work it belongs to is merged,
for example at the end of a plan.

## How to make a release

1. **Choose the number.** Start from an up-to-date `main` whose CI has passed, and list what
   the release holds:

   ```bash
   git switch main && git pull --ff-only
   git log --oneline "$(git describe --tags --abbrev=0)"..main
   ```

   Take the largest kind among those commits ([Version numbers](#version-numbers)).
2. **Prepare it** on a branch `release/X.Y.Z`:
   - **Version:** set `__version__` in `filter_lib/__init__.py`, and `EXPECTED_VERSION` in
     `tests/test_packaging.py` and `tests/wheel_smoke.py`.
   - **Main heading:** rename `## Unreleased` to `## X.Y.Z — YYYY-MM-DD — <Title>`. The date
     is the day the tag is made, and the title is a few words naming the release's theme.
   - **Continuation pages:** if the entry continues on later pages, rename their
     `(continued)` headings the same way.
   - **Opening:** the entry opens with a `### Release summary`. A major release also lists its
     breaking changes there and links to how to migrate.
   - **Version lines:** update the version in the documents' "Applies to" and "Version" lines
     (`rg -n 'Applies to|\*\*Version' README.md docs`).
   - **Version history:** update the table in [docs/project-overview-pdr.md](project-overview-pdr.md#version-history).
3. **Merge it.** Open a pull request titled `chore(release): X.Y.Z`, and squash-merge it once
   CI passes.
4. **Tag the merged commit** and push the tag:

   ```bash
   git switch main && git pull --ff-only
   git tag -a vX.Y.Z -m "X.Y.Z — <Title>"
   git push origin vX.Y.Z
   ```

5. **Create the GitHub release.** Its notes give the release summary, the breaking changes (a
   major release), the known limits, the install command, and a link to the changelog at the
   tag:

   ```bash
   gh release create vX.Y.Z --verify-tag --title "X.Y.Z — <Title>" --notes-file <notes.md>
   ```

6. **Check that the tag installs** and reports its version:

   ```bash
   uvx --from "git+https://github.com/EmDecay/rf-filter-calculator@vX.Y.Z" filter-calc --version
   ```

A pushed tag is never moved or deleted. A wrong release is put right by the next patch
release. A release's notes can be corrected with `gh release edit`.

## Earlier versions

Versions 1.0.0 to 2.3.0 were set in the code and recorded in the changelog, but never tagged
or released when they were made. Each now has an annotated tag on the commit that set it
(tagged 2026-12-01). None has a GitHub release.

| Tag | Commit | Set on | Note |
|---|---|---|---|
| `v1.0.0` | `72b8021` | 2026-01-24 | The first commit with code |
| `v2.0.0` | `2887b39` | 2026-06-12 | Set in `pyproject.toml`; `filter_lib.__version__` followed the same day (`4255c61`) |
| `v2.1.0` | `a8f1a6f` | 2026-07-19 | |
| `v2.2.0` | `175a796` | 2026-10-07 | |
| `v2.3.0` | `b6e4045` | 2026-10-08 | |
