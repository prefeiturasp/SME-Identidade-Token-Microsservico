"""Tradução das permissões concedidas para os módulos do Sondagem."""

from copy import deepcopy

from django.test import TestCase

from apps.autorizacao_sgp.models import CodigoPermissaoSGP
from apps.autorizacao_sgp.services.grupos_e_permissoes import (
    traduzir_permissoes_sgp,
    traduzir_permissoes_sondagem,
)


class TestPermissoesSondagem(TestCase):
    """Valida o recorte do Sondagem usando o catálogo persistido."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Cadastra ações do Sondagem e entradas que devem ser excluídas."""
        CodigoPermissaoSGP.objects.bulk_create(
            [
                CodigoPermissaoSGP(
                    sistema_id=1000,
                    codigo=codigo,
                    modulo_id=modulo,
                    acao=acao,
                )
                for codigo, modulo, acao in [
                    (1, 16, 1),
                    (2, 16, 2),
                    (3, 16, 3),
                    (4, 16, 4),
                    (5, 17, 1),
                    (6, 17, 2),
                    (7, 17, 3),
                    (8, 17, 4),
                    (10, 10, 1),
                    (11, 20, 4),
                    (12, None, 1),
                    (50, 16, 1),
                ]
            ]
        )
        CodigoPermissaoSGP.objects.create(
            sistema_id=176, codigo=99, modulo_id=16, acao=1
        )

    def test_traduz_somente_acoes_concedidas_nos_modulos_16_e_17(self) -> None:
        """Exclui outros módulos e sistemas preservando a entrada."""
        acessos = [
            {"modulo_id": 17, "acao": 1},
            {"modulo_id": 16, "acao": 4},
            {"modulo_id": 10, "acao": 1},
            {"modulo_id": 16, "acao": 1},
            {"modulo_id": 20, "acao": 4},
            {"modulo_id": 16, "acao": 1},
        ]
        original = deepcopy(acessos)
        assert traduzir_permissoes_sondagem(acessos) == [1, 4, 5, 50]
        assert acessos == original

    def test_nao_combina_acoes_de_modulos_distintos(self) -> None:
        """Mantém a correspondência exata entre cada módulo e sua ação."""
        assert traduzir_permissoes_sondagem(
            [
                {"modulo_id": 16, "acao": 1},
                {"modulo_id": 17, "acao": 4},
            ]
        ) == [1, 8, 50]

    def test_preserva_os_quatro_tipos_de_acao_do_legado(self) -> None:
        """Traduz consulta, inclusão, exclusão e alteração por módulo."""
        for modulo in (16, 17):
            for acao in (1, 2, 3, 4):
                with self.subTest(modulo=modulo, acao=acao):
                    esperados = [acao if modulo == 16 else acao + 4]
                    if modulo == 16 and acao == 1:
                        esperados.append(50)
                    assert (
                        traduzir_permissoes_sondagem(
                            [{"modulo_id": modulo, "acao": acao}]
                        )
                        == esperados
                    )

    def test_sem_concessoes_do_sondagem_retorna_lista_vazia(self) -> None:
        """O catálogo cadastrado não concede ações ausentes na entrada."""
        for acessos in [
            [],
            [{"modulo_id": 10, "acao": 1}],
            [{"modulo_id": 20, "acao": 4}],
        ]:
            with self.subTest(acessos=acessos):
                assert traduzir_permissoes_sondagem(acessos) == []

    def test_acao_sem_correspondencia_no_catalogo(self) -> None:
        """Ignora um par sem código, preservando os demais acessos."""
        CodigoPermissaoSGP.objects.filter(
            sistema_id=1000, modulo_id=17, acao=4
        ).delete()
        assert traduzir_permissoes_sondagem(
            [
                {"modulo_id": 17, "acao": 4},
                {"modulo_id": 16, "acao": 1},
            ]
        ) == [1, 50]

    def test_traducao_geral_sgp_preserva_outros_modulos(self) -> None:
        """Mantém o comportamento do serviço já consumido pela API SGP."""
        acessos = [
            {"modulo_id": 16, "acao": 1},
            {"modulo_id": 10, "acao": 1},
        ]
        assert traduzir_permissoes_sgp(acessos) == [1, 10, 50]
        assert traduzir_permissoes_sondagem(acessos) == [1, 50]
