"""Serializers de entrada do lote de atributos complementares."""

from typing import Any

from rest_framework import serializers

from apps.autorizacao_sgp.api.serializers import CodigoPermissaoSGPSerializer
from apps.recuperacao_senha.api.serializers import SistemaRecuperacaoSerializer


class VinculoEntradaSerializer(serializers.Serializer):
    """Representa um vínculo funcional de servidor do lote.

    Um servidor pode ter múltiplos vínculos simultâneos (cargo base,
    cargo sobreposto, função/atividade) — ver
    ``AtributoComplementarUsuarioEntradaSerializer.vinculos``.
    """

    tipo_vinculo = serializers.CharField(max_length=20)
    codigo_vinculo_origem = serializers.CharField(max_length=50)
    cargo_codigo = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    cargo_nome = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=255
    )
    unidade_codigo = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    unidade_nome = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=255
    )
    dre_codigo = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    situacao = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    data_inicio = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    vigente = serializers.BooleanField(required=False, default=True)


class AtributoComplementarUsuarioEntradaSerializer(serializers.Serializer):
    """Representa os atributos complementares de um usuário do lote."""

    rf = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    cpf = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=11
    )
    matricula = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    nome = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=255
    )
    email = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    tipo_usuario = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    cargo = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=100
    )
    funcao = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=100
    )
    unidade = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=255
    )
    unidade_codigo = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    dre = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    ue = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    cod_escola = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=20
    )
    turma = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    tipo_acesso = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    situacao = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=20
    )
    fonte = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=50
    )
    vinculos = VinculoEntradaSerializer(many=True, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Exige ao menos um identificador natural do usuário.

        O upsert em ``sincronizar_lote`` depende de RF, CPF ou
        matrícula para localizar o registro existente — sem nenhum
        deles não há como identificar de forma estável a quem os
        atributos pertencem.
        """
        if not (attrs.get("rf") or attrs.get("cpf") or attrs.get("matricula")):
            raise serializers.ValidationError(
                "Ao menos um identificador (rf, cpf ou matricula)"
                " é obrigatório."
            )
        return attrs


class PushBatchSerializer(serializers.Serializer):
    """Recebe atributos de usuários e configurações existentes."""

    id_execucao = serializers.UUIDField(required=False, allow_null=True)
    usuarios = AtributoComplementarUsuarioEntradaSerializer(many=True)
    codigos_permissoes_sgp = CodigoPermissaoSGPSerializer(
        many=True,
        required=False,
        help_text="Compatibilidade com o lote anterior de códigos SGP.",
    )
    sistemas_recuperacao_senha = SistemaRecuperacaoSerializer(
        many=True, required=False
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Recusa as tabelas que passaram ao endpoint de autorização.

        Args:
            attrs: Campos validados do lote de usuários.

        Returns:
            Lote compatível com os consumidores existentes.

        Raises:
            serializers.ValidationError: Se houver tabelas na rota incorreta.
        """
        campos_sgp = {
            "grupos_sgp",
            "grupos_cargos_sgp",
            "grupos_funcoes_atividade_sgp",
            "grupos_funcoes_externas_sgp",
            "grupos_permissoes_sgp",
            "parametros_sgp",
            "autorizacao_sgp",
        }
        indevidos = campos_sgp.intersection(self.initial_data)
        if indevidos:
            raise serializers.ValidationError(
                dict.fromkeys(indevidos, "Use autorizacao-sgp/push-batch/.")
            )
        return attrs
