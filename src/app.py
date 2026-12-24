"""Downloads a video with yt-dlp and saves it in S3. It answers three kinds of call: an invocation with {"url": ...}, a
request to its function URL, and the messages of an SQS queue, each {"url": ...} or just the link."""

from __future__ import annotations

import base64
import json
import os
import shutil
import tempfile

import boto3
from botocore.config import Config
from bulk_video_downloader import FORMATS, QUALITIES, fetch

VERSION = "1.0.0"
KEY_PAGE = "https://suprsonic.ai/get-api-key?utm_source=yt-dlp-aws-lambda&utm_medium=function"
BUCKET, PREFIX = os.environ.get("BUCKET", ""), os.environ.get("PREFIX", "videos/")
LINK_SECONDS = 3600
# Only sites yt-dlp has an extractor for. Its general one opens any address, the function's own network included.
SITES = ["default", "-generic"]
TYPES = {"mp4": "video/mp4", "mp3": "audio/mpeg", "m4a": "audio/mp4"}

# With "virtual" a signed link names the bucket's own region, so it works from the bucket's first minute.
s3 = boto3.client("s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))


class Wrong(ValueError):
    """The call itself is wrong: asking again cannot help."""


def save(ask: dict) -> dict:
    """One video from its site to the bucket."""
    if not isinstance(ask, dict) or not str(ask.get("url") or "").startswith(("https://", "http://")):
        raise Wrong('Send {"url": "https://..."}')
    form, quality = str(ask.get("format") or "mp4"), str(ask.get("quality") or "1080")
    if form not in FORMATS or quality not in QUALITIES:
        raise Wrong(f"format is one of {', '.join(FORMATS)}, and quality one of {', '.join(QUALITIES)}")
    folder = tempfile.mkdtemp(dir="/tmp")
    try:
        video = fetch(ask["url"], folder, form, quality, via=f"yt-dlp-aws-lambda/{VERSION}", sites=SITES)
        answer = {"status": video.status, "url": video.link, "credits": video.credits}
        if video.status != "done":
            answer |= {"reason": video.reason, "error": video.error}
            if video.reason == "no_key":
                answer["fix"] = f"This site turns AWS away. Set SUPRSONIC_API_KEY to a key from {KEY_PAGE} and it comes through that."
            elif video.reason == "no_credits":
                answer["fix"] = f"The key's credits are used up. Add some at {video.help_link}"
            print(json.dumps(answer), flush=True)
            return answer
        name = os.path.basename(video.file)
        key = str(ask.get("key") or PREFIX + name)
        s3.upload_file(video.file, BUCKET, key, ExtraArgs={"ContentType": TYPES[form]})
        answer |= {"bucket": BUCKET, "key": key, "title": video.title, "uploader": video.uploader, "seconds": video.seconds,
                   "resolution": video.resolution, "bytes": video.size, "source": video.source}
        print(json.dumps(answer), flush=True)
        return answer | {"download_url": s3.generate_presigned_url(
            "get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=LINK_SECONDS)}
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def handler(event: dict, context: object = None) -> dict:
    if event.get("Records"):  # SQS: what failed goes back to the queue, and after three tries to the dead-letter queue
        again = []
        for record in event["Records"]:
            try:
                body = record["body"].strip()
                done = save(json.loads(body) if body.startswith("{") else {"url": body})["status"] == "done"
            except Exception as error:
                print(f"{type(error).__name__}: {error}", flush=True)
                done = False
            if not done:
                again.append({"itemIdentifier": record["messageId"]})
        return {"batchItemFailures": again}
    if "requestContext" in event:  # the function URL or an API Gateway in front of it
        try:
            body = event.get("body") or ""
            if event.get("isBase64Encoded"):
                body = base64.b64decode(body).decode()
            answer = save(json.loads(body) if body else event.get("queryStringParameters") or {})
            code = 200 if answer["status"] == "done" else 422
        except ValueError as error:
            answer, code = {"status": "failed", "error": str(error)}, 400
        return {"statusCode": code, "headers": {"content-type": "application/json"}, "body": json.dumps(answer)}
    return save(event)
