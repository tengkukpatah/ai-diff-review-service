from dotenv import load_dotenv
import os

load_dotenv()

class Settings:
    API_TOKEN = os.getenv("API_TOKEN", "super-secret-token")
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./review.db")
    DEFAULT_PROVIDER = os.getenv("DEFAULT_PROVIDER", "mock")

settings = Settings()