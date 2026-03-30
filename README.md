# De PDF a Podcast en AWS

Guia completa, paso a paso, para montar la demo de la charla:

**"De PDF a Podcast: Automatiza tus repasos con IA Generativa en AWS"**

La idea de esta guia es tratarte como si tuvieras una cuenta nueva de AWS y nada mas. Por eso aqui explico que es cada servicio, que debes crear, donde dar click, que codigo pegar, como probar la demo y como borrar todo al final para no dejar cargos.

## Como usar esta guia si vas a dar una charla

No la leas como si fuera solo una receta tecnica. Usala en estas tres pasadas:

1. Primera pasada:
   monta todo siguiendo cada paso sin pensar en la presentacion.
2. Segunda pasada:
   repite el flujo completo como ensayo tecnico y verifica tiempos reales.
3. Tercera pasada:
   ensaya como speaker, diciendo en voz alta que hace cada servicio mientras haces clicks.

Cada vez que veas una seccion de `Checkpoint`, significa:

- que acabas de terminar una parte importante
- que conviene detenerte y verificar
- y que, si estas ensayando la charla, ahi hay una buena pausa para explicar que acaba de pasar

## 1. Que vas a construir

Tu demo va a hacer esto:

1. Subes un archivo a un bucket de Amazon S3.
2. Ese evento dispara un flujo en AWS Step Functions.
3. Step Functions llama una Lambda que manda el PDF o la imagen a Amazon Bedrock.
4. Bedrock genera un guion corto tipo mini podcast.
5. Step Functions llama una segunda Lambda.
6. Esa Lambda usa Amazon Polly para convertir el guion a voz.
7. El audio `.mp3` se guarda en otro bucket de S3.
8. La Lambda devuelve un link temporal para reproducir el audio.

## 2. Servicios que vas a usar y que hace cada uno

- `Amazon S3`: es donde vas a guardar archivos. Piensalo como carpetas en la nube, pero llamadas buckets.
- `AWS Lambda`: es codigo que corre sin que tengas que crear servidores.
- `AWS Step Functions`: es el flujo visual que conecta todo y lo ejecuta en orden.
- `Amazon Bedrock`: es el servicio de IA generativa. Aqui usaremos Claude 3.5 Sonnet para leer el archivo y convertirlo en un guion.
- `Amazon Polly`: convierte texto a audio.
- `Amazon EventBridge`: detecta que se subio un archivo a S3 y arranca Step Functions.
- `IAM`: son los permisos. Define que puede hacer cada servicio.
- `CloudWatch Logs`: guarda los logs para ver errores y verificar si todo salio bien.

## 3. Arquitectura de la demo

```mermaid
flowchart LR
    A["Tu subes PDF o imagen a S3"] --> B["Amazon EventBridge"]
    B --> C["AWS Step Functions"]
    C --> D["Lambda 1: generar guion"]
    D --> E["Amazon Bedrock (Claude 3.5 Sonnet)"]
    E --> C
    C --> F["Lambda 2: generar audio"]
    F --> G["Amazon Polly"]
    G --> H["S3 output bucket (.mp3 + .json)"]
```

## 4. Supuestos importantes antes de empezar

Lee esto antes de tocar la consola:

1. Para esta demo vamos a usar la region `us-east-1`.
2. Vamos a usar un PDF pequeno o una imagen pequena para que la demo sea confiable.
3. Esta version esta optimizada para una demo simple y elegante.
4. Si tu PDF es escaneado, muy pesado, o de muchisimas paginas, la version correcta para produccion seria agregar `Amazon Textract`. Eso lo dejo en la seccion de brainstorming.
5. Para esta demo, intenta que el archivo sea de menos de `4.5 MB` si es documento o `3.75 MB` si es imagen, porque Bedrock document chat y vision tienen limites practicos por archivo.
6. La voz usara `Mia` de Amazon Polly en espanol de Mexico (`es-MX`).

## 5. Lo que te recomiendo para que la demo no falle en vivo

Aunque en la charla diras "puede procesar materiales densos", para la demo en vivo te recomiendo:

1. Usar un PDF nativo de 3 a 8 paginas, no uno de 50 paginas.
2. Llevar tambien una imagen JPG de tus apuntes como plan B.
3. Probar todo el dia anterior.
4. Tener un archivo de respaldo ya preparado dentro de tu laptop.
5. No improvisar con un PDF enorme descargado en ese momento.

