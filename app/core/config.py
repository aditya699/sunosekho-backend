from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    Uses pydantic for validation and type safety.
    """

    # App Configuration
    APPNAME: str = "sunosekho"
    APP_VERSION: str = "1.0.0"
    DEV_MODE: bool = False
    ENVIRONMENT: str = "development"
    ADMIN_SECRET: str = ""

    @property
    def APP_NAME(self) -> str:
        """Alias for APPNAME for backward compatibility."""
        return self.APPNAME

    # MongoDB Configuration
    MONGO_URI: str
    MONGO_DB_NAME: str = "sunosekho"

    # JWT Configuration
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 43200  # 30 days
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # MSG91 OTP Configuration
    MSG91_AUTH_KEY: str
    MSG91_TEMPLATE_ID: str = "69913295565ea44c88765544"
    MSG91_SENDER_ID: str = "ADBHOR"
    MSG91_OTP_EXPIRY: int = 10  # minutes
    MSG91_OTP_LENGTH: int = 6

    # Razorpay Configuration
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""
    PRO_PLAN_PRICE: int = 99  # Price in rupees
    PRO_PLAN_DURATION_DAYS: int = 30

    # OpenAI Configuration
    OPENAI_API_KEY: str

    # Azure Document Intelligence
    AZURE_DOCUMENT_INT: str
    AZURE_DOCUMENT_ENDPOINT: str

    # Azure Blob Storage
    BLOB_KEY: str
    BLOB_ACCOUNT_NAME: str
    BLOB_CONTAINER: str

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


# Create a global settings instance
settings = Settings()
