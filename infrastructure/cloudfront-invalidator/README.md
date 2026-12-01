# CloudFront cache invalidation

This Lambda is a CodePipeline action. It requests an invalidation for `/*` and
reports success or failure to CodePipeline. The CodePipeline job ID is used as
the CloudFront caller reference so retries do not create duplicate invalidations.

The website build pipeline does **not** deploy this Lambda. Updating these files
does not change the running function; Lambda deployment and its configuration
must be handled separately.

## Runtime configuration

[`runtime-config.json`](./runtime-config.json) records the AWS Lambda
`UpdateFunctionConfiguration` input for this function's `$LATEST` runtime.
The change to Python 3.13 has already been applied in AWS. Committing or
merging this file does not apply it automatically.

To check the deployed runtime without changing it:

```sh
aws lambda get-function-configuration --region us-east-1 \
  --function-name invalidateCloudFrontCache-cyberscavengerhunt-com \
  --query '{FunctionName:FunctionName,Runtime:Runtime,LastUpdateStatus:LastUpdateStatus}'
```

To apply the recorded runtime configuration intentionally, first check that
`aws sts get-caller-identity` identifies the intended AWS account. From the
repository root, run:

```sh
aws lambda update-function-configuration --region us-east-1 \
  --cli-input-json file://infrastructure/cloudfront-invalidator/runtime-config.json \
  --query '{FunctionName:FunctionName,Runtime:Runtime,LastUpdateStatus:LastUpdateStatus}'
aws lambda wait function-updated-v2 --region us-east-1 \
  --function-name invalidateCloudFrontCache-cyberscavengerhunt-com
```

This updates `$LATEST` immediately and does not change existing published
versions. Audit any direct callers before deleting a published version.

## Existing website pipeline

The existing website pipeline watches the repository's `master` branch,
builds the site, deploys it to S3, and then invokes this Lambda. Its
[`buildspec.yml`](../../buildspec.yml) currently deletes every object in the
site bucket in the build's `post_build` phase, before the deployment stage
uploads the new site.

The function is intended for the Python 3.13 Lambda runtime and requires:

- A `DISTRIBUTION_ID` environment variable containing this site's CloudFront
  distribution ID.
- Permission to call `cloudfront:CreateInvalidation` for that distribution.
- Permission to call `codepipeline:PutJobSuccessResult` and
  `codepipeline:PutJobFailureResult`, plus the usual CloudWatch Logs permissions.
  CodePipeline's job-result actions require `Resource: "*"`.
- A timeout long enough for the AWS API calls; 30 seconds is a reasonable
  starting point.

When configuring the environment variable on an existing function, preserve
any environment variables it already has.

To run the tests locally with Python 3.13 and boto3, for example with
[uv](https://docs.astral.sh/uv/):

```sh
uv run --no-project --python 3.13 --with boto3 \
  python -m unittest discover -s infrastructure/cloudfront-invalidator
```
