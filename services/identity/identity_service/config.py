"""Cấu hình identity-service (biến môi trường). Không có giá trị bí mật mặc định."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    database_url: str = "sqlite:///./identity_dev.db"
    redis_url: str = ""                      # rỗng ⇒ không chạy relay outbox (test)
    jwt_key_dir: str = "./keys"              # nơi giữ khoá RS256 (volume trong Docker); chưa có ⇒ sinh một lần
    jwt_kid: str = "identity-1"
    jwt_expires_min: int = 480
    service_token_expires_min: int = 10
    bcrypt_rounds: int = 12


settings = Settings()
