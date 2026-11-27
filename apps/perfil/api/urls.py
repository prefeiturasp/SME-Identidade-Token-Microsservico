"""Configuração de rotas da API da aplicação perfil."""

from django.urls import path

from .views import (
    ProjecaoUsuarioView,
    SistemasUsuarioView,
    TraduzirPermissoesSgpView,
)

urlpatterns = [
    path(
        "perfis/sgp/permissoes/traduzir/",
        TraduzirPermissoesSgpView.as_view(),
        name="traduzir-permissoes-sgp",
    ),
    path(
        "perfis/<uuid:usuario_id>/",
        ProjecaoUsuarioView.as_view(),
        name="projecao-usuario",
    ),
    path(
        "perfis/<uuid:usuario_id>/sistemas/",
        SistemasUsuarioView.as_view(),
        name="sistemas-usuario",
    ),
]
