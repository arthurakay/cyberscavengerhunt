# CloudFront cache invalidation

This Lambda is a CodePipeline action. It requests an invalidation for `/*` and
reports success or failure to CodePipeline. The CodePipeline job ID is used as
the CloudFront caller reference so retries do not create duplicate invalidations.

The website build pipeline does **not** deploy this Lambda. Updating these files
does not change the running function; Lambda deployment and its configuration
must be handled separately.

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
