# RideMesh staging delivery

The [GitHub Actions workflow](../.github/workflows/ridemesh.yml) checks pull requests and main branch pushes. It installs locked dependencies, runs lint, types and tests, checks CloudFormation, builds the local stack, exercises messaging and pooling, reconciles payments and checks the strict Django profile. It uploads the compiled web bundle.

## Optional AWS image delivery

Publishing requires a manual run from main with **publish** selected. It packages the images from the successful test job, transfers them as a one-day artifact and publishes them from the staging environment. Each immutable tag includes service name, commit, run ID and attempt.

1. Configure an AWS account and GitHub OIDC role restricted to this repository's staging environment. Limit permissions to the required stack resources, deployment operations and ECR image publishing. No permanent access keys belong in the repository.
2. Configure the GitHub **staging** environment with branch restrictions and required reviewers. Set STAGING_REGION and STAGING_ROLE_ARN as environment variables.
3. Review [staging.yaml](staging.yaml) and expected costs before choosing the manual publish option. Keep it off for ordinary checks.
4. Verify the four image tags and scan results in ECR. Select an approved image tag explicitly for any subsequent deployment.

The stack creates an immutable ECR repository, a Fargate-capable ECS cluster and a log group with 14-day retention. It creates no tasks, running services, databases, network endpoints or public ingress. Registry storage may incur costs and is retained on stack deletion. No AWS resources are needed for the local demo.

Use `uvx cfn-lint deploy/staging.yaml`, `uvx check-jsonschema --builtin-schema vendor.github-workflows .github/workflows/ridemesh.yml` and `bash -n deploy/publish.sh` for local static checks. These do not test AWS permissions or GitHub-hosted execution. Before serving real users, configure private networking, data services, secrets, task definitions, TLS, access controls and monitoring. See the [recovery notes](../docs/design/recovery.md).

## Private full-stack preview

[Runtime template](runtime.yaml) starts a disposable EC2 instance that builds the reviewed source and runs the Compose demo. This path is independent of the registry stack. Use synthetic accounts only. The template has been linted locally. AWS provisioning, permissions and resource costs remain unverified.

Use a new stack for each revision. The preview expects a private subnet with outbound access to package and image registries, S3, CloudFormation and Systems Manager. Prepare an x86_64 AMI with an EBS root at `/dev/xvda` up to 60 GiB, cloud-init, systemd, SSM agent, AWS CLI, Bash, tar, sha256sum, Docker with Compose v2, make, curl, uv and Node 22 with npm on root's PATH. Enable Session Manager. Supply an existing instance profile with SSM access, read access to the reviewed S3 object and cloudformation:SignalResource for the preview stack. The instance gets no public IP or incoming security group rules.

After committing the revision, review the archive contents. The script exports HEAD and omits all working tree changes. Set BUCKET to a private bucket and provide AMI, SUBNET, VPC and PROFILE. The following commands upload source and launch billable infrastructure when run with AWS credentials.

```bash
bash deploy/package-preview.sh > /tmp/preview.tar.gz
tar tzf /tmp/preview.tar.gz
digest=$(sha256sum /tmp/preview.tar.gz | cut -d' ' -f1)
aws s3 cp /tmp/preview.tar.gz "s3://$BUCKET/preview/$digest.tar.gz"
aws cloudformation create-stack --stack-name ridemesh-preview \
  --template-body file://deploy/runtime.yaml --parameters \
  ParameterKey=Bucket,ParameterValue="$BUCKET" ParameterKey=Digest,ParameterValue="$digest" \
  ParameterKey=Image,ParameterValue="$AMI" ParameterKey=Subnet,ParameterValue="$SUBNET" \
  ParameterKey=Vpc,ParameterValue="$VPC" ParameterKey=Profile,ParameterValue="$PROFILE"
aws cloudformation wait stack-create-complete --stack-name ridemesh-preview
instance=$(aws cloudformation describe-stacks --stack-name ridemesh-preview \
  --query 'Stacks[0].Outputs[0].OutputValue' --output text)
aws ssm start-session --target "$instance" --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["8080"],"localPortNumber":["18080"]}'
```

With the Session Manager plugin installed, open http://127.0.0.1:18080 while the tunnel is active. Bootstrap verifies the archive digest and signals success after `make deploy-local` passes. Check stack events and cloud-init logs for failures. The signal timeout is 30 minutes. After testing, delete the preview stack to terminate the instance and erase its local data. Remove the S3 archive separately according to your retention policy. No automatic backup, high availability or public HTTPS is provided.
