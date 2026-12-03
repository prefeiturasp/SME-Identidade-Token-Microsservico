"""Entrada e consulta de parâmetros SGP."""

from typing import Any

from rest_framework import serializers

from apps.parametros_sgp.models import ParametroSGP


class ParametroSGPSerializer(serializers.ModelSerializer):
    """Expõe valores preservados da origem e a data de gravação."""

    class Meta:
        model = ParametroSGP
        fields = ("nome", "valor", "atualizado_em")
        read_only_fields = ("atualizado_em",)


class FiltroParametroSGPSerializer(serializers.Serializer):
    """Valida a busca exata pelo nome do parâmetro."""

    nome = serializers.CharField(
        required=False, max_length=100, trim_whitespace=False
    )


class ListaParametrosSGPSerializer(serializers.ListSerializer):
    """Rejeita nomes repetidos antes da gravação."""

    def validate(self, attrs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Valida a unicidade dos nomes recebidos.

        Args:
            attrs: Lista de parâmetros.

        Returns:
            Parâmetros validados.

        Raises:
            serializers.ValidationError: Se houver nomes repetidos.
        """
        nomes = [item["nome"] for item in attrs]
        if len(nomes) != len(set(nomes)):
            raise serializers.ValidationError("Nome de parâmetro duplicado.")
        return attrs


class ParametroEntradaSGPSerializer(serializers.Serializer):
    """Recebe os parâmetros replicados de APOIO."""

    nome = serializers.CharField(max_length=100, trim_whitespace=False)
    valor = serializers.CharField(
        allow_null=True, allow_blank=True, trim_whitespace=False
    )

    class Meta:
        list_serializer_class = ListaParametrosSGPSerializer