## 6. Nombres que usaremos

Para que no te pierdas, usa estos nombres. Cambia `TUAPODO` por algo corto y unico, por ejemplo `jory-demo`.

- Input bucket: `study-podcast-input-TUAPODO`
- Output bucket: `study-podcast-output-TUAPODO`
- Lambda 1: `study-demo-generate-script`
- Lambda 2: `study-demo-generate-audio`
- Step Functions: `study-demo-pdf-to-podcast`
- EventBridge rule: `study-demo-start-on-s3-upload`

Nota: los nombres de buckets deben ser globalmente unicos. Si AWS dice que el nombre ya existe, agrega un sufijo como `-2026`.

## 7. Archivos que ya te deje en este repo

En la raiz te deje dos tipos de archivos:

### 7.1 Codigo que si se ejecuta

Estos son los archivos que si vas a copiar y pegar dentro de Lambda:

- `generate_script_lambda.py`
- `generate_audio_lambda.py`

### 7.2 Archivos de apoyo

Estos no son IaC para desplegar recursos automaticamente. Son solo referencias para que veas como debe quedar cierta configuracion si quieres compararla o copiar una parte dentro de la consola:

- `state_machine.asl.json`
- `lambda_inline_policy.json`
- `eventbridge_rule_pattern.json`
- `sample_lambda_test_event.json`

### 7.3 Recomendacion para esta guia

Para seguir esta guia manual:

1. Usa los `.py` como codigo real.
2. Crea Step Functions, EventBridge e IAM manualmente en consola.
3. Usa los `.json` solo como referencia opcional si quieres comprobar que algo quedo bien.

## 8. Paso 0: entra a AWS y fija la region correcta

