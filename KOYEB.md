# Koyeb Deployment Guide

SpinForge AI is ready for Koyeb Docker deployment.

## Recommended Deployment Type

Use Dockerfile deployment. This is recommended because video generation requires FFmpeg and OpenCV runtime libraries.

## Docker Configuration

```text
Dockerfile location: Dockerfile
Entrypoint override: leave empty
Command override: leave empty
Target override: leave empty
Work directory override: leave empty
Service type: Web Service
Port: 8000
```

The container starts with:

```bash
gunicorn app:app --config gunicorn.conf.py
```

## Environment Variables

```text
FLASK_ENV=production
SECRET_KEY=change-this-random-secret
MAX_UPLOAD_MB=25
OUTPUT_RETENTION_HOURS=6
GENERATION_WORKERS=1
PORT=8000
```

## Health Check

Koyeb can check:

```text
/health
```

Expected response:

```json
{
  "status": "ok",
  "service": "spinforge-ai"
}
```

## Post-Deploy Test URLs

```text
/health
/tools/image-to-360-spin-video
```

## Storage Note

Koyeb storage is ephemeral. Uploaded and generated files may disappear after restarts or redeploys.

For persistent production output storage, connect S3-compatible storage such as Cloudflare R2.

## Local Docker Test

```bash
docker build -t spinforge-ai .
docker run -p 8000:8000 --env PORT=8000 spinforge-ai
```

Then open:

```text
http://localhost:8000/health
http://localhost:8000/tools/image-to-360-spin-video
```
