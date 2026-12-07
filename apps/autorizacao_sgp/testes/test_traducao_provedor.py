"""Equivalências legadas de recursos e ações do provedor de autorização."""

from copy import deepcopy
from typing import Any

from django.test import TestCase, override_settings
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from apps.autorizacao_sgp.api.serializers import TraduzirPermissoesSerializer
from apps.autorizacao_sgp.models import CodigoPermissaoSGP
from apps.autorizacao_sgp.services.grupos_e_permissoes import (
    traduzir_permissoes_sgp,
    traduzir_permissoes_sondagem,
)

URL = "/identidade-token/api/v1/autorizacao-sgp/permissoes/traduzir/"
URL_SONDAGEM = (
    "/identidade-token/api/v1/autorizacao-sgp/permissoes/sondagem/traduzir/"
)


def acesso_recurso(
    modulo: int = 16, acoes: list[str] | None = None, *, raiz: bool = True
) -> dict[str, Any]:
    """Monta uma concessão com identidade opaca e atributos de origem.

    Args:
        modulo: Identificador de origem do módulo.
        acoes: Ações concedidas sobre o recurso.
        raiz: Indica se o módulo não possui pai.

    Returns:
        Recurso e ações no contrato independente do provedor.
    """
    return {
        "recurso": {
            "id": f"recurso-{modulo}",
            "atributos": {
                "coresso_sis_id": ["1000"],
                "coresso_mod_id": [str(modulo)],
                "modulo_raiz": ["true" if raiz else "false"],
            },
        },
        "acoes": ["consultar"] if acoes is None else acoes,
    }


