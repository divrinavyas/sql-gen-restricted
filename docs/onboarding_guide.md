# Onboarding Guide: Cockpit GenAI Restricted Query Service
---

## 1. Project Introduction
Cockpit GenAI Restricted Query Service is a FastAPI-based backend enabling natural language analytics for PepsiCo's Cockpit platform. It integrates LLMs, SQL orchestration, and strict security to deliver business insights from enterprise data sources.

---

## 2. Prerequisites
- **Knowledge:** Python 3.10+, FastAPI, REST APIs, Docker, basic SQL
- **Tools:**
  - Python 3.10+
  - Docker
  - Git
  - VS Code (recommended)
  - Access to Azure Key Vault (for secrets)
  - MongoDB and Redis (for chat history)

---

## 3. Development Environment Setup
1. **Clone the repository:**
   ```sh
   git clone <repo-url>
   cd pep-fpa-cockpit-genai-rstrct-query
   ```
2. **Create and activate a virtual environment:**
   ```sh
   python -m venv venv
   .\venv\Scripts\activate  # Windows
   # or
   source venv/bin/activate  # Linux/Mac
   ```
3. **Install dependencies:**
   ```sh
   pip install -r requirements.txt
   ```
4. **Set up environment variables:**
   - Copy `.env.example` to `.env` (if available) and fill in required values.
   - Ensure you have access to Azure Key Vault for secrets.
5. **(Optional) Start MongoDB and Redis locally** if not using cloud services.

---

## 4. Code Structure Overview
- `run.py`: App entrypoint
- `app/routers/`: API endpoints (queries, chat_history, sdvs)
- `app/services/`: Business logic (query, SDVS, LLM, etc.)
- `app/models/`: Pydantic schemas
- `app/config/`: App configuration
- `app/utils/`: Utilities (logging, key vault, dataframe ops)
- `tests/`: Test suite
- `docs/`: Documentation

---

## 5. Getting Started
1. **Run the application locally:**
   ```sh
   uvicorn run:app --reload --port 8080
   ```
2. **Check health:**
   - Visit `http://localhost:8080/alive_check` for a health check.
3. **Try an API call:**
   - Use Postman or curl to POST to `/api/v2/execute_query` with required headers and payload.

---

## 6. Key Concepts
- **Natural Language Querying:** Converts business questions to SQL, runs queries, and summarizes results.
- **LLM Orchestration:** Uses Llama for prompt-based summarization.
- **SDVS Service:** Syncs schema/domain/glossary between SQL and knowledge graph.
- **Authentication:** All endpoints require bearer token and user email.
- **Chat History:** Stored in MongoDB/Redis for conversation context.

---

## 7. Common Tasks
- **Add a new API endpoint:** Create a new router in `app/routers/` and register it in `run.py`.
- **Update a schema:** Edit the relevant Pydantic model in `app/models/`.
- **Change configuration:** Update environment variables or `app/config/app_config.py`.
- **Debug logs:** Check logs in the `logs/` directory or console output.

---

## 8. Testing Guidelines
- **Run tests:**
   ```sh
   pytest
   ```
- **Add new tests:** Place them in `tests/` and follow existing patterns.
- **Test coverage:** Ensure new features are covered by tests.

---

## 9. Deployment Process
- **Build Docker image:**
   ```sh
   docker build -t cockpit-genai-query .
   ```
- **Run container:**
   ```sh
   docker run -p 8080:8080 --env-file .env cockpit-genai-query
   ```
- **Production:** Deployed via CI/CD pipeline, using Azure Key Vault for secrets.

---

## 10. Team Practices
- **Code reviews:** All changes require PR and review.
- **Git workflow:** Feature branches, squash merges, clear commit messages.
- **Linting:** Use `black` and `flake8` for code style.
- **Documentation:** Update docs for any new features or changes.

---

## 11. Troubleshooting
- **App won't start:** Check environment variables and secrets.
- **Auth errors:** Ensure valid bearer token and user email.
- **Database issues:** Verify MongoDB/Redis are running and accessible.
- **LLM errors:** Check API keys and network connectivity.
- **Logs:** Review logs in `logs/` or console for error details.

---

## 12. Resources
- [FastAPI Docs](https://fastapi.tiangolo.com/)
- [Pydantic Docs](https://docs.pydantic.dev/)
- [Azure Key Vault](https://learn.microsoft.com/en-us/azure/key-vault/)
- See `docs/` folder for API, architecture, and configuration docs.

---

Welcome to the team! If you follow this guide, you should be productive within your first week.
