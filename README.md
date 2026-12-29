# yt-dlp on AWS Lambda

A Lambda function that downloads videos with [yt-dlp](https://github.com/yt-dlp/yt-dlp) and saves them in S3: YouTube, YouTube
Shorts, TikTok, Instagram Reels, Facebook, X (Twitter), Vimeo and the
[other sites yt-dlp reads](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md). As MP4, or the sound as MP3 or M4A.

One template sets up the function, a private bucket, a queue for long lists and a function URL. FFmpeg and Deno, the JavaScript
runtime YouTube needs, are in the image.

```bash
git clone https://github.com/founden-bot/yt-dlp-aws-lambda && cd yt-dlp-aws-lambda
sam build && sam deploy --guided
```

This needs the [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html) and
Docker. SAM prints the names of the function, the bucket and the queue at the end.

## Without a function of your own

When all you want is the video in your bucket, one call does it from any machine, with nothing to deploy and no time limit to watch: sign
an address in your bucket and send it along as `upload_url`. [youtube-to-s3](https://github.com/founden-bot/youtube-to-s3) is a small
Python script for that, for one video or a list, on S3, R2, B2 and other storage. This function is for running yt-dlp in your own AWS
account, free wherever a site answers it. [Four ways to bring a video into S3, tested](https://suprsonic.ai/articles/save-youtube-video-to-s3-python?utm_source=yt-dlp-aws-lambda&utm_medium=readme)
says when to use which.

## One video

```bash
aws lambda invoke --function-name FUNCTION --cli-binary-format raw-in-base64-out --cli-read-timeout 900 \
  --payload '{"url": "https://www.youtube.com/watch?v=jNQXAC9IVRw", "quality": "720"}' answer.json
```

```json
{
  "status": "done",
  "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw",
  "credits": 3,
  "bucket": "yt-dlp-videos-1a2b3c",
  "key": "videos/Me at the zoo [jNQXAC9IVRw].mp4",
  "title": "Me at the zoo",
  "uploader": "jawed",
  "seconds": 19,
  "resolution": "320x240",
  "bytes": 626524,
  "source": "suprsonic",
  "download_url": "https://yt-dlp-videos-1a2b3c.s3.eu-west-1.amazonaws.com/videos/..."
}
```

`download_url` works for an hour.

| Field of the call | |
|---|---|
| `url` | The video. |
| `format` | `mp4` (default), `mp3` or `m4a`. |
| `quality` | `360`, `480`, `720`, `1080` (default) or `best`. |
| `key` | Where in the bucket. `videos/<title> [<id>].<format>` when left out. |

## A long list

Put each link in the queue. Ten are downloaded at the same time (`AtOnce` changes that). A video that fails is tried three times, and
then waits in the queue `NotDownloaded` for two weeks.

```bash
while read -r link; do aws sqs send-message --queue-url QUEUE --message-body "$link"; done < links.txt
```

A message is a link, or the same JSON as above.

## From your app

The function URL takes the same JSON in a POST. It asks for your AWS signature, so nobody else can use it:

```bash
curl --aws-sigv4 "aws:amz:eu-west-1:lambda" --user "$AWS_ACCESS_KEY_ID:$AWS_SECRET_ACCESS_KEY" \
  -H "x-amz-security-token: $AWS_SESSION_TOKEN" -d '{"url": "https://www.tiktok.com/@scout2015/video/6718335390845095173"}' FUNCTION_URL
```

## "Sign in to confirm you're not a bot" on Lambda

YouTube turns the addresses of AWS and most other clouds away with this message, whatever yt-dlp version you run. The function saves what
the sites still give free. For the rest, give it a key: those videos then come through
[Suprsonic's video download API](https://suprsonic.ai/apis/video-download?utm_source=yt-dlp-aws-lambda&utm_medium=readme).
Other player clients, a browser's fingerprint and PO tokens are [tried on cloud machines every Monday](https://github.com/founden-bot/yt-dlp-fixes-tested).

```bash
sam deploy --parameter-overrides SuprsonicApiKey=omk_...
```

| | |
|---|---|
| A video its site gives to Lambda | nothing, the key is not used |
| A video through the key | 3 credits, whatever its length (up to 12 hours and 2 GB) |
| Its sound only | 2 credits |
| A video that does not arrive | nothing |

[A key](https://suprsonic.ai/get-api-key?utm_source=yt-dlp-aws-lambda&utm_medium=readme) comes with 25 free credits, enough for 8 videos,
and needs no card. 500 credits are $9 once, valid for 12 months: about 166 videos. 2,500 are $29: about 833, and 23,000 are $250: about 7,666
([prices](https://suprsonic.ai/plans?utm_source=yt-dlp-aws-lambda&utm_medium=readme)).

## What Lambda allows, and what this does about it

| Lambda | Here |
|---|---|
| A function stops after [30 minutes](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html) at most | The limit is set to 15 minutes, enough for most videos. For a film of a few hours, raise `Timeout` in `template.yaml` to 1800, or ask for `720` or `480`. |
| Only `/tmp` can be written to, 512 MB unless you ask for more | yt-dlp, Deno and FFmpeg keep everything there, it is set to 6 GB, and it is emptied after each video |
| A zipped function is at most 250 MB, which yt-dlp with FFmpeg and Deno hardly fits | A container image, which may be 10 GB |
| An answer is at most 6 MB | The video goes to S3, and the answer holds its place and a link |

yt-dlp changes with the sites. When one stops working, `sam build && sam deploy` brings the newest version.

[The tests](https://github.com/founden-bot/yt-dlp-aws-lambda/actions/workflows/test.yml) run the function in Amazon's own Lambda image, with
all but `/tmp` read-only, and download real videos.

## Good to know

- The bucket is private, its videos go after 30 days (`KeepDays`), and it stays when you delete the stack.
- Only sites yt-dlp knows are opened, so a call cannot make the function read an address inside your network.
- Private and members-only videos, and live streams that are still running, are not delivered.
- A server or a container instead: [video-download-api](https://github.com/founden-bot/video-download-api). A list on your own machine:
  [bulk-video-downloader](https://github.com/founden-bot/bulk-video-downloader).
- Download only what you have the right to. The sites' own terms apply to you.
- Built on yt-dlp, and not affiliated with it, with AWS or with the sites. Made by
  [Suprsonic](https://suprsonic.ai/?utm_source=yt-dlp-aws-lambda&utm_medium=readme); questions to support@suprsonic.ai or the
  [issues](https://github.com/founden-bot/yt-dlp-aws-lambda/issues).

MIT license.
