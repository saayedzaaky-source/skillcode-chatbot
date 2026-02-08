"""
Configuration file for SkillCode GPT
"""

import os
from datetime import timedelta

# Flask Configuration
DEBUG = True
SECRET_KEY = 'your-secret-key-change-in-production'

# Session Configuration
SESSION_TYPE = 'filesystem'
SESSION_PERMANENT = False
PERMANENT_SESSION_LIFETIME = timedelta(days=7)

# Database Configuration
# DATABASE_URL is used for PostgreSQL (Render/Heroku)
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# Oracle specific settings (Local development)
DB_USER = os.environ.get("DB_USER", "help_me")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "password")
DB_DSN = os.environ.get("DB_DSN", "localhost:1521/xe")
DB_CLIENT_DIR = os.environ.get("DB_CLIENT_DIR", r"C:\oraclexe\app\oracle\instantclient_23_0")
DB_WALLET_PATH = os.environ.get("DB_WALLET_PATH", "")
DB_WALLET_PASSWORD = os.environ.get("DB_WALLET_PASSWORD", "")

# Book Upload Configuration
BOOKS_FOLDER = os.environ.get("BOOKS_FOLDER", os.path.join(os.getcwd(), "books"))
UPLOAD_SCHEDULE_HOUR = 2  # 2:00 AM daily

# Grok API Configuration
GROK_API_KEY = os.environ.get("GROK_API_KEY", "")
GROK_BASE_URL = "https://api.groq.com/openai/v1"
GROK_MODEL = "llama-3.1-8b-instant"

# App Settings
APP_NAME = "SkillCode GPT"
APP_VERSION = "1.0.0"
MAX_BOOKS_PER_SEARCH = 3
CONVERSATION_LIMIT = 3
