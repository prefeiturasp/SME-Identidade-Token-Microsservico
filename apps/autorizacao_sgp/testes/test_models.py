"""Integridade dos mapeamentos de grupos SGP."""

from uuid import uuid4

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.autorizacao_sgp.models import (
    CodigoPermissaoSGP,
    GrupoFuncaoAtividadeSGP,
    GrupoSGP,
    PermissaoGrupoSGP,
)


class TestMapeamentosSGP(TestCase):
    """Verifica as identidades e associações preservadas de APOIO."""

    def test_grupos_podem_compartilhar_guid_e_ter_funcao_nula(self) -> None:
        """Preserva grupos distintos do mesmo perfil e função ausente."""
        guid = uuid4()
        for codigo, manual in [(1, False), (2, True)]:
            GrupoSGP.objects.create(
                id=codigo,
                guid_perfil=guid,
                nome="Professor",
                abrangencia_codigo=2,
                perfil_manual=manual,
            )
        GrupoFuncaoAtividadeSGP.objects.create(
            id=10, grupo_id=1, funcao_atividade_codigo=None
        )
        assert GrupoSGP.objects.filter(guid_perfil=guid).count() == 2
        funcao = GrupoFuncaoAtividadeSGP.objects.get()
        assert funcao.funcao_atividade_codigo is None

    def test_associacao_usa_codigo_de_apoio_e_nao_modulo_coresso(self) -> None:
        """Relaciona grupo ao registro do catálogo sem conceder acesso."""
        grupo = GrupoSGP.objects.create(
            id=1, guid_perfil=uuid4(), nome="Professor", abrangencia_codigo=2
        )
        permissao = CodigoPermissaoSGP.objects.create(
            sistema_id=1000, codigo=10, modulo_id=99, acao=1
        )
        vinculo = PermissaoGrupoSGP.objects.create(
            grupo=grupo, permissao=permissao
        )
        assert vinculo.grupo_id == 1
        assert vinculo.permissao.codigo == 10
        assert vinculo.permissao.modulo_id == 99
        with self.assertRaises(IntegrityError), transaction.atomic():
            PermissaoGrupoSGP.objects.create(grupo=grupo, permissao=permissao)

    def test_exclusao_do_catalogo_remove_associacao(self) -> None:
        """Evita associações órfãs quando um código deixa o catálogo."""
        grupo = GrupoSGP.objects.create(
            id=1, guid_perfil=uuid4(), nome="Professor", abrangencia_codigo=2
        )
        permissao = CodigoPermissaoSGP.objects.create(
            sistema_id=1000, codigo=10, modulo_id=99, acao=1
        )
        PermissaoGrupoSGP.objects.create(grupo=grupo, permissao=permissao)
        permissao.delete()
        assert not PermissaoGrupoSGP.objects.exists()
        assert GrupoSGP.objects.exists()
