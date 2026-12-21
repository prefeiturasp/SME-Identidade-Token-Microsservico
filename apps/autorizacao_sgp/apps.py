"""Configuração de autorização SGP."""

from django.apps import AppConfig


class AutorizacaoSGPConfig(AppConfig):
    """Registra os catálogos e mapeamentos do SGP."""

    name = "apps.autorizacao_sgp"
    label = "autorizacao_sgp"
