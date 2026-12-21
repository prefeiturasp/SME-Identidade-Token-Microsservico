"""Contratos de grupos e permissões SGP."""

from datetime import UTC
from typing import Any, cast

from drf_spectacular.utils import (
    PolymorphicProxySerializer,
    extend_schema_field,
)
from rest_framework import serializers

from apps.autorizacao_sgp.models import (
    CodigoPermissaoSGP,
    GrupoCargoSGP,
    GrupoFuncaoAtividadeSGP,
    GrupoFuncaoExternaSGP,
    GrupoSGP,
    PermissaoGrupoSGP,
)
from apps.parametros_sgp.api.serializers import ParametroEntradaSGPSerializer


class AcessoModuloSerializer(serializers.Serializer):
    """Valida o formato numérico de permissão mantido por compatibilidade."""

    modulo_id = serializers.IntegerField()
    acao = serializers.ChoiceField(choices=[1, 2, 3, 4])


class RecursoAutorizacaoSerializer(serializers.Serializer):
    """Identificador e atributos de origem de um recurso de autorização."""

    id = serializers.CharField(trim_whitespace=False)
    atributos = serializers.DictField(
        child=serializers.ListField(
            child=serializers.CharField(trim_whitespace=False)
        )
    )


class AcessoRecursoSerializer(serializers.Serializer):
    """Ações concedidas sobre um recurso, sem equivalências numéricas."""

    recurso = RecursoAutorizacaoSerializer()
    acoes = serializers.ListField(
        child=serializers.CharField(trim_whitespace=False), allow_empty=False
    )


@extend_schema_field(
    PolymorphicProxySerializer(
        component_name="AcessoPermissao",
        serializers=[AcessoRecursoSerializer, AcessoModuloSerializer],
        resource_type_field_name=None,
    )
)
class AcessoPermissaoField(serializers.Field):
    """Aceita recursos e ações ou o formato numérico de transição."""

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        """Valida um acesso sem misturar os dois formatos.

        Args:
            data: Recurso e ações ou módulo e ação numéricos.

        Returns:
            Acesso validado no formato recebido.

        Raises:
            serializers.ValidationError: Se o formato estiver incompleto
                ou combinar campos dos dois contratos.
        """
        if not isinstance(data, dict):
            raise serializers.ValidationError("Acesso deve ser um objeto.")
        recurso = bool({"recurso", "acoes"}.intersection(data))
        legado = bool({"modulo_id", "acao"}.intersection(data))
        if recurso and legado:
            raise serializers.ValidationError(
                "Formatos de acesso conflitantes."
            )
        tipo = AcessoRecursoSerializer if recurso else AcessoModuloSerializer
        entrada = tipo(data=data)
        entrada.is_valid(raise_exception=True)
        return cast(dict[str, Any], entrada.validated_data)

    def to_representation(self, value: Any) -> Any:
        """Preserva a representação do acesso validado.

        Args:
            value: Acesso validado no formato recebido.

        Returns:
            Representação do acesso sem alterar suas equivalências.
        """
        return value


class TraduzirPermissoesSerializer(serializers.Serializer):
    """Recebe concessões com contrato independente do provedor."""

    acessos = serializers.ListField(child=AcessoPermissaoField())


class TokenSondagemRequestSerializer(TraduzirPermissoesSerializer):
    """Recebe a conta, o perfil e os acessos obtidos pelo gateway."""

    id_conta = serializers.CharField()
    login = serializers.CharField(trim_whitespace=False)
    nome = serializers.CharField(allow_blank=True, trim_whitespace=False)
    rf = serializers.CharField(allow_blank=True, trim_whitespace=False)
    perfil = serializers.UUIDField()


class TokenSondagemResponseSerializer(serializers.Serializer):
    """Pacote de dados de acesso consumido pela Sondagem."""

    token = serializers.CharField()
    dataExpiracaoToken = serializers.DateTimeField(default_timezone=UTC)
    permissoes = serializers.ListField(child=serializers.IntegerField())


