#!/usr/bin/env bash
# Manual staging job only. Never run as part of a PR or a normal push.
set -euo pipefail
[[ ${GITHUB_REF:-} == refs/heads/main && ${GITHUB_EVENT_NAME:-} == workflow_dispatch ]]
: "${AWS_REGION:?}" "${GITHUB_SHA:?}" "${GITHUB_RUN_ID:?}" "${GITHUB_RUN_ATTEMPT:?}"
stack=ridemesh-staging
aws cloudformation deploy --stack-name "$stack" --template-file deploy/staging.yaml --no-fail-on-empty-changeset
uri=$(aws cloudformation describe-stacks --stack-name "$stack" --query 'Stacks[0].Outputs[?OutputKey==`Registry`].OutputValue | [0]' --output text)
[[ "$uri" == */* ]]
aws ecr get-login-password | docker login --username AWS --password-stdin "${uri%%/*}"
for name in identity trips payments web; do
  local_tag=dev
  if [[ $name == web ]]; then local_tag=local; fi
  dest="$uri:$name-$GITHUB_SHA-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
  docker tag "ridemesh/$name:$local_tag" "$dest"
  docker push "$dest"
done
