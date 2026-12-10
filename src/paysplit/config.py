"""Application configuration and local environment loading."""

from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"

# Existing platform environment variables take precedence over .env.
load_dotenv(dotenv_path=ENV_FILE, override=False)
