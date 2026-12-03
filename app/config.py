from dotenv import load_dotenv
import os

load_dotenv()

mysqlurl = os.getenv("MYSQL_URL")

ALLOWED_EXTENSIONS = [".pdf", ".txt"]
MAX_FILE_SIZE_MB = 10
UPLOAD_DIR = "UPLOAD_DIR"

Gemini_ai_api_key = os.getenv("Gemini_ai")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:latest")