# AWS deployment

`cloudformation/buddy.yaml` defines a deployment without creating or changing
any AWS resources by itself. It provisions a two-AZ VPC, public TLS ALB,
private ECS API and four independently deployed A2A specialists, private
PostgreSQL and Redis, versioned/private/encrypted S3 artifact and notebook-source
buckets with a separate access-log bucket, a Bedrock managed Knowledge Base
with an S3 source connector, Cognito public client, customer-key-encrypted
Secrets Manager secrets, and encrypted CloudWatch log groups.

## Required inputs and prerequisites

- Build and push the backend Docker image to ECR; provide its immutable URI as
  `ImageUri`.
- Provide an ACM certificate ARN in the deployment region as `CertificateArn`.
- The default `BedrockModelId` is
  `global.anthropic.claude-opus-4-6-v1`. From Mumbai (`ap-south-1`), this
  requires global cross-Region inference; requests can be routed outside
  India/APAC. Choose another profile if that routing is not acceptable.
- Provide `BedrockModelArns` for the selected model. For the default profile,
  the task roles need both the deployment-region inference-profile ARN and
  underlying foundation-model ARN, for example:

  ```text
  arn:aws:bedrock:ap-south-1:<account-id>:inference-profile/global.anthropic.claude-opus-4-6-v1
  arn:aws:bedrock:*::foundation-model/anthropic.claude-opus-4-6-v1
  ```

- Anthropic model access requires submitting the first-time-use case form in
  Bedrock. Claude Opus 4.6 is billed through AWS Marketplace per token; Free
  Plan credits are limited and eligibility depends on the account and offer.
  Check the Billing console and current Bedrock pricing before invoking it.
- Confirm model access, Anthropic first-time-use approval, service quotas,
  credit balance/budget, and desired region before creating a stack. NAT
  gateways, ALB, RDS, Redis, and model inference have ongoing costs.
- The template does not build/push the image and does not execute migrations.

## Database rollout

Before enabling API traffic against a new database, run
`python -m alembic -c backend/alembic.ini upgrade head` from a controlled
deployment job with `DB_HOST`, `DB_NAME`, `DB_USERNAME`, and `DB_PASSWORD`
injected from the stack's runtime configuration. Do not put database
credentials in command history, source files, task-definition plaintext
environment values, or logs. API task readiness checks connectivity but does
not auto-run schema changes.

## Security and operations

The ALB is the only internet-facing service; HTTP redirects to HTTPS. ECS tasks,
RDS, Redis, Cloud Map service discovery, and S3 remain private. Cognito tokens
are validated by the API, and A2A calls share a Secrets Manager-generated
service token. ECS task roles are split between API and specialists; Bedrock
model permissions are scoped to the supplied model ARNs and S3 object access is
limited to `apps/*`.

The stack retains S3, database, Redis, Cognito user-pool, and KMS key resources
on deletion.
Deleting a stack therefore leaves retained resources; inspect ownership and
retention intent before any delete. The single NAT gateway keeps the example
cost lower but is a cross-AZ dependency; production availability may require a
NAT gateway per AZ or controlled VPC endpoints. The artifact access-log bucket
expires current log objects after 90 days; CloudWatch log groups retain logs for
30 days. The retained customer-managed KMS key encrypts runtime secrets and
CloudWatch logs.

## Security review notes

- Public subnets route to the internet gateway for the internet-facing ALB and
  NAT gateway, but do not auto-assign public IPs. Workload subnets remain
  private. The Guard exception on `PublicDefaultRoute` is therefore intentional.
- S3 server access logging writes artifact-bucket access records to a distinct
  private, encrypted, lifecycle-managed bucket. The destination bucket does not
  log to itself to avoid recursive log generation.
- The IAM inline-policy Guard exception is scoped to the four workload roles:
  each policy is attached only to its single-purpose role and limits access to
  the role's exact secrets, model ARNs, or artifact prefix.
- The S3 TLS Guard rule compares `aws:SecureTransport` to a boolean, while the
  IAM condition is represented as the string `"false"` required by the policy
  language. Both bucket policies retain an explicit deny for insecure requests;
  the Guard exception records this representation mismatch.
- The HTTPS listener's ACM-certificate Guard rule cannot validate the externally
  supplied `CertificateArn` parameter. The parameter pattern enforces an ACM
  certificate ARN shape; account/region ownership and certificate status still
  need validation in the deployment account.
- Automatic secret rotation is not enabled. The database, Redis, A2A, and
  metrics credentials are injected into running services, and safe rotation
  requires service-specific rotation handlers plus coordinated task replacement.
  Add and test those rollout paths before enabling rotation in production.
- The stack's single KMS key is retained and has automatic key rotation enabled.
  Restrict deployer key permissions and test secret recovery/log access before
  production; key retention is necessary to decrypt retained data after stack
  deletion.

Add alarms, WAF/rate limits, backups/restore drills, and environment-specific
scaling before production.

No stack deployment or account-aware CloudFormation operation has been run.