class TokenSGPRequestSerializer(TraduzirPermissoesSerializer):
    """Valida os dados necessários à emissão do JWT legado do SGP."""

    id_conta = serializers.CharField()
    login = serializers.CharField(trim_whitespace=False)
    nome = serializers.CharField(
        allow_blank=True,
        trim_whitespace=False,
    )
    rf = serializers.CharField(
        allow_blank=True,
        trim_whitespace=False,
    )
    perfil = serializers.UUIDField()
    login_adm = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=False,
        default=None,
    )
    nome_adm = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        trim_whitespace=False,
        default=None,
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Valida os dados administrativos recebidos do gateway.

        Args:
            attrs: Campos previamente validados pelo serializer.

        Returns:
            Dados validados para emissão do JWT legado do SGP.

        Raises:
            serializers.ValidationError: Se houver login administrativo
                sem o respectivo nome resolvido pelo gateway.
        """
        login_adm = attrs.get("login_adm")
        nome_adm = attrs.get("nome_adm")

        if not login_adm:
            attrs["login_adm"] = None
            attrs["nome_adm"] = None
        elif nome_adm is None:
            raise serializers.ValidationError(
                {"nome_adm": "Nome do administrador não resolvido."}
            )

        return attrs


class TokenSGPResponseSerializer(serializers.Serializer):
    """Representa o pacote de dados de acesso legado do SGP."""

    token = serializers.CharField()
    dataExpiracaoToken = serializers.DateTimeField(default_timezone=UTC)
    permissoes = serializers.ListField(child=serializers.IntegerField())


class ListaCodigosPermissaoSerializer(serializers.ListSerializer):
    """Valida a unicidade dos códigos na carga completa do catálogo."""

    def validate(self, codigos: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Rejeita códigos repetidos antes da persistência.

        Args:
            codigos: Registros validados do catálogo recebido.

        Returns:
            Catálogo com códigos únicos.

        Raises:
            serializers.ValidationError: Se houver códigos repetidos.
        """
        ids = [item["codigo"] for item in codigos]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError("Código duplicado no lote.")
        return codigos


class CodigoPermissaoSGPSerializer(AcessoModuloSerializer):
    """Representa um código legado e seu par de módulo e ação."""

    modulo_id = serializers.IntegerField(allow_null=True)
    codigo = serializers.IntegerField(min_value=-(2**31), max_value=2**31 - 1)

    class Meta:
        list_serializer_class = ListaCodigosPermissaoSerializer


class CodigoPermissaoConsultaSGPSerializer(serializers.ModelSerializer):
    """Expõe os códigos cadastrados e seus identificadores locais."""

    class Meta:
        model = CodigoPermissaoSGP
        fields = ("id", "sistema_id", "codigo", "modulo_id", "acao")


class FiltroCodigoPermissaoSGPSerializer(serializers.Serializer):
    """Valida filtros de igualdade para a consulta de códigos."""

    sistema_id = serializers.IntegerField(required=False)
    codigo = serializers.IntegerField(required=False)
    modulo_id = serializers.IntegerField(required=False)
    acao = serializers.ChoiceField(choices=[1, 2, 3, 4], required=False)


class GrupoSGPSerializer(serializers.ModelSerializer):
    """Expõe os campos de grupo preservados da origem."""

    class Meta:
        model = GrupoSGP
        fields = (
            "id",
            "guid_perfil",
            "nome",
            "abrangencia_codigo",
            "perfil_manual",
        )


class GrupoCargoSGPSerializer(serializers.ModelSerializer):
    """Expõe a associação de grupo com cargo."""

    class Meta:
        model = GrupoCargoSGP
        fields = ("id", "grupo", "cargo_codigo")


class GrupoFuncaoAtividadeSGPSerializer(serializers.ModelSerializer):
    """Expõe a função de atividade, inclusive quando nula."""

    class Meta:
        model = GrupoFuncaoAtividadeSGP
        fields = ("id", "grupo", "funcao_atividade_codigo")


