from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
CORPUS_DIR = DATA_DIR / "corpus"
ARTIFACTS_DIR = ROOT / "artifacts"
DB_PATH = DATA_DIR / "commune_cases.sqlite3"
INDEX_PATH = DATA_DIR / ".vector_index.json"

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11435").rstrip("/")
CHAT_MODEL = os.environ.get("OLLAMA_CHAT_MODEL", "qwen3:4b-instruct")
VISION_MODEL = os.environ.get("OLLAMA_VISION_MODEL", "qwen3-vl:4b")
EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")
TEMPERATURE = float(os.environ.get("OLLAMA_TEMPERATURE", "0"))
MAX_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_TEXT_CHARS = 8000
