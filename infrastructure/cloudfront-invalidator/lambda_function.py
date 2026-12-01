"""CodePipeline action that invalidates a CloudFront distribution."""
import logging
import os

import boto3


logger = logging.getLogger(__name__)


def lambda_handler(event, context):
    job_id = event["CodePipeline.job"]["id"]
    pipeline = boto3.client("codepipeline")

    try:
        distribution_id = os.environ["DISTRIBUTION_ID"]
        boto3.client("cloudfront").create_invalidation(
            DistributionId=distribution_id,
            InvalidationBatch={
                "Paths": {"Quantity": 1, "Items": ["/*"]},
                # CodePipeline retries use the same job ID, so CloudFront
                # returns the existing invalidation instead of creating another.
                "CallerReference": job_id,
            },
        )
    except Exception:
        logger.exception("CloudFront invalidation failed for CodePipeline job %s", job_id)
        pipeline.put_job_failure_result(
            jobId=job_id,
            failureDetails={
                "type": "JobFailed",
                "message": "CloudFront invalidation failed. Check the Lambda logs.",
            },
        )
        return

    # If reporting success fails, let Lambda retry the action. The stable
    # caller reference keeps that retry from creating duplicate invalidations.
    pipeline.put_job_success_result(jobId=job_id)
