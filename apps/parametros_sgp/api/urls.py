"""Rotas de parâmetros SGP."""

from django.urls import path

from .views import ParametrosSGPView

urlpatterns = [
    path(
        "parametros-sgp/", ParametrosSGPView.as_view(), name="parametros-sgp"
    ),
]
