"""Roteamento principal: schema, docs e domínios."""

from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

API_PREFIX = "identidade-token/api/v1/"

urlpatterns = [
    path(
        f"{API_PREFIX}schema/",
        SpectacularAPIView.as_view(
            authentication_classes=[],
            permission_classes=[AllowAny],
        ),
        name="schema",
    ),
    path(
        f"{API_PREFIX}docs/",
        SpectacularSwaggerView.as_view(
            url_name="schema",
            authentication_classes=[],
            permission_classes=[AllowAny],
        ),
        name="swagger-ui",
    ),
    path(f"{API_PREFIX}", include("apps.core.api.urls")),
    path(f"{API_PREFIX}", include("apps.perfil.api.urls")),
    path(f"{API_PREFIX}", include("apps.autorizacao_sgp.api.urls")),
    path(f"{API_PREFIX}", include("apps.parametros_sgp.api.urls")),
    path(f"{API_PREFIX}", include("apps.atributos_complementares.api.urls")),
    path(f"{API_PREFIX}", include("apps.tokens.api.urls")),
    path(
        f"{API_PREFIX}recuperacao-senha/",
        include("apps.recuperacao_senha.api.urls"),
    ),
]
