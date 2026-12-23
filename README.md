# core-containers

![GHCR](https://img.shields.io/github/v/release/DilexNetworks/core-containers?label=GHCR&logo=github)
![Docker Hub](https://img.shields.io/docker/v/wyllie/hugo?label=docker%20hub&logo=docker)


This repository contains the **authoritative container images and tooling** used across Dilex projects for:

- Hugo site builds (docs + websites)
- Deploying static sites to AWS (S3 / CloudFront)
- AWS CLI–based operational tooling
- AWS CDK infrastructure deployments
- (Optionally) LaTeX document builds

The goal of this repo is to provide a **single source of truth** for build and deploy toolchains so that:

- CI and local development use the *same* binaries
- Tool versions are explicit, pinned, and reproducible
- Local machines do not require global installs of Hugo, AWS CLI, CDK, etc.

---

## Images published from this repository

All images are published to **multiple container registries**:

### Docker Hub (primary, personal namespace)

    wyllie/<image>

This remains the default and stable namespace, using a personal Docker Hub account (free tier).

### GitHub Container Registry (GHCR)

    ghcr.io/dilexnetworks/<image>

GHCR images are published directly from GitHub Actions using the native `GITHUB_TOKEN`,
and provide an organization-owned namespace tightly integrated with GitHub.

NOTE: Image tags are kept identical across registries. Additional registries (e.g. AWS ECR)
may be added in the future without breaking existing tags.

### Which registry should I use?

- **Docker Hub (`wyllie/*`)** — recommended for general use, local development, and maximum compatibility.
- **GHCR (`ghcr.io/dilexnetworks/*`)** — recommended for GitHub-native workflows, CI usage, and organization-owned pulls.

Both registries publish identical images and tags.

### Example pulls

Docker Hub:

```bash
docker pull wyllie/hugo:main
```

GHCR:

```bash
docker pull ghcr.io/dilexnetworks/hugo:main
```

---

### `wyllie/ci-base`
Minimal base image shared by all other images.

Includes:
- Alpine Linux (pinned)
- `bash`
- `ca-certificates`
- `git`
- `tar` (full tar, not BusyBox)

This image centralizes the Alpine version so upgrading Alpine happens **in one place**.

---

### `wyllie/hugo`
Hugo build image for documentation sites and static websites.

Includes:
- Hugo **Extended** (installed from upstream release binaries)
- Dart Sass (standalone CLI, no Node dependency)
- `gcompat`, `libstdc++`, `libgcc` to support upstream binaries on Alpine

Notes:
- Hugo is installed from upstream releases (not Alpine packages)
- Multi-arch safe (`linux/amd64`, `linux/arm64`)

---

### `wyllie/aws-cli`
Pinned AWS CLI tooling image.

Includes:
- AWS CLI v2 (pinned)
- Inherits base tooling from `wyllie/ci-base`

Used for:
- Standalone AWS CLI usage (local + CI)
- Deploying Hugo-built sites to S3 / CloudFront
- Shared AWS tooling layer for other images (e.g. `cdk`)

This image is the **single source of truth** for the AWS CLI version across all containers.

---

### `wyllie/cdk`
AWS CDK deployment image.

Includes:
- Node.js + npm
- AWS CDK (pinned)
- Inherits AWS CLI from `wyllie/aws-cli`

Used for:
- `cdk synth`
- `cdk deploy`

---

### `wyllie/latex` (manual build only)
LaTeX build image (currently built manually on demand).

Includes:
- TeX Live
- Custom Beamer theme

This image is **not** built automatically due to long build times. It can be built manually via GitHub Actions.

---

## GitHub Actions

This repository includes a GitHub Actions workflow that:

- Builds all primary images (`ci-base`, `hugo`, `aws-cli`, then `cdk`)
- Publishes multi-arch images (`amd64`, `arm64`) to Docker Hub
- Uses strict build ordering to respect image dependencies

### Triggers

- **Push to `main`** → build & push images
- **Pull requests** → build only (no push)
- **Manual dispatch** → optional LaTeX build

LaTeX is excluded from the default pipeline and can be built manually using a workflow input.

---

## Local development (no waiting on CI)

A `Makefile` is provided for fast local testing of Docker images.

### Local builds (single-arch, fast)

```bash
make build-ci-base
make build-hugo
make build-aws
make build-cdk
make build-all
```

Images are tagged locally as `:local` and never pushed.

### Local multi-arch builds (closer to CI)

```bash
make buildx-hugo
make buildx-aws
```

---

## Smoke tests

Quick sanity checks for locally built images:

```bash
make smoke-hugo
make smoke-aws
make smoke-cdk
```

---

## Docker-backed CLI wrappers

This repo can install lightweight wrappers into `~/bin` so you can **use Docker instead of local installs**.

After installation:

```bash
hugo version
aws --version
cdk version
```

All commands run inside Docker using pinned images.

### Install or update wrappers

Run this from the checkout after a wrapper update. It installs the wrappers and
their shared support file into `~/bin` on macOS and Linux.

```bash
make install
```

### AWS and CDK credentials

With `~/bin` on PATH, run `dx aws login` as the human operator. Plain
`aws`, `cdk`, and tools such as `dx plugin list` can then use the selected
session without shell exports. The wrappers mount
`~/.dx/plugins/aws/aws_config/credentials` read-only and set
`AWS_SHARED_CREDENTIALS_FILE` to its container path. The file's `default`
profile applies unless you select a profile. The wrappers forward `AWS_PROFILE`,
`AWS_REGION`, `AWS_DEFAULT_REGION`, and command-line options.

For a different credential source, supply host paths for the invocation.

| Override | What the wrapper uses |
| --- | --- |
| `AWS_SHARED_CREDENTIALS_FILE` | The exact file, including a nested file in a `dx aws` command snapshot. Takes precedence over `DXAWS_DIR`. |
| `DXAWS_DIR` alone | The `credentials` file directly inside that directory. For example, `DXAWS_DIR="$HOME/.dxaws/aws_config" aws sts get-caller-identity` selects a legacy layout. |
| `AWS_CONFIG_FILE` | The specified config file, mounted read-only. Use it alone for a config that supplies its own credentials, or with either credential override above to select both files. |

An invalid explicit path produces a local error. With no overrides and no DX
session file, the wrappers still start the tool, so `aws --version` works.
If a signed command reports missing or expired DX credentials, run
`dx aws login` yourself and retry the command.

### Operator smoke test on itty

From the updated checkout, run the following in your shell. Confirm that
`command -v aws` resolves to `~/bin/aws`, that both identity calls report the
intended account and role, and that the plugin listing succeeds.

```bash
make install
unset DXAWS_DIR AWS_SHARED_CREDENTIALS_FILE AWS_CONFIG_FILE
command -v aws
dx aws login
aws sts get-caller-identity
dx plugin list
dx aws sts get-caller-identity
```

For an offline check of the installed wrappers, run `make test-wrappers`.
It uses temporary homes, synthetic credential files, and a fake Docker executable.

### Remove wrappers

```bash
make uninstall
```

---

## Pulling published images

To sync your local machine with the published toolchain:

```bash
make images-info
make pull-published
```

Individual pulls are also available:

```bash
make pull-hugo
make pull-aws
make pull-cdk
```

---

## Releases

Releases are cut manually using:

    make release RELEASE=patch|minor|major

Publishing a release automatically builds and publishes container images.

## Design principles

- **Single source of truth** for build toolchains
- **Pinned versions** for reproducibility
- **Docker-first** (local machines stay clean)
- **CI and local parity**
- **Boring and reliable by design**

This repository is intended to be used alongside future `skel` (skeleton) repositories so new projects can start with a known-good toolchain immediately.
