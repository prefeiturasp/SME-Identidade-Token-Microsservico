"""Consultas de grupos e permissões SGP."""

from collections.abc import Callable
from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer, ValidationError
from rest_framework.views import APIView

from apps.autorizacao_sgp.api.serializers import (
    CodigoPermissaoConsultaSGPSerializer,
    FiltroCodigoPermissaoSGPSerializer,
    FiltroGrupoCargoSGPSerializer,
    FiltroGrupoFuncaoAtividadeSGPSerializer,
    FiltroGrupoFuncaoExternaSGPSerializer,
    FiltroGrupoSGPSerializer,
    FiltroPermissaoGrupoSGPSerializer,
    GrupoCargoSGPSerializer,
    GrupoFuncaoAtividadeSGPSerializer,
    GrupoFuncaoExternaSGPSerializer,
    GrupoSGPSerializer,
    PermissaoGrupoSGPSerializer,
    PushBatchAutorizacaoSGPSerializer,
    TraduzirPermissoesSerializer,
)
from apps.autorizacao_sgp.models import (
    CodigoPermissaoSGP,
    GrupoCargoSGP,
    GrupoFuncaoAtividadeSGP,
    GrupoFuncaoExternaSGP,
    GrupoSGP,
    PermissaoGrupoSGP,
)
from apps.autorizacao_sgp.services.grupos_e_permissoes import (
    traduzir_permissoes_sgp,
    traduzir_permissoes_sondagem,
)
from apps.autorizacao_sgp.services.sincronizacao import (
    sincronizar_lote_autorizacao_sgp,
)

_TAG = ["Autorização SGP"]


def _responder_traducao(
    request: Request, traduzir: Callable[[list[dict[str, Any]]], list[int]]
) -> Response:
    """Valida os acessos e retorna os códigos do tradutor selecionado."""
    entrada = TraduzirPermissoesSerializer(data=request.data)
    entrada.is_valid(raise_exception=True)
    try:
        codigos = traduzir(entrada.validated_data["acessos"])
    except ValueError as erro:
        raise ValidationError({"acessos": str(erro)}) from erro
    return Response(codigos)


class TraduzirPermissoesSGPView(APIView):
    """Traduz concessões do provedor de autorização para códigos legados."""

    @extend_schema(
        tags=_TAG,
        summary="Traduzir permissões para os códigos do SGP",
        request=TraduzirPermissoesSerializer,
        responses={200: {"type": "array", "items": {"type": "integer"}}},
    )
    def post(self, request: Request) -> Response:
        """Aplica as equivalências de recursos e ações para o contrato SGP."""
        return _responder_traducao(request, traduzir_permissoes_sgp)


class TraduzirPermissoesSondagemView(APIView):
    """Traduz concessões para os códigos legados dos módulos do Sondagem."""

    @extend_schema(
        tags=_TAG,
        summary="Traduzir permissões para os códigos do Sondagem",
        request=TraduzirPermissoesSerializer,
        responses={200: {"type": "array", "items": {"type": "integer"}}},
    )
    def post(self, request: Request) -> Response:
        """Aplica as equivalências para telas e relatórios do Sondagem."""
        return _responder_traducao(request, traduzir_permissoes_sondagem)


class ConsultaCatalogoSGPView(ListAPIView):
    """Aplica filtros tipados e retorna uma lista sem paginação."""

    filtro_serializer_class: type[Serializer]
    pagination_class = None
    filter_backends = []

    def get_queryset(self) -> QuerySet[Any]:
        """Filtra a consulta por igualdade combinando os campos com AND.

        Returns:
            Registros ordenados por identificador.

        Raises:
            serializers.ValidationError: Se um filtro tiver formato inválido.
        """
        entrada = self.filtro_serializer_class(
            data=self.request.query_params.dict()
        )
        entrada.is_valid(raise_exception=True)
        return (
            super()
            .get_queryset()
            .filter(**entrada.validated_data)
            .order_by("id")
        )


