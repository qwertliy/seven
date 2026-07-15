from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    source_mysql_url: str = Field(
        default="mysql+pymysql://root:asdasd@127.0.0.1:3306/jh-sx?charset=utf8mb4",
        alias="SOURCE_MYSQL_URL",
    )
    target_postgres_url: str = Field(
        default="postgresql+psycopg://mazhaolin:postgres123456@47.109.153.40:5432/jh_edu_prod",
        alias="TARGET_POSTGRES_URL",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
