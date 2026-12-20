# Versioning and releases

## Versions

axis-mundial follows [semver](https://semver.org) on its public surface: the
modules listed in `axis_mundial/__init__.py`, the client package's exports, the
HTTP and WebSocket protocol, and the data file formats. While on `0.x`, a
**minor** bump may break things. Every break gets a migration note in the
[changelog](changelog.md).

The server and client always release together with the same version.

## Using a release in a game

Pin exact versions from the registries:

=== "Server (pyproject.toml)"

    ```toml
    dependencies = ["axis-mundial==0.2.0"]
    ```

=== "Client (package.json)"

    ```json
    "dependencies": { "axis-mundial": "0.2.0" }
    ```

Upgrading is a deliberate change in the game: bump both pins together, read
the changelog, run the game's tests.

## Cutting a release

1. On `main`, bump the version in `server/pyproject.toml`,
   `server/axis_mundial/__init__.py` and `package.json` (CI checks they agree),
   and move the changelog's "Unreleased" notes under the new version.
2. On GitHub: **Releases → Draft a new release**, create tag `vX.Y.Z` on
   `main`, paste the changelog section, **Publish release**.
3. The `Publish` workflow checks that the tag matches all three versions, runs
   the tests, then publishes to PyPI and npm with trusted publishing (no
   tokens). PyPI goes live at once. npm gets a **staged** version, which
   waits until it is approved. If that version is already on npm (published
   or staged, for example by hand), the npm step skips it rather than
   failing. The docs site redeploys from `main`.
4. Approve the staged npm version with 2FA: on npmjs.com, or run
   `npm stage list axis-mundial` then `npm stage approve <id>`. Until then,
   `npm install axis-mundial@X.Y.Z` does not find it.

Staged publishing means a compromised workflow can't put a release on npm by
itself: a person with 2FA has to approve it. The trusted publisher on npmjs.com
therefore allows `npm stage publish` only, with "npm publish" left unchecked.

Agent sessions can't create tags or releases or approve npm stages, so steps
2 and 4 are always done by a person.
