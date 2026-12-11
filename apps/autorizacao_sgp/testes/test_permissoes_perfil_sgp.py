"""Catalogo legado e traducao de acessos independentes do provedor."""

from typing import Any
from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase, override_settings
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from apps.atributos_complementares.models import AtributoComplementarUsuario
from apps.autorizacao_sgp.models import CodigoPermissaoSGP
from apps.autorizacao_sgp.services.sincronizacao import (
    sincronizar_codigos_permissoes_sgp,
)

BATCH = "/identidade-token/api/v1/etl/push-batch"
URL = "/identidade-token/api/v1/autorizacao-sgp/permissoes/traduzir/"
CODIGOS = [
    {"codigo": 10, "modulo_id": 1, "acao": 1},
    {"codigo": 11, "modulo_id": 1, "acao": 4},
    {"codigo": 12, "modulo_id": 2, "acao": 1},
]


@override_settings(API_KEY="teste")
class TestCatalogoPermissoesSgp(TestCase):
    """Valida traducao exata de pares e compatibilidade do lote existente."""

    def setUp(self) -> None:
        """Prepara o cliente autenticado sem cadastrar usuarios."""
        self.cliente = APIClient()
        self.cliente.credentials(HTTP_X_API_KEY="teste")

    def publicar(self, codigos: list[dict[str, int]]) -> Any:
        """Publica o catálogo pela seção opcional do lote existente.

        Args:
            codigos: Códigos de permissão que compõem o catálogo de teste.

        Returns:
            Resposta HTTP da publicação do lote.
        """
        return self.cliente.post(
            BATCH,
            {"usuarios": [], "codigos_permissoes_sgp": codigos},
            format="json",
        )

    def test_carga_idempotente_e_traducao_exata(self) -> None:
        """Traduz somente pares concedidos pelo Gateway."""
        assert self.publicar(CODIGOS).json()["codigos_permissoes_sgp"] == {
            "processados": 3,
            "criados": 3,
            "atualizados": 0,
            "removidos": 0,
        }
        assert (
            self.publicar(CODIGOS).json()["codigos_permissoes_sgp"][
                "atualizados"
            ]
            == 3
        )
        resposta = self.cliente.post(
            URL,
            {
                "acessos": [
                    {"modulo_id": 1, "acao": 1},
                    {"modulo_id": 2, "acao": 4},
                    {"modulo_id": 1, "acao": 1},
                    {"modulo_id": 99, "acao": 1},
                ]
            },
            format="json",
        )
        assert resposta.status_code == 200
        assert resposta.json() == [10]
        assert (
            self.cliente.post(URL, {"acessos": []}, format="json").json() == []
        )

    def test_codigos_multiplos_e_isolamento_de_sistemas(self) -> None:
        """Retorna todos os codigos do par apenas no sistema SGP."""
        CodigoPermissaoSGP.objects.create(
            sistema_id=176, codigo=99, modulo_id=1, acao=1
        )
        self.publicar(CODIGOS + [{"codigo": 13, "modulo_id": 1, "acao": 1}])
        assert self.cliente.post(
            URL, {"acessos": [{"modulo_id": 1, "acao": 1}]}, format="json"
        ).json() == [10, 13]
        assert (
            self.publicar([]).json()["codigos_permissoes_sgp"]["removidos"]
            == 4
        )
        assert CodigoPermissaoSGP.objects.get().sistema_id == 176

    def test_atualiza_mapeamento_e_remove_codigos_omitidos(self) -> None:
        """Reconcilia o catalogo sem preservar entradas excluidas na origem."""
        self.publicar(CODIGOS)
        dados = [{"codigo": 10, "modulo_id": 9, "acao": 2}]
        assert (
            self.publicar(dados).json()["codigos_permissoes_sgp"]["removidos"]
            == 2
        )
        registro = CodigoPermissaoSGP.objects.get()
        assert registro.modulo_id == 9 and registro.acao == 2

    def test_omissao_preserva_catalogo_e_resposta_antiga(self) -> None:
        """Lotes anteriores continuam com os mesmos totais e comportamento."""
        self.publicar(CODIGOS)
        resposta = self.cliente.post(BATCH, {"usuarios": []}, format="json")
        assert resposta.json() == {
            "processados": 0,
            "criados": 0,
            "atualizados": 0,
        }
        assert CodigoPermissaoSGP.objects.count() == 3

    def test_cargas_invalidas_nao_gravam_usuarios(self) -> None:
        """Valida codigos e duplicatas antes de gravar o lote."""
        cargas = [
            [{"codigo": 2**31, "modulo_id": 1, "acao": 1}],
            [{"codigo": True, "modulo_id": 1, "acao": 1}],
            [{"codigo": 1, "modulo_id": 1, "acao": 5}],
            [CODIGOS[0], CODIGOS[0]],
        ]
        for carga in cargas:
            with self.subTest(carga=carga):
                resposta = self.cliente.post(
                    BATCH,
                    {
                        "usuarios": [{"rf": "1234567"}],
                        "codigos_permissoes_sgp": carga,
                    },
                    format="json",
                )
                assert resposta.status_code == 400
                assert not AtributoComplementarUsuario.objects.exists()
                assert not CodigoPermissaoSGP.objects.exists()

    def test_falha_reverte_lote_misto(self) -> None:
        """Falha no catalogo desfaz tambem os atributos do mesmo lote."""
        with (
            patch(
                "apps.atributos_complementares.api.views.sincronizar_codigos_permissoes_sgp",
                side_effect=DatabaseError("simulado"),
            ),
            self.assertRaises(DatabaseError),
        ):
            self.cliente.post(
                BATCH,
                {
                    "usuarios": [{"rf": "1234567"}],
                    "codigos_permissoes_sgp": [],
                },
                format="json",
            )
        assert not AtributoComplementarUsuario.objects.exists()

    def test_servico_preserva_catalogo_quando_falha(self) -> None:
        """A substituicao integral e transacional."""
        self.publicar(CODIGOS)
        with (
            patch.object(
                CodigoPermissaoSGP.objects,
                "bulk_create",
                side_effect=DatabaseError("simulado"),
            ),
            self.assertRaises(DatabaseError),
        ):
            sincronizar_codigos_permissoes_sgp(
                [{"codigo": 99, "modulo_id": 9, "acao": 1}]
            )
        assert CodigoPermissaoSGP.objects.count() == 3

    def test_autenticacao_e_validacao_da_traducao(self) -> None:
        """Exige chave e rejeita acoes invalidas sem retornar codigos."""
        assert APIClient().post(URL, {}, format="json").status_code == 401
        assert APIClient().post(BATCH, {}, format="json").status_code == 401
        for corpo in [
            {},
            {"acessos": [{"modulo_id": 1, "acao": 5}]},
            {"acessos": [{"acao": 1}]},
        ]:
            assert (
                self.cliente.post(URL, corpo, format="json").status_code == 400
            )

    def test_convivencia_com_recuperacao_de_senha(self) -> None:
        """As secoes do lote continuam independentes."""
        resposta = self.cliente.post(
            BATCH,
            {
                "usuarios": [],
                "codigos_permissoes_sgp": CODIGOS,
                "sistemas_recuperacao_senha": [
                    {
                        "codigo_sistema": 1,
                        "nome_sistema": "SGP",
                        "pagina_recuperacao_senha": "https://sgp.example/redefinir/",
                    }
                ],
            },
            format="json",
        )
        assert resposta.status_code == 200
        assert resposta.json()["sistemas_recuperacao_senha"]["criados"] == 1
        assert resposta.json()["codigos_permissoes_sgp"]["criados"] == 3

    def test_schema_preserva_rotas_anteriores(self) -> None:
        """Documenta a traducao preservando as rotas de usuarios."""
        schema = SchemaGenerator().get_schema(request=None, public=True)
        assert schema is not None
        paths = schema["paths"]
        assert (
            paths[URL]["post"]["responses"]["200"]["content"][
                "application/json"
            ]["schema"]["type"]
            == "array"
        )
        assert "/identidade-token/api/v1/perfis/{usuario_id}/" in paths
