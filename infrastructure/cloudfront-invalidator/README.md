# CloudFront cache invalidation

This Lambda is a CodePipeline action. It requests an invalidation for `/*` and
reports success or failure to CodePipeline. The CodePipeline job ID is used as
the CloudFront caller reference so retries do not create duplicate invalidations.

The website build pipeline does **not** deploy this Lambda. Updating these files
does not change the running function; Lambda deployment and its configuration
must be handled separately.

## Runtime configuration

[`runtime-config.json`](./runtime-config.json) records the AWS Lambda
`UpdateFunctionConfiguration` input for this function's `$LATEST` runtime and
timeout. Python 3.13 and the 30-second timeout have already been applied in AWS.
Committing or merging this file does not apply it automatically. The input does
not modify environment variables or the execution role.

To check the deployed runtime without changing it:

```sh
aws lambda get-function-configuration --region us-east-1 \
  --function-name invalidateCloudFrontCache-cyberscavengerhunt-com \
  --query '{FunctionName:FunctionName,Runtime:Runtime,Timeout:Timeout,LastUpdateStatus:LastUpdateStatus}'
```

To apply the recorded runtime configuration intentionally, first check that
`aws sts get-caller-identity` identifies the intended AWS account. From the
repository root, run:

```sh
aws lambda update-function-configuration --region us-east-1 \
  --cli-input-json file://infrastructure/cloudfront-invalidator/runtime-config.json \
  --query '{FunctionName:FunctionName,Runtime:Runtime,Timeout:Timeout,LastUpdateStatus:LastUpdateStatus}'
aws lambda wait function-updated-v2 --region us-east-1 \
  --function-name invalidateCloudFrontCache-cyberscavengerhunt-com
```

This updates `$LATEST` immediately and does not change existing published
versions. Audit any direct callers before deleting a published version.

The currently deployed function also has `DISTRIBUTION_ID` set to the CloudFront
distribution for `cyberscavengerhunt.com`. If recreating the function, look up
the distribution for that domain and set the variable without removing any
other environment variables.

## Deploying Lambda code

The website pipeline does not upload this code. After checking the AWS account,
run the following from the repository root to deploy it to `$LATEST`:

```sh
(
  set -eu
  package_dir=$(mktemp -d)
  trap 'rm -f "$package_dir/lambda.zip"; rmdir "$package_dir"' EXIT
  python3 - "$package_dir/lambda.zip" <<'PY'
import sys
from zipfile import ZIP_DEFLATED, ZipFile

with ZipFile(sys.argv[1], "w", ZIP_DEFLATED) as archive:
    archive.write("infrastructure/cloudfront-invalidator/lambda_function.py", "lambda_function.py")
PY
  aws lambda update-function-code --region us-east-1 \
    --function-name invalidateCloudFrontCache-cyberscavengerhunt-com \
    --zip-file "fileb://$package_dir/lambda.zip" \
    --query '{FunctionName:FunctionName,LastUpdateStatus:LastUpdateStatus}'
  aws lambda wait function-updated-v2 --region us-east-1 \
    --function-name invalidateCloudFrontCache-cyberscavengerhunt-com
)
```

## Existing website pipeline

The existing website pipeline watches the repository's `master` branch,
builds the site, deploys it to S3, and then invokes this Lambda. The
[`buildspec.yml`](../../buildspec.yml) does not empty the live bucket during a
build. The S3 deploy action does not remove files absent from the new build, so
old files can remain until they are cleaned up separately.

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
