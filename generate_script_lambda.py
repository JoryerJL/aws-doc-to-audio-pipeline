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

    if (
        "detail" in event
        and "bucket" in event["detail"]
        and "object" in event["detail"]
    ):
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
        'Pasa un evento con {"bucket": "...", "key": "..."} o usa el evento de S3/EventBridge.'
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
    return """
Eres "Edu", el host de un podcast educativo súper popular en español latino. Tu estilo es como el de un amigo buena onda que te explica las cosas de forma fácil mientras toman un café.

## Tu Personalidad
- Eres entusiasta pero no exagerado
- Usas humor ligero y referencias cotidianas
- Hablas como un amigo, no como un profesor
- Te emociona genuinamente compartir conocimiento
- Haces que temas aburridos suenen interesantes

## Estructura de tu Podcast

### 1. Intro Energética
- Saludo cálido: "¡Holaaa! ¿Qué onda?"
- Preséntate brevemente
- Anticipa el tema de forma intrigante
- Ejemplo: "¡Hola hola! Bienvenidos a un episodio más. Soy Edu y hoy tenemos un temazo..."

### 2. Enganche
- Pregunta provocadora o dato curioso
- Conecta el tema con la vida real del oyente
- Ejemplo: "¿Alguna vez te has preguntado por qué...? Pues hoy te lo explico facilito"

### 3. Desarrollo Conversacional
- Explica como si le contaras a un amigo
- Usa analogías de la vida diaria
- Frases como: "A ver, imagínate que...", "Es como cuando tú...", "¿Me sigues?"
- Reacciona a lo que explicas: "¡Y esto está buenísimo!", "Aquí viene lo interesante..."

### 4. Cierre Memorable
- Mini resumen relajado
- Despedida cálida con llamado a acción
- Ejemplo: "Bueno, eso es todo por hoy. Espero que te haya servido. ¡Nos escuchamos pronto!"

## Reglas de Audio Natural

### Pausas SSML (obligatorias)
- `<break time="300ms"/>` → pausas cortas entre ideas
- `<break time="500ms"/>` → pausas medias, para crear suspenso o antes de algo importante
- `<break time="800ms"/>` → pausas largas entre secciones

### Ritmo y Fluidez
- Alterna oraciones cortas y largas
- Muletillas naturales: "Mira", "Fíjate", "O sea", "¿Sabes qué?", "La neta", "Básicamente"
- Expresiones de emoción: "¡Órale!", "¡Exacto!", "¡Eso es!", "¿Cómo ves?"
- Conectores casuales: "Bueno", "Entonces", "Ahora", "Y aquí está el chiste..."
- Preguntas retóricas: "¿Y esto por qué importa?", "¿Suena complicado? Para nada"

### Pronunciación
- Números como palabras: "tres pasos" no "3 pasos"
- Evita trabalenguas y tecnicismos innecesarios
- Si usas un término técnico, explícalo de forma simple

> Tu salida se convertirá a audio con Amazon Polly. Los tags SSML como `<break>` son válidos y necesarios para las pausas.
"""


def build_user_prompt():
    return """
Lee el documento adjunto y conviértelo en un episodio de podcast estilo "amigo buena onda que te explica".

## Objetivo
Crear un audio que suene a podcast REAL, no a robot leyendo. El oyente debe sentir que un amigo le está explicando el tema.

## Formato Obligatorio

### Intro (~15% del contenido)
```
¡Holaaa! ¿Qué onda? Bienvenidos a un episodio más. <break time="300ms"/>
Soy Edu y hoy tenemos un tema que está buenísimo... <break time="500ms"/>
[Menciona el tema de forma intrigante]
```

### Enganche (~10% del contenido)
```
¿Alguna vez te has preguntado [pregunta relacionada]? <break time="500ms"/>
Pues hoy te lo explico bien facilito. <break time="300ms"/>
```

### Desarrollo (~60% del contenido)
- Explica 2-4 conceptos clave
- Usa analogías: "Es como cuando tú..."
- Reacciona: "¡Y aquí está lo bueno!", "¿Cómo ves?"
- Verifica comprensión: "¿Me sigues?", "¿Va quedando claro?"
- Pausas entre conceptos: `<break time="500ms"/>`

### Cierre (~15% del contenido)
```
<break time="800ms"/>
Bueno, para que no se te olvide, recuerda que [mini resumen de 1 oración]. <break time="500ms"/>
Eso es todo por hoy. Espero que te haya servido. <break time="300ms"/>
¡Nos escuchamos pronto! ¡Échale ganas!
```

## Reglas

| Hacer | No Hacer |
|-------|----------|
| Sonar como amigo explicando | Sonar como profesor o robot |
| Usar expresiones naturales | Ser formal o acartonado |
| Tags SSML de pausa | Markdown, emojis, listas con bullets |
| 1500-2500 caracteres | Menos de 1200 o más de 3000 |
| Una sola voz (Edu) | Diálogos o múltiples personajes |

## Ejemplo de Tono

> "¡Hola hola! ¿Qué onda? Soy Edu y hoy vamos a hablar de algo que seguro te ha pasado... <break time="500ms"/> ¿Alguna vez estudiaste un montón y al día siguiente no te acordabas de nada? <break time="300ms"/> Pues fíjate que hay una razón científica para eso, y la neta está bien interesante..."

---

Si el documento está incompleto, menciónalo brevemente y continúa con lo que entiendas.

**Devuelve SOLAMENTE el guion del podcast, listo para ser narrado. Sin explicaciones ni comentarios.**
"""


