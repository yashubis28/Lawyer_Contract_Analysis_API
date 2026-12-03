# Lawyer Contract Analysis API

FastAPI service that accepts PDF/TXT contracts, extracts their text, and
generates a structured contract analysis. Gemini is tried first when an API
key is configured; if Gemini fails, the service uses a local Ollama model.

The analysis is informational and is not a substitute for advice from a
qualified lawyer.

## Analysis flow

1. Upload a PDF or TXT file with `POST /contract/upload`.
2. The API checks the extension and 10 MB size limit, saves the file under
   `UPLOAD_DIR/`, and extracts its text.
3. The extracted text and basic file details are saved as a contract record in
   MySQL. The upload response contains the new contract ID.
4. Start analysis with `POST /analysis/analyse/{contract_id}`.
5. The route loads the contract from MySQL and passes its text to
   `analyze_contract`.
6. If `Gemini_ai` is set, the service sends up to the first 15,000 characters
   to Gemini. The Gemini HTTP client has a 30-second timeout and automatic SDK
   retries disabled.
7. If Gemini fails or its response is invalid, the service logs the failure
   type and sends the contract to the configured Ollama model instead. If no
   Gemini API key is configured, it goes directly to Ollama.
8. Ollama receives a compact analysis prompt and streams its response
   internally from the local Ollama HTTP API. The service collects the stream,
   parses the JSON, and validates the result against the analysis models.
9. Only a valid result is saved in the `analyses` table. The API then returns
   the saved analysis. If neither provider returns a valid result, the route
   responds with HTTP 503 and does not save a partial analysis.

The Ollama stream is consumed by the backend; it is **not** streamed directly
to the browser. The analysis endpoint responds after the provider finishes and
the result has been saved. Ollama's read timeout is 300 seconds. The Ollama
request uses an 8,192-token context, a maximum of 900 generated tokens, and a
low temperature to keep the fallback response bounded.

### Flowchart

```mermaid
flowchart TD
    A["Upload PDF/TXT<br/>POST /contract/upload"] --> B{"File type valid<br/>and size <= 10 MB?"}
    B -- No --> E400["Return HTTP 400"]
    B -- Yes --> C["Save file and extract text"]
    C --> D["Save contract in MySQL<br/>Return contract ID"]
    D --> F["Request analysis<br/>POST /analysis/analyse/{contract_id}"]
    F --> G{"Contract exists<br/>and has text?"}
    G -- No --> E404["Return HTTP 404 or 400"]
    G -- Yes --> H{"Gemini API key<br/>configured?"}
    H -- Yes --> I["Send prompt to Gemini<br/>30-second timeout"]
    I --> J{"Gemini response<br/>valid JSON and schema?"}
    J -- Yes --> M["Build validated analysis result"]
    J -- No --> K["Log Gemini failure"]
    H -- No --> L["Skip Gemini"]
    K --> N["Send compact prompt to Ollama"]
    L --> N
    N --> O["Collect streamed JSON response<br/>up to 300-second read timeout"]
    O --> P{"Ollama response<br/>valid JSON and schema?"}
    P -- Yes --> M
    P -- No --> E503["Return HTTP 503<br/>Do not save analysis"]
    M --> Q["Save analysis in MySQL"]
    Q --> R["Return saved analysis"]
```

## Requirements

- Python 3.11 or a compatible version
- MySQL 8 (or the provided Docker Compose service)
- Ollama running locally, with the selected model downloaded
- Gemini API key is optional; Ollama can run without it

The default Ollama settings are:

| Setting | Default |
| --- | --- |
| Base URL | `http://127.0.0.1:11434` |
| Model | `llama3.2:latest` |

Copy `.env.example` to `.env` and set your local configuration:

```text
MYSQL_URL=mysql+pymysql://myuser:mypassword@127.0.0.1:3307/mydatabase
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.2:latest
Gemini_ai=your_gemini_api_key
```

The MySQL URL above matches the local-only credentials in `docker-compose.yml`.
Change both configurations together if you use different database credentials.
Keep real API keys and `.env` files private; `.gitignore` excludes them from
version control. `UPLOAD_DIR/` contains uploaded contract documents and is also
excluded.

## Setup on Windows

From the project directory, create and activate a virtual environment, then
install dependencies:

```powershell
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Start the MySQL service using Docker Compose:

```powershell
docker compose up -d mysql
```

Install/start Ollama if needed, then pull the configured model:

```powershell
ollama pull llama3.2:latest
ollama list
```

Copy the example configuration and edit it as needed:

```powershell
Copy-Item .env.example .env
```

Set `Gemini_ai` in `.env` if you want to use Gemini; leave it blank to use
Ollama directly. The default `MYSQL_URL` is configured for the local Compose
database.

Start the API:

```powershell
uvicorn app.main:app --reload
```

On startup, the application creates the SQLModel tables if they do not exist.
Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/contract/upload` | Upload a PDF/TXT contract and extract its text |
| `GET` | `/contract/contracts` | List uploaded contracts |
| `GET` | `/contract/{contract_id}` | Get one contract and its extracted text |
| `POST` | `/analysis/analyse/{contract_id}` | Analyze a contract and save the result |
| `GET` | `/analysis/{analysis_id}` | Get one saved analysis |
| `GET` | `/analysis/` | List saved analyses |
| `GET` | `/analysis/contract/{contract_id}` | List analyses for one contract |

### Example requests

Upload a contract (replace the file path with your PDF or TXT):

```powershell
curl.exe -X POST "http://127.0.0.1:8000/contract/upload" `
  -F "file=@C:\path\to\contract.pdf"
```

Analyze the contract using the `id` returned by the upload:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/analysis/analyse/1"
```

## Troubleshooting

- **HTTP 429 from Gemini:** Gemini rate limit/quota was reached. The service
  falls back to Ollama; wait for quota to reset if Gemini continues to fail.
- **HTTP 503 from analysis:** Both Gemini and Ollama failed, timed out, or
  returned invalid data. Check the API terminal logs and confirm Ollama is
  running and the configured model is present in `ollama list`.
- **Ollama timeout:** Local inference speed depends on available CPU/GPU and
  model size. A larger contract or slower machine can take longer. The fallback
  analyzes at most 15,000 characters and limits generated output.
- **Changes to environment settings:** Restart FastAPI after changing `.env` or
  Python code so the running process reloads the settings.
