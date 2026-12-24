# shellcheck shell=bash
# Sourced by the AWS and CDK wrappers before invoking Docker.
aws_file_args=()
container_aws_dir=/home/aws/.dxaws

mount_aws_file() {
  local variable=$1 host_file=$2 container_file="$container_aws_dir/$3"
  if [[ ! -f "$host_file" || ! -r "$host_file" ]]; then
    printf '%s: %s requires a readable file: %s\n' "${0##*/}" "$variable" "$host_file" >&2
    return 1
  fi
  if [[ "$host_file" != /* ]]; then
    host_file="$PWD/$host_file"
  fi

  # --mount rejects a vanished source. Quote the source field for Docker's CSV parser.
  local source_field=${host_file//\"/\"\"}
  aws_file_args+=(
    --mount "type=bind,\"source=$source_field\",target=$container_file,readonly"
    -e "$variable=$container_file"
  )
}

if [[ -n "${AWS_SHARED_CREDENTIALS_FILE:-}" ]]; then
  mount_aws_file AWS_SHARED_CREDENTIALS_FILE "$AWS_SHARED_CREDENTIALS_FILE" credentials
elif [[ -n "${DXAWS_DIR:-}" ]]; then
  mount_aws_file AWS_SHARED_CREDENTIALS_FILE "$DXAWS_DIR/credentials" credentials
elif [[ -z "${AWS_CONFIG_FILE:-}" ]]; then
  # An explicit config can select its own credentials. Use the DX session only by default.
  credentials="$HOME/.dx/plugins/aws/aws_config/credentials"
  if [[ -e "$credentials" || -L "$credentials" ]]; then
    mount_aws_file AWS_SHARED_CREDENTIALS_FILE "$credentials" credentials
  fi
fi

if [[ -n "${AWS_CONFIG_FILE:-}" ]]; then
  mount_aws_file AWS_CONFIG_FILE "$AWS_CONFIG_FILE" config
fi
if [[ -n "${DXAWS_DIR:-}" ]]; then
  aws_file_args+=(-e "DXAWS_DIR=$container_aws_dir")
fi
