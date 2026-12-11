"""Consulta de parâmetros SGP."""

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.generics import ListAPIView

from apps.parametros_sgp.api.serializers import (
    FiltroParametroSGPSerializer,
    ParametroSGPSerializer,
)
from apps.parametros_sgp.models import ParametroSGP


@extend_schema_view(
    get=extend_schema(
        tags=["Parâmetros SGP"],
        parameters=[FiltroParametroSGPSerializer],
        responses={200: ParametroSGPSerializer(many=True)},
    )
)
class ParametrosSGPView(ListAPIView):
    """Lista todos os parâmetros replicados de APOIO."""

    serializer_class = ParametroSGPSerializer
    queryset = ParametroSGP.objects.all()
    pagination_class = None
    filter_backends = []

    def get_queryset(self) -> QuerySet[Any]:
        """Filtra por nome exato e ordena os resultados.

        Returns:
            Parâmetros replicados disponíveis.

        Raises:
            serializers.ValidationError: Se o filtro for inválido.
        """
        entrada = FiltroParametroSGPSerializer(data=self.request.query_params)
        entrada.is_valid(raise_exception=True)
        return (
            super()
            .get_queryset()
            .filter(**entrada.validated_data)
            .order_by("nome")
        )
