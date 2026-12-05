from importlib.resources import files
from pathlib import Path
from functools import cached_property, lru_cache
from pydantic import Field, BaseModel, PrivateAttr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Service(BaseModel):
    name: str
    url: str
    description: str
    groups: list[str]


def normalize_group(group: str) -> str:
    # Keycloak group paths look like "/parent/child"; compare without the leading slash.
    return group.strip().lstrip('/').lower()


class ServiceOptions(BaseModel):
    services: dict[str, Service]


class Settings(BaseSettings):
    app_name: str = Field('Services', description='Name of the application.')
    root_path: str = Field('', description='Root path url for the application.')
    config_path: str = Field('', description='Path to JSON file containing the service options.')
    redirect_slashes: bool = Field(True,
                                   description='Whether the application should redirect requests with trailing slashes to the same URL without the trailing slash.')
    case_insensitive: bool = Field(True,
                                   description='Whether the application should be case-insensitive with service ids.')
    groups_header: str = Field('X-Forwarded-Groups',
                               description='Request header set by OAuth2 Proxy containing the comma-separated user groups.')
    static_path: str = Field('static', description='Path for static files.')
    templates_path: str = Field('templates', description='Path for templates files.')
    model_config = SettingsConfigDict(env_prefix='SERVICES_')

    _services_cache: dict[str, Service] | None = PrivateAttr(default=None)
    _services_mtime: float | None = PrivateAttr(default=None)

    @property
    def services(self) -> dict[str, Service]:
        path = Path(self.config_path)
        mtime = path.stat().st_mtime_ns if path.is_file() else None
        if self._services_cache is None or mtime != self._services_mtime:
            self._services_cache = self._load_services()
            self._services_mtime = mtime
        return self._services_cache

    def _load_services(self) -> dict[str, Service]:
        print("Loading services")
        if not Path(self.config_path).is_file():
            services = ServiceOptions(services={
                'default': Service(name='Default', url='https://example.com', description='Default service',
                                   groups=['default']),
                'example': Service(name='Example', url='https://admin.example.com', description='Example service',
                                   groups=['admin']),
            }).services
        else:
            services = ServiceOptions.model_validate_json(Path(self.config_path).read_text()).services
        if self.case_insensitive:
            services = {k.lower(): v for k, v in services.items()}
        return services

    def parse_groups(self, header_value: str | None) -> set[str]:
        if not header_value:
            return set()
        return {g for g in (normalize_group(x) for x in header_value.split(',')) if g}

    def visible_services(self, user_groups: set[str]) -> dict[str, Service]:
        return {
            k: v for k, v in self.services.items()
            if not v.groups or user_groups & {normalize_group(g) for g in v.groups}
        }

    @cached_property
    def absolute_static_path(self) -> Path:
        if self.static_path.startswith('/'):
            return Path(self.static_path)
        return Path(str(files("app") / self.static_path))

    @cached_property
    def absolute_templates_path(self) -> Path:
        if self.templates_path.startswith('/'):
            return Path(self.templates_path)
        return Path(str(files("app") / self.templates_path))


@lru_cache
def get_settings() -> Settings:
    return Settings()
