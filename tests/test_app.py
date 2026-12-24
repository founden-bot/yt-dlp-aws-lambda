"""The function with S3 made up by moto and the downloads made up here: python -m pytest"""

import base64
import json
import os
import sys

import boto3
import pytest
from bulk_video_downloader import Video
from moto import mock_aws

os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="eu-west-1", BUCKET="videos-here")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import app  # noqa: E402

GOOD, KEPT, POOR = "https://youtu.be/aaaaaaaaaaa", "https://youtu.be/bbbbbbbbbbb", "https://youtu.be/ccccccccccc"


@pytest.fixture(autouse=True)
def bucket(monkeypatch):
    asked = []

    def fetch(link, folder, form, quality, **options):
        asked.append((link, form, quality, options))
        assert folder.startswith("/tmp/")
        if link != GOOD:
            return Video(link, reason="no_key" if link == KEPT else "no_credits", error="Sign in to confirm you're not a bot.",
                         help_link="https://suprsonic.ai/plans")
        path = os.path.join(folder, f"A film [aaaaaaaaaaa].{form}")
        with open(path, "wb") as file:
            file.write(b"film")
        return Video(link, "done", [path], "A film", "Someone", 19, "320x240", 4, "suprsonic", 3)

    monkeypatch.setattr(app, "fetch", fetch)
    with mock_aws():
        s3 = boto3.client("s3")
        s3.create_bucket(Bucket="videos-here", CreateBucketConfiguration={"LocationConstraint": "eu-west-1"})
        yield s3, asked


def test_an_invocation_saves_the_video(bucket):
    answer = app.handler({"url": GOOD, "quality": "720"})
    assert (answer["status"], answer["key"], answer["credits"], answer["seconds"]) == ("done", "videos/A film [aaaaaaaaaaa].mp4", 3, 19)
    saved = bucket[0].get_object(Bucket="videos-here", Key=answer["key"])
    assert (saved["Body"].read(), saved["ContentType"]) == (b"film", "video/mp4")
    assert answer["download_url"].startswith("https://videos-here.s3.eu-west-1.amazonaws.com/videos/")
    link, form, quality, options = bucket[1][0]
    assert (form, quality, options["sites"]) == ("mp4", "720", ["default", "-generic"]) and options["via"].startswith("yt-dlp-aws-lambda/")
    assert not [name for name in os.listdir("/tmp") if os.path.exists(f"/tmp/{name}/A film [aaaaaaaaaaa].mp4")]


def test_a_place_of_your_own(bucket):
    assert app.handler({"url": GOOD, "format": "mp3", "key": "a/b.mp3"})["key"] == "a/b.mp3"
    assert bucket[0].head_object(Bucket="videos-here", Key="a/b.mp3")["ContentType"] == "audio/mpeg"


def test_a_refused_video_says_what_to_do():
    answer = app.handler({"url": KEPT})
    assert answer["status"] == "failed" and "utm_source=yt-dlp-aws-lambda" in answer["fix"] and "not a bot" in answer["error"]
    assert "https://suprsonic.ai/plans" in app.handler({"url": POOR})["fix"]


def test_the_function_url():
    ask = {"requestContext": {"http": {"method": "POST"}}}
    answer = app.handler({**ask, "body": json.dumps({"url": GOOD})})
    assert answer["statusCode"] == 200 and json.loads(answer["body"])["status"] == "done"
    assert app.handler({**ask, "body": base64.b64encode(json.dumps({"url": GOOD}).encode()).decode(), "isBase64Encoded": True})["statusCode"] == 200
    assert app.handler({**ask, "queryStringParameters": {"url": GOOD}})["statusCode"] == 200
    assert app.handler({**ask, "body": json.dumps({"url": KEPT})})["statusCode"] == 422
    for body in ("not json", "[]", '{"url": "file:///etc/passwd"}', json.dumps({"url": GOOD, "format": "exe"}), ""):
        assert app.handler({**ask, "body": body})["statusCode"] == 400


def test_a_queue_gets_back_only_what_failed():
    records = [{"messageId": str(place), "body": body}
               for place, body in enumerate((GOOD, json.dumps({"url": GOOD}), KEPT, "no link", "{broken"))]
    assert app.handler({"Records": records}) == {"batchItemFailures": [{"itemIdentifier": name} for name in ("2", "3", "4")]}


def test_a_wrong_call_is_an_error():
    with pytest.raises(app.Wrong):
        app.handler({"link": GOOD})
