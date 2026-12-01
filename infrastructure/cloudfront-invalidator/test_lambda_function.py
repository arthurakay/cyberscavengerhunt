import unittest
from unittest.mock import Mock, patch

import lambda_function


class CloudFrontInvalidationTests(unittest.TestCase):
    def setUp(self):
        self.cloudfront = Mock()
        self.pipeline = Mock()
        self.event = {"CodePipeline.job": {"id": "example-job-id"}}

        def client(service):
            return {"cloudfront": self.cloudfront, "codepipeline": self.pipeline}[service]

        patcher = patch.object(lambda_function.boto3, "client", side_effect=client)
        patcher.start()
        self.addCleanup(patcher.stop)

    @patch.dict("os.environ", {"DISTRIBUTION_ID": "example-distribution"})
    def test_invalidates_and_reports_success(self):
        lambda_function.lambda_handler(self.event, None)

        self.cloudfront.create_invalidation.assert_called_once_with(
            DistributionId="example-distribution",
            InvalidationBatch={
                "Paths": {"Quantity": 1, "Items": ["/*"]},
                "CallerReference": "example-job-id",
            },
        )
        self.pipeline.put_job_success_result.assert_called_once_with(jobId="example-job-id")
        self.pipeline.put_job_failure_result.assert_not_called()

    @patch.dict("os.environ", {"DISTRIBUTION_ID": "example-distribution"})
    def test_invalidation_failure_is_reported_to_pipeline(self):
        self.cloudfront.create_invalidation.side_effect = RuntimeError("AWS error")

        with self.assertLogs(lambda_function.logger, level="ERROR"):
            lambda_function.lambda_handler(self.event, None)

        self.pipeline.put_job_failure_result.assert_called_once_with(
            jobId="example-job-id",
            failureDetails={
                "type": "JobFailed",
                "message": "CloudFront invalidation failed. Check the Lambda logs.",
            },
        )
        self.pipeline.put_job_success_result.assert_not_called()

    @patch.dict("os.environ", {}, clear=True)
    def test_missing_distribution_is_reported_as_failure(self):
        with self.assertLogs(lambda_function.logger, level="ERROR"):
            lambda_function.lambda_handler(self.event, None)

        self.cloudfront.create_invalidation.assert_not_called()
        self.pipeline.put_job_failure_result.assert_called_once()
        self.pipeline.put_job_success_result.assert_not_called()

    @patch.dict("os.environ", {"DISTRIBUTION_ID": "example-distribution"})
    def test_success_report_failure_propagates_for_retry(self):
        self.pipeline.put_job_success_result.side_effect = RuntimeError("report failed")

        with self.assertRaisesRegex(RuntimeError, "report failed"):
            lambda_function.lambda_handler(self.event, None)

        self.pipeline.put_job_failure_result.assert_not_called()

    @patch.dict("os.environ", {"DISTRIBUTION_ID": "example-distribution"})
    def test_retry_uses_the_same_caller_reference(self):
        lambda_function.lambda_handler(self.event, None)
        lambda_function.lambda_handler(self.event, None)

        references = [
            call.kwargs["InvalidationBatch"]["CallerReference"]
            for call in self.cloudfront.create_invalidation.call_args_list
        ]
        self.assertEqual(references, ["example-job-id", "example-job-id"])


if __name__ == "__main__":
    unittest.main()
