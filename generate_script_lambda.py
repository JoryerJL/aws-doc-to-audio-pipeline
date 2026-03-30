import json
import os
import re
from pathlib import Path
from urllib.parse import unquote_plus

import boto3


s3 = boto3.client("s3")
bedrock = boto3.client("bedrock-runtime")

MODEL_ID = os.environ.get("MODEL_ID", "anthropic.claude-3-5-sonnet-20240620-v1:0")
MAX_TOKENS = int(os.environ.get("MAX_TOKENS", "1400"))
TEMPERATURE = float(os.environ.get("TEMPERATURE", "0.3"))
PODCAST_LANGUAGE = os.environ.get("PODCAST_LANGUAGE", "es-MX")

SUPPORTED_DOCUMENT_FORMATS = {
    "pdf": "pdf",
    "txt": "txt",
    "md": "md",
    "html": "html",
    "csv": "csv",
}

SUPPORTED_IMAGE_FORMATS = {
    "jpg": "jpeg",
    "jpeg": "jpeg",
    "png": "png",
    "webp": "webp",
}

MAX_DOCUMENT_BYTES = 4_500_000
MAX_IMAGE_BYTES = 3_750_000


def lambda_handler(event, context):
    bucket, key = extract_s3_location(event)
    object_bytes = get_object_bytes(bucket, key)

    original_name = Path(key).name
    extension = Path(original_name).suffix.lower().replace(".", "")
    safe_name = sanitize_document_name(original_name)

    script = build_podcast_script(extension, safe_name, object_bytes)
    script = normalize_for_audio(script)

    return {
        "status": "SCRIPT_READY",
        "source_bucket": bucket,
        "source_key": key,
        "source_filename": original_name,
        "source_extension": extension,
        "model_id": MODEL_ID,
        "podcast_language": PODCAST_LANGUAGE,
        "script": script,
        "script_characters": len(script),
    }


def extract_s3_location(event):
    if "bucket" in event and "key" in event:
        return event["bucket"], decode_key(event["key"])

    if "detail" in event and "bucket" in event["detail"] and "object" in event["detail"]:
        return (
            event["detail"]["bucket"]["name"],
            decode_key(event["detail"]["object"]["key"]),
        )

    records = event.get("Records", [])
    if records:
        record = records[0]
        return (
            record["s3"]["bucket"]["name"],
            decode_key(record["s3"]["object"]["key"]),
        )

    raise ValueError(
        "No pude encontrar bucket y key en el evento. "
        "Pasa un evento con {\"bucket\": \"...\", \"key\": \"...\"} o usa el evento de S3/EventBridge."
    )


def decode_key(key):
    return unquote_plus(key)


def get_object_bytes(bucket, key):
    response = s3.get_object(Bucket=bucket, Key=key)
    return response["Body"].read()


def build_podcast_script(extension, safe_name, object_bytes):
    if extension in SUPPORTED_DOCUMENT_FORMATS:
        if len(object_bytes) > MAX_DOCUMENT_BYTES:
            raise ValueError(
                "El archivo excede el limite practico para esta demo con Bedrock document chat "
                f"({MAX_DOCUMENT_BYTES} bytes). Usa un PDF mas ligero o una imagen mas pequena."
            )
        return invoke_bedrock_with_document(
            document_format=SUPPORTED_DOCUMENT_FORMATS[extension],
            document_name=safe_name,
            document_bytes=object_bytes,
        )

    if extension in SUPPORTED_IMAGE_FORMATS:
        if len(object_bytes) > MAX_IMAGE_BYTES:
            raise ValueError(
                "La imagen excede el limite practico para esta demo con Bedrock vision "
                f"({MAX_IMAGE_BYTES} bytes). Reduce el tamano antes de subirla."
            )
        return invoke_bedrock_with_image(
            image_format=SUPPORTED_IMAGE_FORMATS[extension],
            image_bytes=object_bytes,
        )

    raise ValueError(
        "Tipo de archivo no soportado para esta demo. Usa PDF, TXT, MD, HTML, CSV, JPG, JPEG, PNG o WEBP."
    )


