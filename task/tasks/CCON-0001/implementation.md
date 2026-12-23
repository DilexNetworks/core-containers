# CCON-0001 implementation

The installed AWS and CDK wrappers now mount the DX session's
`~/.dx/plugins/aws/aws_config/credentials` file read-only and set the
container credential path. An explicit credential file takes precedence over
`DXAWS_DIR/credentials`, including when DX supplies a nested snapshot. An
explicit config can supply its own credentials or accompany either credential
override. Missing explicit files produce a local error. When the default
session file is absent, the requested tool handles the command.

`make install` installs the shared file-mount helper beside the wrappers.

## Verification

- `make test-wrappers` passed all six tests on macOS arm64 and Alpine Linux
  arm64. Each used an isolated installation and fake Docker. The tests covered
  file selection and read-only mounts, legacy and invalid overrides, CLI
  arguments, profile and region forwarding, UID/GID, working directory, pinned
  images, AWS pager and TTY flags, captured output, and exit status.
- The Linux suite ran in the cached pinned AWS CLI image with networking
  disabled. The initial local Python image lacked Make.
- With the installed wrapper and real Docker, `aws --version` returned
  `aws-cli/2.34.63` without a session. `aws configure list-profiles` read
  the expected synthetic profiles from the default DX file. A second call
  with a nested snapshot and separate config returned only their profiles
  while the default file was still present.
- `bash -n` passed on the source and installed wrappers and helper.
  `shellcheck -x wrappers/aws wrappers/cdk wrappers/aws-files.bash` and
  `git diff --check` passed. Isolated install, reinstall, and uninstall passed.

## Human verification

The [itty smoke test](../../../README.md#operator-smoke-test-on-itty) remains
for the operator. It exercises human login, raw STS identity, plugin listing,
and forwarded STS identity. Local verification used synthetic fixtures and
made no AWS service calls.