@extend_schema_view(
    get=extend_schema(
        tags=["Autorização SGP"],
        summary="Consultar códigos de permissão cadastrados",
        parameters=[FiltroCodigoPermissaoSGPSerializer],
        responses={200: CodigoPermissaoConsultaSGPSerializer(many=True)},
    )
)
class CodigosPermissoesSGPView(ConsultaCatalogoSGPView):
    """Consulta os códigos locais sem traduzir ou avaliar acessos."""

    queryset = CodigoPermissaoSGP.objects.all()
    serializer_class = CodigoPermissaoConsultaSGPSerializer
    filtro_serializer_class = FiltroCodigoPermissaoSGPSerializer


@extend_schema_view(
    get=extend_schema(
        tags=["Autorização SGP"],
        parameters=[FiltroGrupoSGPSerializer],
        responses={200: GrupoSGPSerializer(many=True)},
    )
)
class GruposSGPView(ConsultaCatalogoSGPView):
    """Consulta o catálogo de grupos, preservando GUIDs compartilhados."""

    queryset = GrupoSGP.objects.all()
    serializer_class = GrupoSGPSerializer
    filtro_serializer_class = FiltroGrupoSGPSerializer


@extend_schema_view(
    get=extend_schema(
        tags=["Autorização SGP"],
        parameters=[FiltroGrupoCargoSGPSerializer],
        responses={200: GrupoCargoSGPSerializer(many=True)},
    )
)
class GruposCargosSGPView(ConsultaCatalogoSGPView):
    """Consulta cargos elegíveis por grupo."""

    queryset = GrupoCargoSGP.objects.all()
    serializer_class = GrupoCargoSGPSerializer
    filtro_serializer_class = FiltroGrupoCargoSGPSerializer


@extend_schema_view(
    get=extend_schema(
        tags=["Autorização SGP"],
        parameters=[FiltroGrupoFuncaoAtividadeSGPSerializer],
        responses={200: GrupoFuncaoAtividadeSGPSerializer(many=True)},
    )
)
class GruposFuncoesAtividadeSGPView(ConsultaCatalogoSGPView):
    """Consulta funções de atividade por grupo."""

    queryset = GrupoFuncaoAtividadeSGP.objects.all()
    serializer_class = GrupoFuncaoAtividadeSGPSerializer
    filtro_serializer_class = FiltroGrupoFuncaoAtividadeSGPSerializer


@extend_schema_view(
    get=extend_schema(
        tags=["Autorização SGP"],
        parameters=[FiltroGrupoFuncaoExternaSGPSerializer],
        responses={200: GrupoFuncaoExternaSGPSerializer(many=True)},
    )
)
class GruposFuncoesExternasSGPView(ConsultaCatalogoSGPView):
    """Consulta funções externas por grupo."""

    queryset = GrupoFuncaoExternaSGP.objects.all()
    serializer_class = GrupoFuncaoExternaSGPSerializer
    filtro_serializer_class = FiltroGrupoFuncaoExternaSGPSerializer


@extend_schema_view(
    get=extend_schema(
        tags=["Autorização SGP"],
        parameters=[FiltroPermissaoGrupoSGPSerializer],
        responses={200: PermissaoGrupoSGPSerializer(many=True)},
    )
)
class GruposPermissoesSGPView(ConsultaCatalogoSGPView):
    """Consulta associações de compatibilidade sem avaliar acesso."""

    queryset = PermissaoGrupoSGP.objects.all()
    serializer_class = PermissaoGrupoSGPSerializer
    filtro_serializer_class = FiltroPermissaoGrupoSGPSerializer


class PushBatchAutorizacaoSGPView(APIView):
    """Recebe as tabelas de autorização e parâmetros sem usuários."""

    @extend_schema(
        tags=["Autorização SGP"],
        summary="Publicar tabelas de autorização SGP",
        request=PushBatchAutorizacaoSGPSerializer,
        responses={200: {"type": "object"}},
    )
    def post(self, request: Request) -> Response:
        """Valida e aplica a carga completa em operações em lote.

        Args:
            request: Tabelas enviadas pelo ETL em campos separados.

        Returns:
            Totais de registros processados por tabela.

        Raises:
            serializers.ValidationError: Se a carga for inválida.
            django.db.DatabaseError: Se a gravação do lote falhar.
        """
        entrada = PushBatchAutorizacaoSGPSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        return Response(
            sincronizar_lote_autorizacao_sgp(entrada.validated_data)
        )