def invoke_bedrock_with_document(document_format, document_name, document_bytes):
    response = bedrock.converse(
        modelId=MODEL_ID,
        system=[{"text": build_system_prompt()}],
        messages=[
            {
                "role": "user",
                "content": [
                    {"text": build_user_prompt()},
                    {
                        "document": {
                            "format": document_format,
                            "name": document_name,
                            "source": {"bytes": document_bytes},
                        }
                    },
                ],
            }
        ],
        inferenceConfig={
            "maxTokens": MAX_TOKENS,
            "temperature": TEMPERATURE,
        },
    )
    return extract_text_response(response)


def invoke_bedrock_with_image(image_format, image_bytes):
    response = bedrock.converse(
        modelId=MODEL_ID,
        system=[{"text": build_system_prompt()}],
        messages=[
            {
                "role": "user",
                "content": [
                    {"text": build_user_prompt_for_image()},
                    {
                        "image": {
                            "format": image_format,
                            "source": {"bytes": image_bytes},
                        }
                    },
                ],
            }
        ],
        inferenceConfig={
            "maxTokens": MAX_TOKENS,
            "temperature": TEMPERATURE,
        },
    )
    return extract_text_response(response)


def build_system_prompt():
    return (
        "Eres un asistente experto en explicar material de estudio en espanol latino de forma clara, "
        "compacta y motivadora. Tu salida se convertira a audio con Amazon Polly, asi que debes escribir "
        "texto natural para ser leido en voz alta."
    )


def build_user_prompt():
    return (
        "Lee el documento adjunto y conviertelo en un mini podcast de estudio en espanol latino.\n"
        "Objetivo: ayudar a una persona que repasa rapido antes de un examen.\n"
        "Instrucciones obligatorias:\n"
        "1. Resume solo las ideas mas importantes.\n"
        "2. Usa un tono juvenil, cercano y claro, pero serio y util.\n"
        "3. Escribe para una sola voz narradora.\n"
        "4. Mantente entre 1200 y 2200 caracteres.\n"
        "5. No uses Markdown, tablas, emojis, listas con simbolos ni encabezados.\n"
        "6. Empieza con una frase gancho breve.\n"
        "7. Explica los conceptos clave con lenguaje sencillo.\n"
        "8. Cierra con un mini repaso final de una frase.\n"
        "9. Si el documento esta incompleto o es dificil de leer, dilo de forma breve y continua con lo que si entiendas.\n"
        "Devuelve solamente el guion final listo para narrarse."
    )


def build_user_prompt_for_image():
    return (
        "Mira la imagen adjunta, identifica apuntes, texto, formulas o ideas visibles y conviertelos en un "
        "mini podcast de estudio en espanol latino.\n"
        "Objetivo: ayudar a una persona que repasa rapido antes de un examen.\n"
        "Instrucciones obligatorias:\n"
        "1. Primero interpreta lo que se ve en la imagen.\n"
        "2. Resume solo lo importante.\n"
        "3. Usa un tono juvenil, cercano y claro, pero serio y util.\n"
        "4. Escribe para una sola voz narradora.\n"
        "5. Mantente entre 1200 y 2200 caracteres.\n"
        "6. No uses Markdown, tablas, emojis, listas con simbolos ni encabezados.\n"
        "7. Empieza con una frase gancho breve.\n"
        "8. Cierra con un mini repaso final de una frase.\n"
        "9. Si parte del contenido no se puede leer bien, dilo de forma breve y continua con lo que si entiendas.\n"
        "Devuelve solamente el guion final listo para narrarse."
    )


def extract_text_response(response):
    content_blocks = response["output"]["message"]["content"]
    text_parts = [block["text"] for block in content_blocks if "text" in block]
    if not text_parts:
        raise ValueError("Bedrock no devolvio texto util en la respuesta.")
    return "\n".join(text_parts).strip()


def normalize_for_audio(text):
    cleaned = text.replace("*", " ").replace("#", " ")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def sanitize_document_name(filename):
    stem = Path(filename).stem
    sanitized = re.sub(r"[^A-Za-z0-9 _-]", "", stem).strip()
    sanitized = re.sub(r"\s+", " ", sanitized)
    return sanitized[:100] or "documento-estudio"


