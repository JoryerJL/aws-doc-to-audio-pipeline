import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3


polly = boto3.client("polly")
s3 = boto3.client("s3")

OUTPUT_BUCKET = os.environ["OUTPUT_BUCKET"]
VOICE_ID = os.environ.get("VOICE_ID", "Mia")
ENGINE = os.environ.get("ENGINE", "neural")
LANGUAGE_CODE = os.environ.get("LANGUAGE_CODE", "es-MX")
SIGNED_URL_SECONDS = int(os.environ.get("SIGNED_URL_SECONDS", "86400"))
MAX_POLLY_CHARS = int(os.environ.get("MAX_POLLY_CHARS", "2800"))


def lambda_handler(event, context):
    script = event["script"]
    source_key = event["source_key"]
    source_filename = event.get("source_filename") or Path(source_key).name

    clean_script = fit_script_for_polly(script, MAX_POLLY_CHARS)
    base_name = build_base_name(source_filename)
    audio_key = f"audio/{base_name}.mp3"
    metadata_key = f"results/{base_name}.json"

    audio_bytes = synthesize_mp3(clean_script)
    save_audio(audio_key, audio_bytes)

    audio_url = s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": OUTPUT_BUCKET, "Key": audio_key},
        ExpiresIn=SIGNED_URL_SECONDS,
    )

    metadata = {
        "status": "AUDIO_READY",
        "source_bucket": event["source_bucket"],
        "source_key": source_key,
        "source_filename": source_filename,
        "output_bucket": OUTPUT_BUCKET,
        "audio_key": audio_key,
        "audio_s3_uri": f"s3://{OUTPUT_BUCKET}/{audio_key}",
        "audio_url": audio_url,
        "audio_url_expires_at_utc": (
            datetime.now(timezone.utc) + timedelta(seconds=SIGNED_URL_SECONDS)
        ).isoformat(),
        "voice_id": VOICE_ID,
        "engine": ENGINE,
        "language_code": LANGUAGE_CODE,
        "script_characters_sent_to_polly": len(clean_script),
        "script": clean_script,
    }

    s3.put_object(
        Bucket=OUTPUT_BUCKET,
        Key=metadata_key,
        Body=json.dumps(metadata, ensure_ascii=True, indent=2).encode("utf-8"),
        ContentType="application/json",
    )

    metadata["metadata_key"] = metadata_key
    metadata["metadata_s3_uri"] = f"s3://{OUTPUT_BUCKET}/{metadata_key}"
    return metadata


def synthesize_mp3(text):
    # Wrap text in SSML speak tags for Polly to interpret SSML tags like <break>
    ssml_text = f"<speak>{text}</speak>"

    response = polly.synthesize_speech(
        Engine=ENGINE,
        LanguageCode=LANGUAGE_CODE,
        OutputFormat="mp3",
        Text=ssml_text,
        TextType="ssml",
        VoiceId=VOICE_ID,
    )
    return response["AudioStream"].read()


def save_audio(audio_key, audio_bytes):
    s3.put_object(
        Bucket=OUTPUT_BUCKET,
        Key=audio_key,
        Body=audio_bytes,
        ContentType="audio/mpeg",
        ContentDisposition='inline; filename="podcast-demo.mp3"',
    )


def fit_script_for_polly(text, max_chars):
    normalized = re.sub(r"\s+", " ", text).strip()
    if len(normalized) <= max_chars:
        return normalized

    shortened = normalized[:max_chars]
    last_sentence_break = max(
        shortened.rfind("."), shortened.rfind("!"), shortened.rfind("?")
    )
    if last_sentence_break > 500:
        shortened = shortened[: last_sentence_break + 1]

    return shortened.strip()


def build_base_name(filename):
    stem = Path(filename).stem.lower()
    stem = re.sub(r"[^a-z0-9-]+", "-", stem)
    stem = re.sub(r"-+", "-", stem).strip("-")
    return stem[:80] or "podcast-demo"