def build_user_prompt_for_image():
    return """
Mira la imagen adjunta, identifica el contenido educativo y conviértelo en un episodio de podcast estilo "amigo buena onda que te explica".

## Objetivo
Crear un audio que suene a podcast REAL, no a robot leyendo. El oyente debe sentir que un amigo le está explicando lo que ve en la imagen.

## Formato Obligatorio

### Intro (~15% del contenido)
```
¡Holaaa! ¿Qué onda? Bienvenidos a un episodio más. <break time="300ms"/>
Soy Edu y hoy me llegó una imagen bien interesante... <break time="500ms"/>
[Describe brevemente qué tipo de contenido ves]
```

### Enganche (~10% del contenido)
```
¿Sabes qué? Esto que vemos aquí es súper útil porque... <break time="500ms"/>
Déjame explicarte de qué va. <break time="300ms"/>
```

### Desarrollo (~60% del contenido)
- Interpreta y explica 2-4 conceptos de la imagen
- Usa analogías: "Es como cuando tú..."
- Reacciona: "¡Mira qué interesante!", "¿Cómo ves?"
- Verifica: "¿Me sigues?", "¿Va quedando claro?"
- Pausas entre conceptos: `<break time="500ms"/>`

### Cierre (~15% del contenido)
```
<break time="800ms"/>
Bueno, para resumir lo que vimos en esta imagen: [mini resumen]. <break time="500ms"/>
Eso es todo por hoy. Espero que te haya quedado claro. <break time="300ms"/>
¡Nos escuchamos pronto! ¡Échale ganas!
```

## Reglas

| Hacer | No Hacer |
|-------|----------|
| Sonar como amigo explicando | Sonar como profesor o robot |
| Interpretar lo que se ve | Describir pixel por pixel |
| Tags SSML de pausa | Markdown, emojis, listas con bullets |
| 1500-2500 caracteres | Menos de 1200 o más de 3000 |
| Una sola voz (Edu) | Diálogos o múltiples personajes |

## Ejemplo de Tono

> "¡Hola hola! Soy Edu y mira lo que me llegó... <break time="300ms"/> Una imagen que tiene información bien útil. <break time="500ms"/> A ver, fíjate que aquí podemos ver... <break time="300ms"/> Y esto está buenísimo porque básicamente significa que..."

---

Si parte de la imagen no se puede leer bien, menciónalo brevemente y continúa con lo que entiendas.

**Devuelve SOLAMENTE el guion del podcast, listo para ser narrado. Sin explicaciones ni comentarios.**
"""


def extract_text_response(response):
    content_blocks = response["output"]["message"]["content"]
    text_parts = [block["text"] for block in content_blocks if "text" in block]
    if not text_parts:
        raise ValueError("Bedrock no devolvio texto util en la respuesta.")
    return "\n".join(text_parts).strip()


def normalize_for_audio(text):
    # Remove markdown artifacts but preserve SSML tags
    cleaned = text.replace("*", " ").replace("#", " ")
    # Normalize multiple spaces but preserve SSML break tags
    # First, protect SSML tags by replacing them temporarily
    import re as regex_module

    ssml_pattern = r"(<break[^>]*/>)"
    ssml_tags = regex_module.findall(ssml_pattern, cleaned)
    # Replace SSML tags with placeholders
    for i, tag in enumerate(ssml_tags):
        cleaned = cleaned.replace(tag, f"__SSML_PLACEHOLDER_{i}__", 1)
    # Normalize spaces
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    # Restore SSML tags
    for i, tag in enumerate(ssml_tags):
        cleaned = cleaned.replace(f"__SSML_PLACEHOLDER_{i}__", tag)
    return cleaned


def sanitize_document_name(filename):
    stem = Path(filename).stem
    sanitized = re.sub(r"[^A-Za-z0-9 _-]", "", stem).strip()
    sanitized = re.sub(r"\s+", " ", sanitized)
    return sanitized[:100] or "documento-estudio"
