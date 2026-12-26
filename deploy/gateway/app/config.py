"""Environment-driven settings for the Malipo auth gateway."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Auth
    jwt_secret: str = "change-me-in-prod"
    jwt_algorithm: str = "HS256"
    jwt_ttl_min: int = 720  # 12h
    allow_open_registration: bool = True
    # When true, a user may claim their own data scope at registration. Insecure
    # (anyone could claim any merchant) — leave false so an admin assigns scopes.
    allow_self_scope: bool = False

    # ---- Identity provider ----
    #   local  - the gateway's own app_users (bcrypt + local JWT). Legacy/offline.
    #   malipo - authenticate against the Malipo auth API; the gateway still mints
    #            its own session JWT for /graph + /sparql (Malipo tokens aren't
    #            introspectable per the spec). app_users becomes the local
    #            profile/tenant store keyed by the Malipo user.
    auth_mode: str = "malipo"
    # Malipo auth API (see malipo_auth/Malipo_Authentication.pdf).
    malipo_base_url: str = "https://api.dev.malipo.org"
    malipo_client_id: str = ""
    malipo_client_secret: str = ""
    # Emails granted the gateway ADMIN role (the Dynamo system admins who assign
    # tenants/roles). Comma-separated. Admin is NOT inferred from signup order.
    admin_emails: str = ""

    # ---- Per-tenant data scoping (server-side enforcement) ----
    # Mode decides how a non-admin user is restricted to their own rows:
    #   none   - no scoping; every logged-in user sees all data (single-tenant).
    #   tenant - scope by checkouts.tenant (default; the real data's boundary).
    #   biller - legacy: scope by the payee/biller id instead.
    scope_mode: str = "tenant"
    # The ontology path from a checkout to the value we match the user against.
    #   scope_subject   : checkout -> scope entity   (tenant: :belongsToTenant)
    #   scope_predicate : scope entity -> its id      (tenant: :hasTenantId)
    scope_subject: str = ":belongsToTenant"
    scope_predicate: str = ":hasTenantId"

    # ---- k-anonymity for cross-tenant benchmarks (/benchmark) ----
    # A per-cluster benchmark is released to a tenant ONLY if at least this many
    # OTHER tenants (the caller's own rows are always excluded from the peer
    # aggregate) contributed to it. Prevents a caller isolating a single peer.
    k_anon: int = 5

    # Database (reuses the bundled MariaDB; app_users is a Python-owned table)
    db_host: str = "db"
    db_port: int = 3306
    db_name: str = "malipo"
    db_user: str = "ontop"
    db_password: str = "ontoppass"

    # Upstream Ontop SPARQL endpoint (internal compose network address)
    ontop_url: str = "http://ontop:8080/sparql"

    # CORS — comma-separated origins the dashboard is served from ("*" for any)
    cors_origins: str = "*"

    @property
    def db_url(self) -> str:
        return (
            f"mysql+pymysql://{self.db_user}:{self.db_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}


settings = Settings()
