# Security Policy

## Supported Versions

The `main` branch receives security updates.

## Reporting a Vulnerability

Please report security issues privately through the GitHub organization contact channels.

Do not open public issues for sensitive vulnerabilities.

## Security Notes

- Do not expose `SECRET_KEY`.
- Do not commit `.env` files.
- Validate uploads before processing.
- Keep upload size limits enabled.
- Run the app behind a production WSGI server and HTTPS reverse proxy.
- Regularly clean temporary upload and output folders.
