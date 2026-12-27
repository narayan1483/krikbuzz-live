import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DB_PATH = os.getenv("DB_PATH", str(ROOT / "data" / "krikbuzz.db"))
JWT_SECRET = os.getenv("JWT_SECRET", "")
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
BALL_INTERVAL = max(0.1, min(3.0, float(os.getenv("BALL_INTERVAL", "2.5"))))
AUTO_SIMULATE = os.getenv("AUTO_SIMULATE", "true").lower() == "true"
OVERS = max(2, min(20, int(os.getenv("MATCH_OVERS", "5"))))
AI_API_KEY = os.getenv("AI_API_KEY") or os.getenv("GEMINI_API_KEY") or ""
AI_BASE_URL = os.getenv("AI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/")
AI_MODEL = os.getenv("AI_MODEL", "gemini-3.5-flash-lite")
AI_TIMEOUT = float(os.getenv("AI_TIMEOUT", "8"))
AI_RPM_LIMIT = max(1, int(os.getenv("AI_RPM_LIMIT", "12")))
AI_RESERVED_RPM = max(0, min(AI_RPM_LIMIT - 1, int(os.getenv("AI_RESERVED_RPM", "5"))))
AI_RPD_LIMIT = max(0, int(os.getenv("AI_RPD_LIMIT", "450")))
AI_RESERVED_RPD = max(0, min(max(0, AI_RPD_LIMIT - 1), int(os.getenv("AI_RESERVED_RPD", "150")))) if AI_RPD_LIMIT else 0
AI_BATCH_SIZE = max(1, min(12, int(os.getenv("AI_BATCH_SIZE", "6"))))
AI_BATCH_WINDOW = max(1.0, min(30.0, float(os.getenv("AI_BATCH_WINDOW", "15.0"))))
CORS_ORIGINS = [s.strip() for s in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if s.strip()]
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", str(ROOT / "frontend" / "dist")))
