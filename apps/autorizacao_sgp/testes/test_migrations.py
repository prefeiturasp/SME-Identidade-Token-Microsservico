"""Preservação do catálogo na mudança de app."""

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class TestMoverCatalogoSGP(TransactionTestCase):
    """Confirma ida e volta da migração com registros existentes."""

    def test_migracao_preserva_ids_codigos_e_outros_sistemas(self) -> None:
        """Renomeia a tabela sem perder registros nem alterar seus IDs."""
        executor = MigrationExecutor(connection)
        destinos = executor.loader.graph.leaf_nodes()
        origem = [("perfil", "0004_catalogo_permissoes_legado")]
        # Reverte primeiro o app dependente para evitar estado inconsistente.
        executor.migrate([("autorizacao_sgp", None)])
        executor = MigrationExecutor(connection)
        executor.migrate(origem)
        estado = executor.loader.project_state(origem).apps
        antigo = estado.get_model("perfil", "CodigoPermissaoLegado")
        linhas = [
            {
                "id": 42,
                "sistema_id": 1000,
                "codigo": 10,
                "modulo_id": 99,
                "acao": 1,
            },
            {
                "id": 43,
                "sistema_id": 176,
                "codigo": 10,
                "modulo_id": 2,
                "acao": 4,
            },
        ]
        try:
            for dados in linhas:
                antigo.objects.create(**dados)
            executor = MigrationExecutor(connection)
            executor.migrate(destinos)
            atual = executor.loader.project_state(destinos).apps.get_model(
                "autorizacao_sgp", "CodigoPermissaoSGP"
            )
            assert (
                list(
                    atual.objects.order_by("id").values(
                        "id", "sistema_id", "codigo", "modulo_id", "acao"
                    )
                )
                == linhas
            )
            executor = MigrationExecutor(connection)
            executor.migrate([("autorizacao_sgp", None)])
            executor = MigrationExecutor(connection)
            executor.migrate(origem)
            antigo = executor.loader.project_state(origem).apps.get_model(
                "perfil", "CodigoPermissaoLegado"
            )
            assert (
                list(
                    antigo.objects.order_by("id").values(
                        "id", "sistema_id", "codigo", "modulo_id", "acao"
                    )
                )
                == linhas
            )
        finally:
            MigrationExecutor(connection).migrate(destinos)


class TestReverterModuloNuloSGP(TransactionTestCase):
    """Confirma a limpeza dos nulos na reversão da migration 0003."""

    def test_reversao_exclui_nulos_e_associacoes_preservando_demais(
        self,
    ) -> None:
        """Remove apenas os códigos sem módulo, de qualquer sistema."""
        executor = MigrationExecutor(connection)
        destinos = executor.loader.graph.leaf_nodes()
        estado = executor.loader.project_state(destinos).apps
        codigo = estado.get_model("autorizacao_sgp", "CodigoPermissaoSGP")
        grupo = estado.get_model("autorizacao_sgp", "GrupoSGP")
        permissao = estado.get_model("autorizacao_sgp", "PermissaoGrupoSGP")
        grupo.objects.create(
            id=7,
            guid_perfil="aaaaaaaa-0000-0000-0000-000000000001",
            nome="Grupo de teste",
            abrangencia_codigo=2,
            perfil_manual=False,
        )
        nulo_sgp = codigo.objects.create(
            sistema_id=1000, codigo=10, modulo_id=None, acao=1
        )
        nulo_outro_sistema = codigo.objects.create(
            sistema_id=176, codigo=20, modulo_id=None, acao=1
        )
        valido = codigo.objects.create(
            sistema_id=1000, codigo=30, modulo_id=99, acao=1
        )
        for item in (nulo_sgp, nulo_outro_sistema, valido):
            permissao.objects.create(grupo_id=7, permissao_id=item.pk)
        id_vinculo_valido = permissao.objects.get(permissao_id=valido.pk).pk
        anterior = [
            (
                "autorizacao_sgp",
                "0002_gruposgp_grupofuncaoatividadesgp_and_more",
            )
        ]
        try:
            MigrationExecutor(connection).migrate(anterior)
            apps = (
                MigrationExecutor(connection)
                .loader.project_state(anterior)
                .apps
            )
            codigo_anterior = apps.get_model(
                "autorizacao_sgp", "CodigoPermissaoSGP"
            )
            permissao_anterior = apps.get_model(
                "autorizacao_sgp", "PermissaoGrupoSGP"
            )
            assert list(
                codigo_anterior.objects.values_list("pk", flat=True)
            ) == [valido.pk]
            assert list(
                permissao_anterior.objects.values_list("pk", flat=True)
            ) == [id_vinculo_valido]
            assert grupo.objects.filter(pk=7).exists()
            assert not codigo_anterior._meta.get_field("modulo_id").null
            with self.assertRaises(IntegrityError), transaction.atomic():
                codigo_anterior.objects.create(
                    sistema_id=1000, codigo=40, modulo_id=None, acao=1
                )
            MigrationExecutor(connection).migrate(destinos)
            assert list(codigo.objects.values_list("pk", flat=True)) == [
                valido.pk
            ]
            assert codigo.objects.get(pk=valido.pk).modulo_id == 99
            assert permissao.objects.get().pk == id_vinculo_valido
        finally:
            MigrationExecutor(connection).migrate(destinos)

    def test_reversao_sem_nulos_preserva_todos_os_registros(self) -> None:
        """Reverte e reaplica sem excluir códigos com módulo preenchido."""
        executor = MigrationExecutor(connection)
        destinos = executor.loader.graph.leaf_nodes()
        codigo = executor.loader.project_state(destinos).apps.get_model(
            "autorizacao_sgp", "CodigoPermissaoSGP"
        )
        for sistema in (1000, 176):
            codigo.objects.create(
                sistema_id=sistema, codigo=10, modulo_id=99, acao=1
            )
        esperado = list(codigo.objects.order_by("pk").values())
        try:
            MigrationExecutor(connection).migrate(
                [
                    (
                        "autorizacao_sgp",
                        "0002_gruposgp_grupofuncaoatividadesgp_and_more",
                    )
                ]
            )
            assert list(codigo.objects.order_by("pk").values()) == esperado
            MigrationExecutor(connection).migrate(destinos)
            assert list(codigo.objects.order_by("pk").values()) == esperado
        finally:
            MigrationExecutor(connection).migrate(destinos)
