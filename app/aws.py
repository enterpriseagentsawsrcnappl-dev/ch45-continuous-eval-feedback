"""AWS adapters: S3 for sampled conversations (PII already removed), DynamoDB for scores, Bedrock for the judge.

Used only when deployed with the AWS settings. Not exercised by unit tests. Bedrock Evaluations and
QuickSight are configured outside this code.
"""

from __future__ import annotations

import json
from typing import Any

from app.config import Settings


class EvaluationStoreAdapter:
    def __init__(self, settings: Settings) -> None:
        import boto3
        from botocore.config import Config

        cfg = Config(connect_timeout=5, read_timeout=10, retries={"max_attempts": 3, "mode": "standard"})
        self._s3 = boto3.client("s3", region_name=settings.aws_region, config=cfg)
        self._bucket = settings.evaluation_bucket

    def put_sample(self, sample: dict[str, Any]) -> None:
        self._s3.put_object(Bucket=self._bucket, Key=f"samples/{sample['id']}.json", Body=json.dumps(sample).encode(),
                            ServerSideEncryption="AES256")
