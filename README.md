# CMS BlogDev API 2

Servicio interno de construcción y activación para CMS BlogDev. API 1 crea las órdenes; API 2 conserva los artefactos privados, construye Astro y activa únicamente el artefacto autorizado.

## Instalación local

1. Cree un entorno virtual con Python 3.11 o superior.
2. Instale dependencias: `py -m pip install -e ".[test]"`.
3. Copie `.env.example` a `.env` y sustituya todos los valores de ejemplo por secretos locales nuevos. No reutilice ni copie credenciales de API 1.
4. Cree una base PostgreSQL exclusiva para API 2 y aplique `py -m alembic upgrade head`.
5. Instale Astro: `npm install --prefix astro`.
6. Inicie FastAPI con `py -m uvicorn app.main:app --reload`.
7. En otra terminal ejecute los workers continuos con `py -m app.worker` y `py -m app.deployment_worker`. Para diagnóstico de una sola orden use `--once`.
8. Ejecute pruebas con `py -m pytest`.

`.env.example` contiene variables de ejemplo para PostgreSQL, almacenamiento privado, servicio API 1 y Vercel. Cada entrada de `API2_SITE_CONFIGS` debe declarar su propio `vercel_project_id` y `vercel_target_url` HTTPS; no hay destino global. `API2_VERCEL_TOKEN` es exclusivo de Vercel, de privilegio mínimo, y nunca se expone al navegador.

## Operación

Todas las rutas salvo `/health` requieren `Authorization: Bearer <API2_SERVICE_TOKEN>`. Los POST de generación y despliegue son idempotentes por identificador recibido desde API 1: una repetición con el mismo cuerpo devuelve `200`; un cuerpo diferente devuelve `409`.

El worker de despliegue comprueba `GET /interno/despliegues/{orden_id}/autorizacion` inmediatamente antes de llamar a Vercel y exige igualdad de orden, sitio, revisión y artefacto. Solo activa artefactos `GENERADA` y serializa activaciones por sitio. Al guardar un ID externo, las ejecuciones posteriores consultan Vercel hasta `READY`; no emiten otro POST.

Un timeout, fallo de red o 5xx durante el POST de Vercel deja la orden en `EN_PROCESO`, sin callback terminal y sin liberar el bloqueo editorial de API 1. Como el proveedor podría haber aceptado la solicitud, el worker no vuelve a enviar el POST: requiere reconciliación operativa manual si no se conoce el ID externo. Un estado externo conocido que no sea terminal se reconcilia antes de realizar cualquier acción. Los workers renuevan el lease con fencing durante llamadas externas y conservan el lease hasta confirmar el callback terminal. Los callbacks se envían solo después de persistir un resultado terminal.

## Limitaciones

No se realizó ningún despliegue real ni se usaron credenciales reales. El adaptador HTTP se cubre con `httpx.MockTransport`; antes de producción se debe validar la carga de archivos, alias y permisos contra un proyecto Vercel de prueba autorizado. La carga inline está limitada localmente a 4 MiB por archivo y 45 MiB por artefacto; una carga mayor falla de forma explícita hasta disponer de un flujo SHA validado. API 2 no libera bloqueos editoriales: API 1 lo hace únicamente con callback terminal inequívoco.
