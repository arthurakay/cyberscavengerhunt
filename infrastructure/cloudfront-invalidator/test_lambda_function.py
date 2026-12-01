import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from botocore.session import get_session
from botocore.validate import validate_parameters

import lambda_function


class RuntimeConfigurationTests(unittest.TestCase):
    def test_runtime_update_targets_only_this_function(self):
        config = json.loads(Path(__file__).with_name("runtime-config.json").read_text())
        shape = get_session().get_service_model("lambda").operation_model(
            "UpdateFunctionConfiguration"
        ).input_shape
        validate_parameters(config, shape)
        self.assertEqual(config, {
            "FunctionName": "invalidateCloudFrontCache-cyberscavengerhunt-com",
            "Runtime": "python3.13",
            "Timeout": 30,
        })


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
