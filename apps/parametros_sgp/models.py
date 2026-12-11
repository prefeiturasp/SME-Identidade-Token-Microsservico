"""Parâmetros de APOIO necessários ao SGP."""

from django.db import models


class ParametroSGP(models.Model):
    """Preserva o nome e o valor do parâmetro no formato de origem."""

    nome = models.CharField(max_length=100, primary_key=True)
    valor = models.TextField(null=True, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)