@override_settings(API_KEY="teste")
class TestTraducaoProvedor(TestCase):
    """Confere os contratos de tradução do SGP e do Sondagem."""

    @classmethod
    def setUpTestData(cls) -> None:
        """Prepara os quatro tipos de ação em três módulos distintos."""
        CodigoPermissaoSGP.objects.bulk_create(
            [
                CodigoPermissaoSGP(
                    sistema_id=1000,
                    codigo=modulo * 10 + acao,
                    modulo_id=modulo,
                    acao=acao,
                )
                for modulo in (10, 16, 17)
                for acao in (1, 2, 3, 4)
            ]
        )

    def setUp(self) -> None:
        """Autentica o consumidor do endpoint de tradução."""
        self.cliente = APIClient()
        self.cliente.credentials(HTTP_X_API_KEY="teste")

    def test_equivalencias_dos_quatro_nomes_de_acao(self) -> None:
        """Relaciona cada nome de ação ao seu código no contrato legado."""
        for acao, codigo in [
            ("consultar", 161),
            ("inserir", 162),
            ("excluir", 163),
            ("alterar", 164),
        ]:
            with self.subTest(acao=acao):
                resposta = self.cliente.post(
                    URL,
                    {"acessos": [acesso_recurso(16, [acao])]},
                    format="json",
                )
                assert resposta.status_code == 200
                assert resposta.json() == [codigo]

    def test_recurso_independe_de_id_e_preserva_pares_exatos(self) -> None:
        """Usa atributos de origem sem combinar ações entre recursos."""
        acessos = [acesso_recurso(16), acesso_recurso(17, ["alterar"])]
        acessos[0]["recurso"]["id"] = "identidade-opaca-sem-formato-legado"
        original = deepcopy(acessos)
        assert traduzir_permissoes_sgp(acessos) == [161, 174]
        assert acessos == original
        assert traduzir_permissoes_sgp(acessos + acessos) == [161, 174]

    def test_modulos_filho_nao_participam_da_traducao(self) -> None:
        """Aplica o recorte de módulos raiz na equivalência legada."""
        acessos = [acesso_recurso(16, raiz=False), acesso_recurso(17)]
        assert traduzir_permissoes_sgp(acessos) == [171]
        assert traduzir_permissoes_sondagem(acessos) == [171]

    def test_sondagem_restringe_modulos_apos_a_equivalencia(self) -> None:
        """A consulta geral mantém módulos que não pertencem ao Sondagem."""
        acessos = [acesso_recurso(10), acesso_recurso(16), acesso_recurso(17)]
        assert traduzir_permissoes_sgp(acessos) == [101, 161, 171]
        assert traduzir_permissoes_sondagem(acessos) == [161, 171]

    def test_endpoint_sondagem_traduz_apenas_seus_modulos(self) -> None:
        """Traduz recursos e acessos numéricos com o recorte do Sondagem."""
        acessos = [
            acesso_recurso(10),
            {"modulo_id": 17, "acao": 4},
            acesso_recurso(16),
            acesso_recurso(17, raiz=False),
            acesso_recurso(16),
        ]
        resposta = self.cliente.post(
            URL_SONDAGEM, {"acessos": acessos}, format="json"
        )
        assert resposta.status_code == 200
        assert resposta.json() == [161, 174]
        resposta = self.cliente.post(
            URL_SONDAGEM, {"acessos": []}, format="json"
        )
        assert resposta.status_code == 200
        assert resposta.json() == []

    def test_endpoint_sondagem_rejeita_acessos_invalidos(self) -> None:
        """Retorna 400 para erros de estrutura ou de equivalência."""
        for acesso in [None, acesso_recurso(16, ["executar"])]:
            with self.subTest(acesso=acesso):
                resposta = self.cliente.post(
                    URL_SONDAGEM, {"acessos": [acesso]}, format="json"
                )
                assert resposta.status_code == 400
                assert "acessos" in resposta.json()

    def test_endpoint_sondagem_exige_api_key(self) -> None:
        """Protege a nova rota com a autenticação padrão do serviço."""
        resposta = APIClient().post(
            URL_SONDAGEM, {"acessos": []}, format="json"
        )
        assert resposta.status_code == 401

    def test_sem_correspondencia_no_catalogo(self) -> None:
        """Ignora módulo sem código e aceita ausência de concessões."""
        assert traduzir_permissoes_sgp([acesso_recurso(99)]) == []
        assert traduzir_permissoes_sondagem([]) == []

    def test_equivalencias_invalidas_retornam_400(self) -> None:
        """Distingue metadados inválidos de ausência de permissões."""
        for atributo, valor in [
            ("coresso_sis_id", ["176"]),
            ("coresso_mod_id", ["invalido"]),
            ("coresso_mod_id", []),
            ("coresso_mod_id", ["16", "17"]),
        ]:
            with self.subTest(atributo=atributo, valor=valor):
                acesso = acesso_recurso()
                acesso["recurso"]["atributos"][atributo] = valor
                resposta = self.cliente.post(
                    URL, {"acessos": [acesso]}, format="json"
                )
                assert resposta.status_code == 400
        resposta = self.cliente.post(
            URL, {"acessos": [acesso_recurso(16, ["executar"])]}, format="json"
        )
        assert resposta.status_code == 400

    def test_validacao_estrutural_das_concessoes(self) -> None:
        """Rejeita concessões incompletas e formatos conflitantes."""
        for acesso in [
            None,
            "invalido",
            {"acoes": ["consultar"]},
            {"recurso": {"id": "recurso", "atributos": {}}},
            acesso_recurso(16, []),
            {**acesso_recurso(), "modulo_id": 16, "acao": 1},
        ]:
            with self.subTest(acesso=acesso):
                resposta = self.cliente.post(
                    URL, {"acessos": [acesso]}, format="json"
                )
                assert resposta.status_code == 400

    def test_formato_anterior_continua_aceito(self) -> None:
        """Preserva o contrato numérico anterior durante a transição."""
        corpo = {"acessos": [{"modulo_id": 16, "acao": 1}]}
        resposta = self.cliente.post(URL, corpo, format="json")
        assert resposta.status_code == 200 and resposta.json() == [161]
        entrada = TraduzirPermissoesSerializer(data=corpo)
        assert entrada.is_valid(), entrada.errors
        assert entrada.data == corpo

    def test_schema_documenta_os_dois_formatos(self) -> None:
        """Publica o contrato de recurso e a compatibilidade numérica."""
        schema = SchemaGenerator().get_schema(request=None, public=True)
        assert schema is not None
        formatos = schema["components"]["schemas"]["AcessoPermissao"]["oneOf"]
        assert {item["$ref"].rsplit("/", 1)[-1] for item in formatos} == {
            "AcessoRecurso",
            "AcessoModulo",
        }
