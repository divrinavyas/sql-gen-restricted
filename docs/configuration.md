# Configuration Documentation

## Overview
This document details all configuration options, environment variables, and security settings for the Cockpit GenAI Restricted Query Service. Proper configuration is essential for secure, reliable, and environment-specific deployments.

---

## Environment Variables
- `KEYVAULT_ENV`: Azure Key Vault environment prefix (e.g., `CGPT-DEV-`, `CGPT-QA-`, `CGPT-PROD-`)
- `PYTHONPATH`: Python module path (default: `.`)
- `LOG_LEVEL`: Logging level (default: `INFO`)
- `MONGODB_URI`: MongoDB connection string (managed via Azure Key Vault)
- `REDIS_URL`: Redis connection string (managed via Azure Key Vault)
- `QA_BACKEND_HOSTNAME`: Backend API hostname for query processing
- `SQL_EXEC_HOSTNAME`: Hostname for SQL execution APIs
- `AZURE_STORAGE_CONNECTION_STRING`: Azure Storage credentials (managed via Key Vault)

---

## Configuration Files
- `app/config/app_config.py`: Centralizes app configuration, logging, and CORS setup.
- `requirements.txt`: Python dependencies.
- `Dockerfile`: Production deployment configuration, non-root user, environment-based config.
- `.env` (optional for local dev): Local environment variable overrides.

---

## Configuration Options
- **App Title/Version**: Set in `app_config.py`.
- **CORS**: Configured to allow all origins by default; restrict in production as needed.
- **Logging**: External library log levels set to `ERROR` for clarity; app log level via `LOG_LEVEL`.
- **Health Check**: `/alive_check` endpoint for service monitoring.

---

## Security-Related Configurations
- **Secrets Management**: All sensitive credentials (DB, storage, API keys) are stored in Azure Key Vault and loaded at runtime.
- **Authentication**: All endpoints require bearer token and user email headers.
- **No secrets in codebase**: Never hardcode secrets; always use environment variables or Key Vault.

---

## Environment-Specific Settings
- **Development**: Docs and ReDoc enabled, debug logging.
- **Production**: Docs/Redoc disabled, stricter CORS, non-root user, secure secrets.
- **QA**: Mirrors production with test endpoints enabled.

---

## Example `.env` for Local Development
```
KEYVAULT_ENV=CGPT-DEV-
LOG_LEVEL=DEBUG
QA_BACKEND_HOSTNAME=https://dev-backend.example.com
SQL_EXEC_HOSTNAME=https://dev-sql.example.com
```

---

## Configuration Validation
- All required environment variables must be set at startup.
- App will fail to start if critical secrets are missing.
- CORS and logging are validated at app startup.

---
_Last updated: July 7, 2025_
