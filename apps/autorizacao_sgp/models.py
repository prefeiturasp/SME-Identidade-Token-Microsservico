"""Catálogos e relacionamentos de autorização do SGP."""

from django.db import models


class CodigoPermissaoSGP(models.Model):
    """Relaciona o código de APOIO ao módulo e à ação do CoreSSO."""

    sistema_id = models.PositiveIntegerField()
    codigo = models.IntegerField()
    modulo_id = models.IntegerField(null=True, blank=True)
    acao = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["sistema_id", "codigo"],
                name="codigo_permissao_sgp_unico",
            ),
        ]


class GrupoSGP(models.Model):
    """Preserva o grupo de APOIO, inclusive GUIDs compartilhados."""

    id = models.BigIntegerField(primary_key=True)
    guid_perfil = models.UUIDField(db_index=True)
    nome = models.CharField(max_length=255)
    abrangencia_codigo = models.IntegerField()
    perfil_manual = models.BooleanField(default=False)


class GrupoCargoSGP(models.Model):
    """Relaciona um grupo ao código de cargo elegível."""

    grupo = models.ForeignKey(
        GrupoSGP, on_delete=models.CASCADE, related_name="cargos"
    )
    cargo_codigo = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["grupo", "cargo_codigo"],
                name="grupo_cargo_sgp_unico",
            ),
        ]


class GrupoFuncaoAtividadeSGP(models.Model):
    """Preserva a função de atividade e seu identificador em APOIO."""

    id = models.BigIntegerField(primary_key=True)
    grupo = models.ForeignKey(
        GrupoSGP, on_delete=models.CASCADE, related_name="funcoes_atividade"
    )
    funcao_atividade_codigo = models.IntegerField(null=True, blank=True)


class GrupoFuncaoExternaSGP(models.Model):
    """Relaciona um grupo ao código de função externa elegível."""

    grupo = models.ForeignKey(
        GrupoSGP, on_delete=models.CASCADE, related_name="funcoes_externas"
    )
    funcao_externa_codigo = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["grupo", "funcao_externa_codigo"],
                name="grupo_funcao_externa_sgp_unico",
            ),
        ]


class PermissaoGrupoSGP(models.Model):
    """Preserva a associação de APOIO sem conceder acesso no provedor."""

    grupo = models.ForeignKey(
        GrupoSGP, on_delete=models.CASCADE, related_name="permissoes"
    )
    permissao = models.ForeignKey(
        CodigoPermissaoSGP,
        on_delete=models.CASCADE,
        related_name="grupos",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["grupo", "permissao"],
                name="permissao_grupo_sgp_unica",
            ),
        ]
