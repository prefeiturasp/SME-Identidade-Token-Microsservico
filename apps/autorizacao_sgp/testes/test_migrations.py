"""Preservação do catálogo na mudança de app."""

from django.db import connection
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