class GrupoFuncaoExternaSGPSerializer(serializers.ModelSerializer):
    """Expõe a associação de grupo com função externa."""

    class Meta:
        model = GrupoFuncaoExternaSGP
        fields = ("id", "grupo", "funcao_externa_codigo")


class PermissaoGrupoSGPSerializer(serializers.ModelSerializer):
    """Expõe a associação pelo ID interno do código de permissão."""

    class Meta:
        model = PermissaoGrupoSGP
        fields = ("id", "grupo", "permissao")


class FiltroGrupoSGPSerializer(serializers.Serializer):
    """Valida filtros de igualdade do catálogo de grupos."""

    id = serializers.IntegerField(required=False)
    guid_perfil = serializers.UUIDField(required=False)
    abrangencia_codigo = serializers.IntegerField(required=False)
    perfil_manual = serializers.BooleanField(required=False)


class FiltroGrupoCargoSGPSerializer(serializers.Serializer):
    """Valida os filtros de cargo por grupo."""

    grupo = serializers.IntegerField(required=False)
    cargo_codigo = serializers.IntegerField(required=False)


class FiltroGrupoFuncaoAtividadeSGPSerializer(serializers.Serializer):
    """Valida os filtros de função de atividade por grupo."""

    grupo = serializers.IntegerField(required=False)
    funcao_atividade_codigo = serializers.IntegerField(required=False)


class FiltroGrupoFuncaoExternaSGPSerializer(serializers.Serializer):
    """Valida os filtros de função externa por grupo."""

    grupo = serializers.IntegerField(required=False)
    funcao_externa_codigo = serializers.IntegerField(required=False)


class FiltroPermissaoGrupoSGPSerializer(serializers.Serializer):
    """Valida os filtros pelos IDs locais de grupo e permissão."""

    grupo = serializers.IntegerField(required=False)
    permissao = serializers.IntegerField(required=False)


class GrupoEntradaSGPSerializer(serializers.Serializer):
    """Recebe o grupo com identificador estável em APOIO."""

    id = serializers.IntegerField(min_value=-(2**63), max_value=2**63 - 1)
    guid_perfil = serializers.UUIDField()
    nome = serializers.CharField(max_length=255, trim_whitespace=False)
    abrangencia_codigo = serializers.IntegerField()
    perfil_manual = serializers.BooleanField()


class GrupoCargoEntradaSGPSerializer(serializers.Serializer):
    """Recebe a chave natural de cargo por grupo."""

    grupo = serializers.IntegerField()
    cargo_codigo = serializers.IntegerField()


class GrupoFuncaoAtividadeEntradaSGPSerializer(serializers.Serializer):
    """Recebe função de atividade sem consultar grupos já persistidos."""

    id = serializers.IntegerField(min_value=-(2**63), max_value=2**63 - 1)
    grupo = serializers.IntegerField()
    funcao_atividade_codigo = serializers.IntegerField(allow_null=True)


class GrupoFuncaoExternaEntradaSGPSerializer(serializers.Serializer):
    """Recebe a chave natural de função externa por grupo."""

    grupo = serializers.IntegerField()
    funcao_externa_codigo = serializers.IntegerField()


class PermissaoGrupoEntradaSGPSerializer(serializers.Serializer):
    """Resolve o código de APOIO para o ID local somente na gravação."""

    grupo = serializers.IntegerField()
    permissao_codigo = serializers.IntegerField()


def validar_mapeamentos_sgp(attrs: dict[str, Any]) -> dict[str, Any]:
    """Rejeita chaves duplicadas e referências ausentes do snapshot.

    Args:
        attrs: Conjuntos validados de registros da origem.

    Returns:
        Snapshot íntegro para aplicação transacional.

    Raises:
        serializers.ValidationError: Em duplicatas ou grupo ausente.
    """
    chaves = {
        "grupos": ("id",),
        "cargos": ("grupo", "cargo_codigo"),
        "funcoes_atividade": ("id",),
        "funcoes_externas": ("grupo", "funcao_externa_codigo"),
        "permissoes": ("grupo", "permissao_codigo"),
    }
    grupos = {grupo["id"] for grupo in attrs["grupos"]}
    for secao, campos in chaves.items():
        valores = [tuple(item[c] for c in campos) for item in attrs[secao]]
        if len(valores) != len(set(valores)):
            raise serializers.ValidationError(
                {secao: "Chave duplicada no snapshot."}
            )
        if secao != "grupos" and any(
            item["grupo"] not in grupos for item in attrs[secao]
        ):
            raise serializers.ValidationError(
                {secao: "Grupo ausente do snapshot."}
            )
    return attrs


