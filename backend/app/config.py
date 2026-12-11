from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = \"DriftGuard\"
    debug: bool = False

    database_url: str = \"postgresql+psycopg://driftguard:driftguard@localhost:5432/driftguard\"
    redis_url: str = \"redis://localhost:6379/0\"

    jwt_secret: str = \"change-me\"
    jwt_algorithm: str = \"HS256\"
    jwt_expire_minutes: int = 1440

    cors_origins: str = \"http://localhost:3000,http://localhost:5173\"

    smtp_host: str = \"mailhog\"
    smtp_port: int = 1025
    smtp_user: str = \"\"
    smtp_password: str = \"\"
    smtp_from: str = \"driftguard@localhost\"
    smtp_use_tls: bool = False

    default_window_size: int = 500
    default_check_interval_minutes: int = 5
    data_retention_days: int = 90

    rate_limit_per_minute: int = 600

    model_config = SettingsConfigDict(env_file=\".env\", env_file_encoding=\"utf-8\", extra=\"ignore\")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(\",\") if o.strip()]


settings = Settings()
