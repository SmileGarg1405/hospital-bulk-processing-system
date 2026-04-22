from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    hospital_api_base_url: str = "https://hospital-directory.onrender.com"
    max_csv_rows: int = 20
    max_concurrent_requests: int = 5
    request_timeout: int = 30

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