SECOES_AUTORIZACAO_SGP = {
    "grupos_sgp": "grupos",
    "grupos_cargos_sgp": "cargos",
    "grupos_funcoes_atividade_sgp": "funcoes_atividade",
    "grupos_funcoes_externas_sgp": "funcoes_externas",
    "grupos_permissoes_sgp": "permissoes",
}


class PushBatchAutorizacaoSGPSerializer(serializers.Serializer):
    """Valida o lote de autorização sem atributos de usuários."""

    id_execucao = serializers.UUIDField(required=False, allow_null=True)
    codigos_permissoes_sgp = CodigoPermissaoSGPSerializer(
        many=True, required=False
    )
    grupos_sgp = GrupoEntradaSGPSerializer(many=True, required=False)
    grupos_cargos_sgp = GrupoCargoEntradaSGPSerializer(
        many=True, required=False
    )
    grupos_funcoes_atividade_sgp = GrupoFuncaoAtividadeEntradaSGPSerializer(
        many=True, required=False
    )
    grupos_funcoes_externas_sgp = GrupoFuncaoExternaEntradaSGPSerializer(
        many=True, required=False
    )
    grupos_permissoes_sgp = PermissaoGrupoEntradaSGPSerializer(
        many=True, required=False
    )
    parametros_sgp = ParametroEntradaSGPSerializer(many=True, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Confere o grafo e os códigos antes de qualquer gravação.

        Args:
            attrs: Seções do lote validadas individualmente.

        Returns:
            Lote com referências consistentes.

        Raises:
            serializers.ValidationError: Se o catálogo estiver incompleto.
        """
        indevidos = {"usuarios", "sistemas_recuperacao_senha"}.intersection(
            self.initial_data
        )
        if indevidos:
            raise serializers.ValidationError(
                dict.fromkeys(indevidos, "Use etl/push-batch para este campo.")
            )
        if not attrs or set(attrs) == {"id_execucao"}:
            raise serializers.ValidationError(
                "Informe uma tabela para sincronizar."
            )
        if "autorizacao_sgp" in self.initial_data:
            raise serializers.ValidationError(
                {"autorizacao_sgp": "Envie cada tabela em um campo na raiz."}
            )
        if any(campo in attrs for campo in SECOES_AUTORIZACAO_SGP):
            obrigatorios = (*SECOES_AUTORIZACAO_SGP, "codigos_permissoes_sgp")
            ausentes = {
                campo: "Obrigatório neste snapshot."
                for campo in obrigatorios
                if campo not in attrs
            }
            if ausentes:
                raise serializers.ValidationError(ausentes)
            autorizacao = {
                secao: attrs[campo]
                for campo, secao in SECOES_AUTORIZACAO_SGP.items()
            }
            try:
                validar_mapeamentos_sgp(autorizacao)
            except serializers.ValidationError as erro:
                detalhes = cast(dict[str, Any], erro.detail)
                raise serializers.ValidationError(
                    {
                        campo: detalhes[secao]
                        for campo, secao in SECOES_AUTORIZACAO_SGP.items()
                        if secao in detalhes
                    }
                ) from erro
            codigos = {
                item["codigo"] for item in attrs["codigos_permissoes_sgp"]
            }
            if any(
                item["permissao_codigo"] not in codigos
                for item in attrs["grupos_permissoes_sgp"]
            ):
                raise serializers.ValidationError(
                    {"grupos_permissoes_sgp": "Código de permissão ausente."}
                )
        return attrs