1. Abre [https://console.aws.amazon.com/](https://console.aws.amazon.com/).
2. Inicia sesion con tu cuenta.
3. En la esquina superior derecha busca el selector de region.
4. Cambia la region a `US East (N. Virginia) us-east-1`.
5. No cambies de region en toda la configuracion. Todo lo de esta guia debe quedar en esa misma region.

## 9. Paso 1: activa el acceso al modelo en Amazon Bedrock

Esto es obligatorio. Si no lo haces, tu Lambda no podra usar el modelo.

1. En la barra de busqueda de AWS escribe `Bedrock`.
2. Entra a `Amazon Bedrock`.
3. En el menu izquierdo busca `Model access`.
4. Da click en `Modify model access`.
5. Busca `Anthropic Claude 3.5 Sonnet`.
6. Marca la casilla del modelo.
7. Da click en `Next`.
8. Revisa.
9. Da click en `Submit`.
10. Espera a que el acceso aparezca como concedido.

Si ves varias versiones de Claude 3.5 Sonnet, para esta guia usa esta:

- `anthropic.claude-3-5-sonnet-20240620-v1:0`

Si esa no aparece disponible, usa otra variante de Claude 3.5 Sonnet y luego cambia el valor de `MODEL_ID` en la Lambda 1.

### Checkpoint: Bedrock listo

Si ves esto, vas bien:

- puedes entrar a `Amazon Bedrock`
- el modelo aparece habilitado o con acceso concedido
- ya sabes exactamente que `MODEL_ID` usaras

Si no ves eso, no avances todavia. Sin este paso, la demo va a fallar aunque todo lo demas este bien.

## 10. Paso 2: crea el bucket de entrada en S3

Aqui vas a subir el PDF o la imagen.

1. En la barra de busqueda escribe `S3`.
2. Entra a `Amazon S3`.
3. Da click en `Create bucket`.
4. En `Bucket name` escribe tu nombre, por ejemplo:
   `study-podcast-input-TUAPODO`
5. En `AWS Region` deja `us-east-1`.
6. Deja el resto con valores por defecto.
7. Baja hasta el final.
8. Da click en `Create bucket`.

## 11. Paso 3: crea el bucket de salida en S3

Aqui se guardara el `.mp3` y un `.json` con el link temporal.

1. Sigue en S3.
2. Da click otra vez en `Create bucket`.
3. En `Bucket name` escribe algo como:
   `study-podcast-output-TUAPODO`
4. En `AWS Region` deja `us-east-1`.
5. Deja los demas valores por defecto.
6. Da click en `Create bucket`.

## 12. Paso 4: activa EventBridge en el bucket de entrada

Esto es facil de olvidar. Si no lo activas, subir archivos a S3 no arrancara la demo automaticamente.

1. Entra al bucket de entrada.
2. Ve a la pestaña `Properties`.
3. Baja hasta la seccion `Event notifications`.
4. Dentro de esa seccion busca `Amazon EventBridge`.
5. Da click en `Edit`.
6. En `Send notifications to Amazon EventBridge for all events in this bucket` selecciona `On`.
7. Guarda los cambios.
8. Espera unos 5 minutos. AWS indica que puede tardar en propagarse.

### Checkpoint: almacenamiento y disparador listos

Si ves esto, vas bien:

- ya tienes bucket de entrada
- ya tienes bucket de salida
- EventBridge esta activado en el bucket de entrada

En lenguaje de charla, aqui ya puedes decir:

`Ya tengo el lugar donde cae el archivo y ya configure el disparador que detecta cuando algo se sube.`

## 13. Paso 5: crea la primera Lambda

Esta Lambda recibe el archivo desde S3, lo manda a Bedrock y genera el guion del mini podcast.

### 13.1 Crear la funcion

1. En la barra de busqueda escribe `Lambda`.
2. Entra a `AWS Lambda`.
3. Da click en `Create function`.
4. Deja seleccionada la opcion `Author from scratch`.
5. En `Function name` escribe:
   `study-demo-generate-script`
6. En `Runtime` elige `Python 3.12`.
7. En `Architecture` deja `x86_64`.
8. En `Permissions`, deja `Create a new role with basic Lambda permissions`.
9. Da click en `Create function`.

### 13.2 Configurar timeout y memoria

1. Dentro de la Lambda, ve a `Configuration`.
2. Entra a `General configuration`.
3. Da click en `Edit`.
4. Pon `Memory` en `1024 MB`.
5. Pon `Timeout` en `1 min`.
6. Guarda.

### 13.3 Configurar variables de entorno

1. Sigue en `Configuration`.
2. Entra a `Environment variables`.
3. Da click en `Edit`.
4. Agrega estas variables:

- `MODEL_ID` = `anthropic.claude-3-5-sonnet-20240620-v1:0`
- `MAX_TOKENS` = `1400`
- `TEMPERATURE` = `0.3`
- `PODCAST_LANGUAGE` = `es-MX`

5. Guarda.

### 13.4 Pegar el codigo

1. Ve a la pestaña `Code`.
2. Abre el archivo local `generate_script_lambda.py`.
3. Copia todo el contenido.
4. En la consola de Lambda, reemplaza el contenido de `lambda_function.py`.
5. Da click en `Deploy`.

### Checkpoint: Lambda 1 lista

Si ves esto, vas bien:

- la funcion existe
- el codigo ya esta desplegado
- las variables de entorno estan guardadas
- el timeout ya no esta en el valor por defecto

## 14. Paso 6: crea la segunda Lambda

Esta Lambda recibe el guion, llama a Polly, guarda el audio en S3 y devuelve el link para reproducirlo.

### 14.1 Crear la funcion

1. Vuelve a la pantalla principal de Lambda.
2. Da click en `Create function`.
3. Elige `Author from scratch`.
4. En `Function name` escribe:
   `study-demo-generate-audio`
5. En `Runtime` elige `Python 3.12`.
6. En `Architecture` deja `x86_64`.
7. En `Permissions`, elige `Use an existing role`.
8. Selecciona el mismo rol que se creo para la Lambda 1.
9. Da click en `Create function`.

### 14.2 Configurar timeout y memoria

1. Entra a `Configuration`.
2. Luego a `General configuration`.
3. Da click en `Edit`.
4. Pon `Memory` en `1024 MB`.
5. Pon `Timeout` en `1 min`.
6. Guarda.

### 14.3 Configurar variables de entorno

1. Entra a `Configuration`.
2. Luego a `Environment variables`.
3. Da click en `Edit`.
4. Agrega estas variables:

- `OUTPUT_BUCKET` = `study-podcast-output-TUAPODO`
- `VOICE_ID` = `Mia`
- `ENGINE` = `neural`
- `LANGUAGE_CODE` = `es-MX`
- `SIGNED_URL_SECONDS` = `86400`
- `MAX_POLLY_CHARS` = `2800`

5. Guarda.

### 14.4 Pegar el codigo

1. Ve a `Code`.
2. Abre el archivo local `generate_audio_lambda.py`.
3. Copia todo.
4. Pega el contenido sustituyendo `lambda_function.py`.
5. Da click en `Deploy`.

### Checkpoint: Lambda 2 lista

Si ves esto, vas bien:

- la funcion existe
- el codigo ya esta desplegado
- la variable `OUTPUT_BUCKET` apunta al bucket correcto
- ambas Lambdas usan el mismo rol

## 15. Paso 7: darle permisos correctos a las Lambdas

Sin permisos, el codigo no puede leer S3, llamar Bedrock ni usar Polly.

### 15.1 Abrir el rol IAM

1. Entra a la Lambda 1.
2. Ve a `Configuration`.
3. Entra a `Permissions`.
4. En la seccion `Execution role`, da click en el nombre del rol.
5. Eso te abrira IAM en otra pestaña.

### 15.2 Crear una politica inline

Aqui no vamos a desplegar nada con IaC. Solo vas a crear una policy manualmente dentro de la consola de IAM.

1. En IAM, dentro del rol, ve a `Add permissions`.
2. Da click en `Create inline policy`.
3. Selecciona la pestaña `JSON`.
4. Pega este JSON y cambia los nombres de bucket por los tuyos:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ReadInputBucket",
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:ListBucket"
      ],
      "Resource": [
        "arn:aws:s3:::study-podcast-input-TUAPODO",
        "arn:aws:s3:::study-podcast-input-TUAPODO/*"
      ]
    },
    {
      "Sid": "ReadWriteOutputBucket",
      "Effect": "Allow",
      "Action": [
        "s3:GetObject",
        "s3:PutObject",
        "s3:ListBucket"
      ],
      "Resource": [
        "arn:aws:s3:::study-podcast-output-TUAPODO",
        "arn:aws:s3:::study-podcast-output-TUAPODO/*"
      ]
    },
    {
      "Sid": "InvokeBedrockModels",
      "Effect": "Allow",
      "Action": [
        "bedrock:InvokeModel",
        "bedrock:InvokeModelWithResponseStream"
      ],
      "Resource": "*"
    },
    {
      "Sid": "UsePolly",
      "Effect": "Allow",
      "Action": [
        "polly:SynthesizeSpeech"
      ],
      "Resource": "*"
    }
  ]
}
```

5. Da click en `Next`.
6. En nombre de la policy escribe:
   `study-demo-inline-policy`
7. Da click en `Create policy`.

Listo. Como la Lambda 2 usa el mismo rol, ambas funciones ya tendran estos permisos.

### 15.3 Que significa cada permiso

- `s3:GetObject` en el bucket de entrada:
  para que la Lambda 1 lea el PDF o la imagen que subiste.
- `s3:PutObject` en el bucket de salida:
  para que la Lambda 2 guarde el `.mp3` y el `.json`.
- `bedrock:InvokeModel`:
  para que la Lambda 1 pueda pedirle a Bedrock el resumen.
- `polly:SynthesizeSpeech`:
  para que la Lambda 2 convierta texto a audio.

### Checkpoint: permisos correctos

Si ves esto, vas bien:

- el rol tiene una inline policy guardada
- la Lambda 1 puede leer el bucket de entrada
- la Lambda 2 puede escribir en el bucket de salida
- Bedrock y Polly ya no deberian fallar por permiso

## 16. Paso 8: probar la Lambda 1 sola

Haz esto antes de tocar Step Functions. Asi detectas si Bedrock o permisos fallan.

### 16.1 Sube un archivo de prueba

1. Ve a S3.
2. Entra al bucket de entrada.
3. Da click en `Upload`.
4. Elige un PDF pequeno o una imagen.
5. Da click en `Upload`.
6. Copia el nombre exacto del archivo dentro del bucket. Si lo subiste en una carpeta, copia tambien la ruta.

### 16.2 Crear evento de prueba

1. Vuelve a la Lambda 1.
2. Ve a la pestaña `Test`.
3. Da click en `Create new event`.
4. Pon nombre al evento, por ejemplo `manual-s3-test`.
5. Usa como base el archivo `sample_lambda_test_event.json`.
6. Cambia:

- `REPLACE_INPUT_BUCKET_NAME` por el bucket de entrada.
- `samples/tu-archivo.pdf` por la key real de tu archivo.

Ejemplo:

```json
{
  "bucket": "study-podcast-input-jory-demo",
  "key": "mi-apunte.pdf"
}
```

7. Guarda.
8. Da click en `Test`.

### 16.3 Que debes ver

Si todo salio bien, la Lambda devolvera algo parecido a:

- `status: SCRIPT_READY`
- `script: ...`
- `script_characters: ...`

Si falla:

- Revisa que el modelo tenga acceso en Bedrock.
- Revisa que sigas en `us-east-1`.
- Revisa que el archivo no exceda el tamano recomendado.
- Revisa `Monitor` > `View CloudWatch logs`.

### Checkpoint: la IA ya entendio tu archivo

Si ves esto, vas muy bien:

- la salida contiene `SCRIPT_READY`
- hay texto dentro de `script`
- ese texto suena como resumen para audio y no como basura o JSON roto

En un ensayo de charla, aqui puedes decir:

`Hasta aqui, AWS ya entendio el documento y ya me genero el guion del mini podcast.`

## 17. Paso 9: probar la Lambda 2 sola

Ahora vas a tomar el resultado de la Lambda 1 y convertirlo en audio.

1. Copia el JSON de salida de la Lambda 1.
2. Entra a la Lambda 2.
3. Ve a `Test`.
4. Crea un evento nuevo.
5. Pega como evento la salida completa de la Lambda 1.
6. Da click en `Test`.

Si todo salio bien, veras:

- `status: AUDIO_READY`
- `audio_s3_uri`
- `audio_url`
- `metadata_s3_uri`

### 17.1 Verifica en S3

1. Ve al bucket de salida.
2. Debes ver dos carpetas o prefijos:

- `audio/`
- `results/`

3. Dentro de `audio/` estara el archivo `.mp3`.
4. Dentro de `results/` estara un `.json` con toda la metadata y el link temporal.

### Checkpoint: el audio ya existe

Si ves esto, vas bien:

- la salida contiene `AUDIO_READY`
- aparece `audio_url`
- en el bucket de salida ya existe un `.mp3`

Aqui ya puedes confiar en que la parte mas delicada de la demo funciona.

## 18. Paso 10: crear la maquina de estados en Step Functions

Esta es la parte visual bonita de tu charla. Aqui se orquesta todo.

### Importante

Aunque en el repo existe el archivo `state_machine.asl.json`, para esta guia lo vamos a crear visualmente en consola. Ese JSON queda solo como referencia para comparar si quieres revisar despues la definicion final.

### 18.1 Crear la state machine

1. En la barra de busqueda escribe `Step Functions`.
2. Entra a `AWS Step Functions`.
3. Da click en `Create state machine`.
4. Si AWS te ofrece varias opciones, elige `Build visually`, `Workflow Studio` o la opcion equivalente visual.
5. Elige tipo de workflow `Standard`.
6. En nombre escribe:
   `study-demo-pdf-to-podcast`

### 18.2 Agregar el primer paso visualmente

1. En el panel izquierdo busca `Lambda Invoke`.
2. Arrastra ese bloque al lienzo.
3. Da click en el bloque para configurarlo.
4. En el nombre del estado escribe:
   `GeneratePodcastScript`
5. En la Lambda a invocar, selecciona:
   `study-demo-generate-script`
6. Deja la invocacion sincronica, que suele venir por defecto.

### 18.3 Agregar el segundo paso visualmente

1. Vuelve al panel izquierdo.
2. Arrastra otro bloque `Lambda Invoke`.
3. Sueltalo despues del primero para que queden conectados.
4. Da click en ese segundo bloque.
5. En el nombre del estado escribe:
   `GenerateAudio`
6. En la Lambda a invocar, selecciona:
   `study-demo-generate-audio`
7. Deja este bloque como estado final.

### 18.4 Revisa el flujo antes de crear

Tu flujo debe verse asi:

1. `GeneratePodcastScript`
2. `GenerateAudio`

No necesitas agregar estados extra para esta demo.

### 18.5 Crear la state machine

1. Da click en `Next` o `Create`.
2. Cuando AWS te pregunte por permisos, deja que cree el rol automaticamente para Step Functions.
3. Da click en `Create state machine`.

### 18.6 Como verificar que quedo bien

Antes de seguir, entra a la definicion visual y verifica:

1. Hay exactamente dos tareas.
2. La primera llama a `study-demo-generate-script`.
3. La segunda llama a `study-demo-generate-audio`.
4. La segunda termina el flujo.

### Checkpoint: orquestacion lista

Si ves esto, vas bien:

- la state machine existe
- se entiende visualmente
- los dos estados se leen facil en pantalla

Esto importa mucho para la charla, porque Step Functions sera tu mejor recurso visual para explicar el flujo.

## 19. Paso 11: probar Step Functions manualmente

Antes de automatizar con EventBridge, pruebalo manualmente.

1. Entra a tu state machine.
2. Da click en `Start execution`.
3. En el input pega algo como esto:

```json
{
  "bucket": "study-podcast-input-TUAPODO",
  "key": "mi-apunte.pdf"
}
```

4. Da click en `Start execution`.
5. Veras la ejecucion en pantalla.
6. Deben ponerse en verde:

- `GeneratePodcastScript`
- `GenerateAudio`

7. Abre el output final.
8. Copia el valor de `audio_url`.
9. Pegalo en una pestaña nueva del navegador.
10. Debe reproducirse o descargarse el audio.

### Checkpoint: flujo manual completo

Si ves esto, vas excelente:

- pudiste arrancar Step Functions manualmente
- ambos estados terminaron en verde
- el link reproduce audio real

Si esto funciona, ya tienes una demo funcional aunque EventBridge aun no este conectado.

## 20. Paso 12: automatizar con EventBridge

Esto hara que ya no tengas que abrir Step Functions manualmente. Solo subiras el archivo a S3 y el flujo arrancara solo.

### 20.1 Crear la regla

1. En la barra de busqueda escribe `EventBridge`.
2. Entra a `Amazon EventBridge`.
3. En el menu izquierdo entra a `Rules`.
4. Da click en `Create rule`.
5. En `Name` escribe:
   `study-demo-start-on-s3-upload`
6. En `Description` puedes poner:
   `Start Step Functions when a file is uploaded to the input bucket`
7. En `Event bus` deja `default`.
8. En `Rule type` elige que se base en un `Event pattern`.

### 20.2 Configurar el patron del evento

Aqui tambien lo haremos desde consola. El archivo `eventbridge_rule_pattern.json` solo te sirve como referencia para comparar.

1. Busca la opcion para usar `Custom pattern (JSON editor)` o equivalente.
2. Pega este patron y cambia el bucket por el tuyo.

El patron debe quedar asi:

```json
{
  "source": ["aws.s3"],
  "detail-type": ["Object Created"],
  "detail": {
    "bucket": {
      "name": ["study-podcast-input-TUAPODO"]
    }
  }
}
```

### 20.3 Elegir el target

1. En la parte de `Target`, elige `Step Functions state machine`.
2. Selecciona tu state machine `study-demo-pdf-to-podcast`.
3. En el input del target, deja pasar el evento completo, sin transformarlo.
4. Si EventBridge te pide permisos, deja que cree el rol automaticamente.
5. Da click en `Create rule`.

### 20.4 Como verificar que la regla quedo bien

1. Revisa que el estado de la regla sea `Enabled`.
2. Revisa que el bucket en el patron sea exactamente tu bucket de entrada.
3. Revisa que el target sea tu state machine correcta.

### Checkpoint: automatizacion lista

Si ves esto, vas bien:

- al subir un archivo ya no tendras que arrancar Step Functions a mano
- EventBridge ya sabe escuchar el bucket correcto
- la regla apunta al flujo correcto

## 21. Paso 13: prueba end to end de la demo real

Aqui ya veras el flujo real completo.

1. Ve al bucket de entrada en S3.
2. Da click en `Upload`.
3. Sube tu PDF o imagen.
4. Espera unos segundos.
5. Ve a Step Functions.
6. Abre la state machine.
7. En `Executions`, busca la nueva ejecucion.
8. Abrela.
9. Espera a que termine.
10. Abre el output final.
11. Copia el valor de `audio_url`.
12. Pega ese link en tu navegador o compartelo a tu celular.
13. Da play al audio.

### Checkpoint: demo final lista para escenario

Si ves esto, ya estas para presentarlo:

- subes archivo a S3
- aparece una nueva ejecucion automaticamente
- la ejecucion termina en verde
- el audio se reproduce

Ese es el momento en el que tu demo ya no es solo una arquitectura; ya es una experiencia.

## 22. Como usarlo exactamente durante la charla

Te dejo una secuencia simple para que la demo sea clara y no te enredes.

### 22.1 Antes de subir al escenario

1. Ten ya abierta la consola de AWS.
2. Ten ya abierta la state machine.
3. Ten ya abierto S3 input bucket.
4. Ten un PDF pequeno listo en tu escritorio.
5. Ten tu celular contigo.
6. Ten WhatsApp Web o AirDrop o Telegram abierto, por si quieres mandarte el link rapido.

### 22.2 Guion sugerido de demo en vivo

Puedes decir algo como:

1. "Tengo aqui un material de estudio pesado."
2. "Lo voy a subir a S3, que es almacenamiento en AWS."
3. "Ese upload dispara automaticamente EventBridge."
4. "EventBridge arranca Step Functions, que es mi orquestador."
5. "La primera Lambda usa Bedrock con Claude para entender el contenido y crear un mini podcast."
6. "La segunda Lambda usa Polly para convertir ese resumen a voz."
7. "Y el audio se guarda otra vez en S3."

Luego:

1. Sube el archivo.
2. Cambia a Step Functions.
3. Muestra los estados en verde.
4. Abre el output.
5. Copia `audio_url`.
6. Abre el link en tu celular.
7. Reproduce unos segundos.

### Version corta de narrativa para decir en vivo

Si quieres algo muy simple y natural, puedes decir esto:

1. `Subo mi material a S3.`
2. `Ese evento dispara automaticamente el flujo.`
3. `Step Functions coordina el proceso completo.`
4. `Bedrock entiende el documento y lo resume como un mini podcast.`
5. `Polly convierte ese guion en audio.`
6. `El resultado vuelve a S3 y lo puedo escuchar al instante.`

### Donde conviene pausar en la presentacion

- Pausa 1:
  cuando subes el archivo, para explicar que S3 es el punto de entrada.
- Pausa 2:
  cuando muestras Step Functions, para explicar la orquestacion.
- Pausa 3:
  cuando reproduces el audio, para cerrar con el valor para el usuario.

## 23. Que NO deberias hacer en vivo

1. No subas un PDF gigantesco de ultima hora.
2. No cambies la region en medio de la demo.
3. No dependas de un archivo descargado desde internet en ese momento.
4. No esperes a descubrir permisos rotos el dia del evento.
5. No improvises el ARN o nombres de buckets.

## 24. Como revisar errores si algo falla

### 24.1 Si falla al generar el guion

Revisa:

1. `Amazon Bedrock` > `Model access`.
2. Que el modelo este habilitado.
3. CloudWatch logs de la Lambda `study-demo-generate-script`.
4. Que el archivo sea PDF, JPG, JPEG, PNG o WEBP.
5. Que el tamano del archivo no sea demasiado grande.

### 24.2 Si falla al generar el audio

Revisa:

1. CloudWatch logs de `study-demo-generate-audio`.
2. Que la variable `OUTPUT_BUCKET` sea correcta.
3. Que la voz `Mia` exista en `us-east-1`.
4. Que el rol IAM tenga permiso `polly:SynthesizeSpeech`.

### 24.3 Si no arranca automatico al subir a S3

Revisa:

1. Que activaste EventBridge dentro del bucket de entrada.
2. Que ya pasaron unos minutos desde que lo activaste.
3. Que la regla de EventBridge apunta a la state machine correcta.
4. Que el patron del evento tiene el nombre correcto del bucket.

## 25. Checklist de ensayo final

Haz este checklist el dia antes de la charla y otra vez unas horas antes:

1. Estoy en `us-east-1`.
2. Bedrock tiene acceso al modelo correcto.
3. Tengo un PDF pequeno de respaldo.
4. Tengo una imagen JPG de respaldo.
5. Puedo ejecutar la Lambda 1 sola y devuelve `SCRIPT_READY`.
6. Puedo ejecutar la Lambda 2 sola y devuelve `AUDIO_READY`.
7. Puedo correr Step Functions manualmente y termina en verde.
8. Puedo subir a S3 y el flujo arranca automatico.
9. El audio se reproduce desde navegador y desde celular.
10. Ya ensaye la explicacion en voz alta al menos una vez.

## 26. Como borrar todo al final

Haz esto cuando ya no necesites la demo. El orden importa.

### 26.1 Borra objetos de S3

1. Ve al bucket de entrada.
2. Selecciona todos los archivos.
3. Da click en `Delete`.
4. Escribe `permanently delete` si AWS te lo pide.
5. Repite en el bucket de salida.
6. Asegurate de borrar tambien los archivos dentro de `audio/` y `results/`.

### 26.2 Borra la regla de EventBridge

1. Ve a `Amazon EventBridge`.
2. Entra a `Rules`.
3. Selecciona `study-demo-start-on-s3-upload`.
4. Da click en `Delete`.

### 26.3 Borra la state machine

1. Ve a `AWS Step Functions`.
2. Entra a tu state machine.
3. Busca la opcion `Delete state machine`.
4. Confirma.

### 26.4 Borra las Lambdas

1. Ve a `AWS Lambda`.
2. Entra a `study-demo-generate-script`.
3. `Actions` > `Delete function`.
4. Confirma.
5. Repite con `study-demo-generate-audio`.

### 26.5 Borra los buckets

Recuerda: un bucket no se puede borrar si aun tiene objetos.

1. Ve a S3.
2. Selecciona el bucket de entrada.
3. Da click en `Delete`.
4. Escribe el nombre del bucket para confirmar.
5. Repite con el bucket de salida.

### 26.6 Borra el rol de IAM si quieres dejar limpio

1. Ve a IAM.
2. Entra a `Roles`.
3. Busca el rol que usaban las Lambdas.
4. Verifica que ya no este asociado a ninguna Lambda.
5. Borralo.

## 27. Brainstorming: cosas que tal vez te conviene decidir antes de la charla

Estas son preguntas importantes. No bloquean la demo base, pero si cambian mucho el resultado:

1. `Tus PDFs reales son nativos o escaneados?`
   Si son escaneados, el servicio esencial que te falta es `Amazon Textract`.

2. `Quieres que el audio salga solo por link temporal o quieres una experiencia mas wow en celular?`
   Si quieres mas wow, podemos agregar una salida mas amigable, por ejemplo una pagina sencilla o un QR.

3. `Quieres mantenerlo 100 por ciento serverless y simple, o quieres mostrar mas servicios aunque sea mas fragil?`
   Simple es mejor para una charla nivel 100.

4. `Quieres demo en espanol mexicano o espanol neutral?`
   Ahorita la voz es `Mia` en `es-MX`.

5. `Tu archivo de demo sera PDF o foto de apuntes?`
   Mi recomendacion es llevar ambos y usar el que mejor salga en el ensayo final.

## 28. Mi recomendacion tecnica para tu charla

Para una charla de 30 minutos nivel 100, yo haria esto:

1. Demo principal con un PDF pequeno nativo.
2. Demo secundaria de respaldo con una foto JPG.
3. Explicar que la arquitectura puede crecer con Textract para documentos escaneados y mas grandes.
4. Mostrar Step Functions porque da visual y hace que el flujo se entienda rapido.
5. No meter mas servicios de los necesarios en el demo en vivo.

## 29. Siguiente paso recomendado

Tu siguiente paso ideal es este:

1. Sigue esta guia una vez completa.
2. Haz una prueba real.
3. Si quieres, en el siguiente turno te ayudo a hacer una version 2 con una de estas tres opciones:

- `Version Textract` para PDFs escaneados
- `Version QR` para abrir el audio en el celular mas facil
- `Version Ia con tono mas podcast` ajustando mejor el prompt y la voz
