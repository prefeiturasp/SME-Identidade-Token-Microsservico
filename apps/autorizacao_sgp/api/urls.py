"""Rotas da API de autorização SGP."""

from django.urls import path

from .views import (
    CodigosPermissoesSGPView,
    GruposCargosSGPView,
    GruposFuncoesAtividadeSGPView,
    GruposFuncoesExternasSGPView,
    GruposPermissoesSGPView,
    GruposSGPView,
    PushBatchAutorizacaoSGPView,
    TokenSondagemView,
    TraduzirPermissoesSGPView,
    TraduzirPermissoesSondagemView,
)

urlpatterns = [
    path(
        "token/sondagem/", TokenSondagemView.as_view(), name="token-sondagem"
    ),
    path(
        "autorizacao-sgp/push-batch/",
        PushBatchAutorizacaoSGPView.as_view(),
        name="autorizacao-sgp-push-batch",
    ),
    path(
        "autorizacao-sgp/codigos-permissoes/",
        CodigosPermissoesSGPView.as_view(),
        name="codigos-permissoes-sgp",
    ),
    path(
        "autorizacao-sgp/grupos/", GruposSGPView.as_view(), name="grupos-sgp"
    ),
    path(
        "autorizacao-sgp/grupos-cargos/",
        GruposCargosSGPView.as_view(),
        name="grupos-cargos-sgp",
    ),
    path(
        "autorizacao-sgp/grupos-funcoes-atividade/",
        GruposFuncoesAtividadeSGPView.as_view(),
        name="grupos-funcoes-atividade-sgp",
    ),
    path(
        "autorizacao-sgp/grupos-funcoes-externas/",
        GruposFuncoesExternasSGPView.as_view(),
        name="grupos-funcoes-externas-sgp",
    ),
    path(
        "autorizacao-sgp/grupos-permissoes/",
        GruposPermissoesSGPView.as_view(),
        name="grupos-permissoes-sgp",
    ),
    path(
        "autorizacao-sgp/permissoes/traduzir/",
        TraduzirPermissoesSGPView.as_view(),
        name="traduzir-permissoes-sgp",
    ),
    path(
        "autorizacao-sgp/permissoes/sondagem/traduzir/",
        TraduzirPermissoesSondagemView.as_view(),
        name="traduzir-permissoes-sondagem",
    ),
]
