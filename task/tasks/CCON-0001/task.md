## Objective

Preserve the pinned Docker-backed AWS CLI toolchain while making the installed
`aws` wrapper work immediately after `dx aws login`, without shell startup
exports or manually configured `DXAWS_DIR` or `AWS_SHARED_CREDENTIALS_FILE`.

## Context

`wrappers/aws` is the source of `~/bin/aws`, installed by `make install`.
It still defaults to `$HOME/.dxaws` and rewrites only pre-existing
`AWS_SHARED_CREDENTIALS_FILE` / `AWS_CONFIG_FILE` values. Current DX AWS writes
shared credentials to `$HOME/.dx/plugins/aws/aws_config/credentials` by default
(including a `default` profile for the selected session). HOME-0002 removed
the old shell exports. Consequently raw `aws` and `dx plugin list` (which
invokes native `aws` on PATH) cannot locate credentials in the container,
while `dx aws s3 ls` succeeds: the DX AWS forwarding adapter supplies a
command-scoped `DXAWS_DIR` and `AWS_SHARED_CREDENTIALS_FILE` to a temporary
snapshot, not the persistent directory. The CDK wrapper has the identical
credential mount logic. See `README.md`, `ARCHITECTURE.md`, and the shared
knowledge topics `global/development-tooling/aws` and
`global/development-tooling/task/agent`.

## Requirements

- Default to the current DX shared credential layout when no explicit
  overrides are supplied; mount the needed credential material read-only and
  set `AWS_SHARED_CREDENTIALS_FILE` in the container to the mapped file path.
  Do not mount the entire DX plugin state or SSO token cache. Do not assume a
  fixed account, profile alias, or region; let the default profile and existing
  explicit AWS profile/region options be selected normally.
- Preserve supported explicit `DXAWS_DIR` and credential/config-file overrides,
  including the DX AWS adapter's temporary per-command snapshot where the
  credential file can be nested within the supplied directory. Explicit
  overrides must take precedence; do not silently use the persistent session
  instead of a requested snapshot or another account. Keep legacy layouts
  usable through deliberate explicit configuration, not automatic stale
  credential fallback. Translate host file paths correctly and avoid silently
  forwarding inaccessible paths or creating missing credential directories.
- Preserve the pinned image, working-directory binding, caller UID/GID,
  argument forwarding, non-TTY captured output, pager suppression, exit status,
  and existing profile/region behavior. Commands that need no credentials,
  such as `aws --version`, must still work without configured DX credentials;
  distinguish missing credentials from commands requiring them and do not
  initiate login, expose secrets, or modify DX-managed credential files.
- Apply the same credential-path contract to `wrappers/cdk` where its existing
  identical logic is affected; consolidate only as needed and ensure
  `make install` installs every required wrapper/support file on macOS and Linux.
- Document the new no-export default, explicit compatibility overrides,
  installation/update workflow, and human recovery (`dx aws login` when the
  session is missing or expired). Do not introduce a requirement to change
  Home configuration, rebuild the AWS CLI image, or install a native CLI.

## Acceptance and verification

- With a fixture HOME containing the current DX credentials file and no AWS
  credential-path or DXAWS_DIR environment overrides, the installed wrapper
  passes a read-only mount and the correct container credential path to Docker.
- With a fixture command-specific snapshot and explicit overrides, the wrapper
  uses that snapshot (including nested credential paths), preserves requested
  profile/region/config and never substitutes persistent credentials. Cover
  explicit legacy configuration and no-credentials/version invocation.
- Use a fake Docker executable and synthetic credential fixtures for fast,
  deterministic automated checks; verify meaningful Docker arguments, TTY
  behavior and exit-status propagation, with focused coverage of the shared
  AWS/CDK credential contract. Exercise `make install` into an isolated home;
  run shell syntax checks and relevant repository checks. No real secrets or
  AWS calls are required for automated verification.
- Supply a simple operator smoke-test sequence on itty: reinstall the wrappers,
  unset the old path overrides, run `dx aws login` explicitly as the human,
  then `aws sts get-caller-identity`, `dx plugin list`, and a read-only
  `dx aws sts get-caller-identity` to verify the existing forwarding path.
  Do not initiate interactive authentication or require live AWS access from
  the implementing agent. Record which checks actually ran.

## Out of scope

AWS authentication/provider redesign, dx-cli or dx-aws changes, home shell
changes, registry migration, image/tool version changes, and unrelated wrapper
redesign. Retain the current container-based architectural approach.
