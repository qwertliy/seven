from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = Field(default="local", alias="APP_ENV")
    app_name: str = Field(default="jh-edu-backend", alias="APP_NAME")
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")
    app_log_level: str = Field(default="INFO", alias="APP_LOG_LEVEL")
    app_cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:5173", alias="APP_CORS_ORIGINS")
    api_prefix: str = Field(default="/api/v2", alias="API_PREFIX")
    auth_api_prefix: str = Field(default="/api/auth", alias="AUTH_API_PREFIX")
    request_id_header: str = Field(default="X-Request-Id", alias="REQUEST_ID_HEADER")
    database_url: str = Field(default="postgresql+psycopg://root@127.0.0.1:5432/postgres", alias="DATABASE_URL")
    postgres_schema: str = Field(default="public", alias="POSTGRES_SCHEMA")
    redis_url: str = Field(default="redis://127.0.0.1:6379/0", alias="REDIS_URL")
    jwt_secret_key: str = Field(default="CHANGE_ME_TO_A_LONG_RANDOM_SECRET", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_access_token_expire_minutes: int = Field(default=1440, alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
    jwt_refresh_token_expire_minutes: int = Field(default=10080, alias="JWT_REFRESH_TOKEN_EXPIRE_MINUTES")
    jwt_issuer: str = Field(default="jh-edu-auth", alias="JWT_ISSUER")
    jwt_audience: str = Field(default="jh-edu-web", alias="JWT_AUDIENCE")
    admin_init_username: str = Field(default="admin", alias="ADMIN_INIT_USERNAME")
    admin_init_password: str = Field(default="CHANGE_ME", alias="ADMIN_INIT_PASSWORD")
    admin_init_real_name: str = Field(default="系统管理员", alias="ADMIN_INIT_REAL_NAME")
    default_role_code: str = Field(default="SUPER_ADMIN", alias="DEFAULT_ROLE_CODE")
    default_role_name: str = Field(default="超级管理员", alias="DEFAULT_ROLE_NAME")
    feishu_app_id: str | None = Field(default=None, alias="FEISHU_APP_ID")
    feishu_app_secret: str | None = Field(default=None, alias="FEISHU_APP_SECRET")
    feishu_base_url: str = Field(default="https://open.feishu.cn", alias="FEISHU_BASE_URL")
    feishu_tenant_key: str = Field(default="default", alias="FEISHU_TENANT_KEY")
    feishu_callback_encrypt_key: str | None = Field(default=None, alias="FEISHU_CALLBACK_ENCRYPT_KEY")
    feishu_callback_verify_token: str | None = Field(default=None, alias="FEISHU_CALLBACK_VERIFY_TOKEN")
    feishu_approval_callback_url: str | None = Field(default=None, alias="FEISHU_APPROVAL_CALLBACK_URL")
    approval_detail_base_url: str | None = Field(default=None, alias="APPROVAL_DETAIL_BASE_URL")
    contract_sign_base_url: str | None = Field(default=None, alias="CONTRACT_SIGN_BASE_URL")
    qiniu_access_key: str | None = Field(default=None, alias="QINIU_ACCESS_KEY")
    qiniu_secret_key: str | None = Field(default=None, alias="QINIU_SECRET_KEY")
    qiniu_default_bucket: str | None = Field(default=None, alias="QINIU_DEFAULT_BUCKET")
    qiniu_public_bucket: str | None = Field(default=None, alias="QINIU_PUBLIC_BUCKET")
    qiniu_private_bucket: str | None = Field(default=None, alias="QINIU_PRIVATE_BUCKET")
    qiniu_domain: str | None = Field(default=None, alias="QINIU_DOMAIN")
    qiniu_public_domain: str | None = Field(default=None, alias="QINIU_PUBLIC_DOMAIN")
    qiniu_private_domain: str | None = Field(default=None, alias="QINIU_PRIVATE_DOMAIN")
    qiniu_base_dir: str = Field(default="jh-edu", alias="QINIU_BASE_DIR")
    qiniu_upload_url: str = Field(default="https://up-z2.qiniup.com", alias="QINIU_UPLOAD_URL")
    chinaums_env: str = Field(default="test", alias="CHINAUMS_ENV")
    chinaums_api_base: str = Field(default="https://test-api-open.chinaums.com", alias="CHINAUMS_API_BASE")
    chinaums_app_id: str | None = Field(default=None, alias="CHINAUMS_APP_ID")
    chinaums_app_key: str | None = Field(default=None, alias="CHINAUMS_APP_KEY")
    chinaums_mid: str | None = Field(default=None, alias="CHINAUMS_MID")
    chinaums_tid: str | None = Field(default=None, alias="CHINAUMS_TID")
    chinaums_inst_mid: str = Field(default="QRPAYDEFAULT", alias="CHINAUMS_INST_MID")
    chinaums_msg_src_id: str | None = Field(default=None, alias="CHINAUMS_MSG_SRC_ID")
    chinaums_comm_key: str | None = Field(default=None, alias="CHINAUMS_COMM_KEY")
    chinaums_notify_url: str | None = Field(default=None, alias="CHINAUMS_NOTIFY_URL")
    chinaums_return_url: str | None = Field(default=None, alias="CHINAUMS_RETURN_URL")
    chinaums_request_timeout_seconds: int = Field(default=15, alias="CHINAUMS_REQUEST_TIMEOUT_SECONDS")
    reminder_scheduler_enabled: bool = Field(default=True, alias="REMINDER_SCHEDULER_ENABLED")
    reminder_scheduler_interval_seconds: int = Field(default=60, alias="REMINDER_SCHEDULER_INTERVAL_SECONDS")
    reminder_scheduler_batch_size: int = Field(default=50, alias="REMINDER_SCHEDULER_BATCH_SIZE")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.app_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
