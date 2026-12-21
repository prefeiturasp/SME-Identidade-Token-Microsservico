"""Testes do contrato de emissão do JWT legado do SGP."""

import json
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch
from uuid import UUID

import httpx
import jwt
from django.test import override_settings
from django.urls import reverse
from rest_framework.response import Response
from rest_framework.test import APITestCase

from apps.autorizacao_sgp.models import CodigoPermissaoSGP
from apps.autorizacao_sgp.services.token_legado import (
    gerar_token_legado,
)

_CHAVE = "chave-sintetica-exclusiva-para-os-testes"

_CLAIM_NOME = "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name"

_CONFIRMACAO = (
    "https://gateway.test/identidade-gateway/api/v1/"
    "eol-autenticacao/conta/validar/"
)

_ENTRADA = {
    "id_conta": "id-do-provedor",
    "login": "1234567",
    "nome": "Maria Silva",
    "rf": "1234567",
    "perfil": "aaaaaaaa-0000-0000-0000-000000000001",
}

_SERVICO = "apps.autorizacao_sgp.services.token_legado"


def _acesso(
    modulo: int,
    *,
    raiz: bool = True,
    acoes: list[str] | None = None,
) -> dict[str, Any]:
    """Constrói uma concessão no contrato do provedor.

    Args:
        modulo: Identificador do módulo no CoreSSO.
        raiz: Indica se o módulo é raiz.
        acoes: Ações concedidas sobre o recurso.

    Returns:
        Concessão com os atributos de origem.
    """
    return {
        "recurso": {
            "id": str(modulo),
            "atributos": {
                "coresso_sis_id": ["1000"],
                "coresso_mod_id": [str(modulo)],
                "modulo_raiz": ["true" if raiz else "false"],
            },
        },
        "acoes": (["consultar"] if acoes is None else acoes),
    }


@override_settings(
    API_KEY="ms-token",
    API_KEY_HEADER="X-API-Key",
    GATEWAY_MS_URL="https://gateway.test",
    API_KEY_GATEWAY_MS="gateway",
    API_KEY_GATEWAY_MS_HEADER="X-Chave",
    GATEWAY_MS_TIMEOUT=2.5,
    EOL_JWT_SIGNING_KEY=_CHAVE,
    EOL_JWT_ISSUER="emissor",
    EOL_JWT_AUDIENCE="audiencia",
)
class TestTokenSGP(APITestCase):
    """Verifica a emissão do JWT no contexto legado do SGP."""

    def setUp(self) -> None:
        """Prepara a confirmação de identidade simulada."""
        self.gateway = self.enterContext(patch(f"{_SERVICO}.httpx.post"))

        self.gateway.return_value = httpx.Response(
            200,
            json={"valida": True},
            request=httpx.Request(
                "POST",
                _CONFIRMACAO,
            ),
        )

    @staticmethod
    def _ler_json(resposta: Response) -> dict[str, Any]:
        """Desserializa o conteúdo JSON da resposta HTTP."""
        dados: object = json.loads(resposta.content)

        assert isinstance(dados, dict)

        return dados

    def _emitir(
        self,
        chave: str = "ms-token",
        **campos: Any,
    ) -> Response:
        """Solicita a emissão do JWT pela rota autenticada."""
        return self.client.post(
            reverse("token-sgp"),
            {
                **_ENTRADA,
                "acessos": [_acesso(30)],
                **campos,
            },
            format="json",
            HTTP_X_API_KEY=chave,
        )

    def _decodificar(
        self,
        resposta: Response,
    ) -> dict[str, Any]:
        """Valida a assinatura e recupera as claims emitidas."""
        assert resposta.status_code == 200

        dados = self._ler_json(resposta)
        token = dados["token"]

        assert isinstance(token, str)

        claims: object = jwt.decode(
            token,
            _CHAVE,
            algorithms=["HS256"],
            audience="audiencia",
            issuer="emissor",
        )

        assert isinstance(claims, dict)

        return claims

    def test_emite_token_com_todos_os_modulos_raiz(self) -> None:
        """Inclui permissões de módulos externos à Sondagem."""
        for modulo in (16, 17, 30, 40):
            CodigoPermissaoSGP.objects.create(
                sistema_id=1000,
                modulo_id=modulo,
                acao=1,
                codigo=modulo,
            )

        inicio = int(datetime.now(UTC).timestamp())

        resposta = self._emitir(
            acessos=[
                _acesso(16),
                _acesso(17),
                _acesso(30),
                _acesso(40, raiz=False),
            ]
        )

        claims = self._decodificar(resposta)

        assert claims == {
            _CLAIM_NOME: _ENTRADA["login"],
            "login": _ENTRADA["login"],
            "nome": _ENTRADA["nome"],
            "rf": _ENTRADA["rf"],
            "perfil": _ENTRADA["perfil"],
            "roles": ["16", "17", "30"],
            "iss": "emissor",
            "aud": "audiencia",
            "nbf": claims["nbf"],
            "exp": claims["nbf"] + 180 * 60,
        }

        assert inicio <= claims["nbf"]
        assert claims["nbf"] <= int(datetime.now(UTC).timestamp())

        dados = self._ler_json(resposta)
        assert dados == {
            "token": dados["token"],
            "dataExpiracaoToken": datetime.fromtimestamp(
                claims["exp"],
                UTC,
            ).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "permissoes": [16, 17, 30],
        }

        self.gateway.assert_called_once_with(
            _CONFIRMACAO,
            json={
                "id_conta": _ENTRADA["id_conta"],
                "login": _ENTRADA["login"],
            },
            headers={"X-Chave": "gateway"},
            timeout=2.5,
        )

    def test_emite_uma_permissao_como_string(self) -> None:
        """Preserva a representação legada de uma única role."""
        CodigoPermissaoSGP.objects.create(
            sistema_id=1000,
            modulo_id=30,
            acao=1,
            codigo=101,
        )

        resposta = self._emitir()
        claims = self._decodificar(resposta)

        assert claims["roles"] == "101"
        assert self._ler_json(resposta)["permissoes"] == [101]

    def test_emite_sem_correspondencia_no_catalogo(self) -> None:
        """Emite JWT sem roles quando os acessos são elegíveis."""
        resposta = self._emitir()
        claims = self._decodificar(resposta)

        assert "roles" not in claims
        assert self._ler_json(resposta)["permissoes"] == []

    def test_rejeita_perfil_sem_acessos_elegiveis(self) -> None:
        """Distingue falta de concessões de falta de códigos."""
        cenarios: tuple[list[dict[str, Any]], ...] = (
            [],
            [_acesso(30, raiz=False)],
        )

        for acessos in cenarios:
            with self.subTest(acessos=acessos):
                resposta = self._emitir(
                    acessos=acessos,
                )

                assert resposta.status_code == 400

                assert self._ler_json(resposta) == {
                    "acessos": "Perfil sem acessos elegíveis."
                }

    def test_rejeita_recurso_sem_acoes(self) -> None:
        """Recusa concessões que não possuem ações."""
        resposta = self._emitir(
            acessos=[_acesso(30, acoes=[])],
        )

        assert resposta.status_code == 400
        self.gateway.assert_not_called()

    def test_adiciona_claims_administrativas(self) -> None:
        """Inclui os dados administrativos sem alterar as roles."""
        CodigoPermissaoSGP.objects.create(
            sistema_id=1000,
            modulo_id=30,
            acao=1,
            codigo=101,
        )

        resposta = self._emitir(
            login_adm="7654321",
            nome_adm="João Silva",
        )

        claims = self._decodificar(resposta)

        assert claims["login"] == _ENTRADA["login"]
        assert claims["nome"] == _ENTRADA["nome"]
        assert claims["roles"] == "101"
        assert claims["login_adm_suporte"] == "7654321"
        assert claims["nome_adm_suporte"] == "João Silva"

        assert self._ler_json(resposta)["permissoes"] == [101]

    def test_omite_claims_quando_nao_ha_login_adm(self) -> None:
        """Ignora nome administrativo sem identificação de login."""
        for login_adm in (None, ""):
            with self.subTest(login_adm=login_adm):
                resposta = self._emitir(
                    login_adm=login_adm,
                    nome_adm="João Silva",
                )

                claims = self._decodificar(resposta)

                assert "login_adm_suporte" not in claims
                assert "nome_adm_suporte" not in claims

    def test_rejeita_administrador_sem_nome_resolvido(self) -> None:
        """Recusa o pacote quando falta o nome administrativo."""
        resposta = self._emitir(
            login_adm="7654321",
            nome_adm=None,
        )

        assert resposta.status_code == 400
        assert "nome_adm" in self._ler_json(resposta)

        self.gateway.assert_not_called()

    def test_preserva_nome_administrativo_vazio(self) -> None:
        """Preserva nome vazio quando já resolvido pelo gateway."""
        resposta = self._emitir(
            login_adm="7654321",
            nome_adm="",
        )

        claims = self._decodificar(resposta)

        assert claims["login_adm_suporte"] == "7654321"
        assert claims["nome_adm_suporte"] == ""

    def test_rejeita_conta_nao_confirmada(self) -> None:
        """Impede a emissão quando o gateway recusa a conta."""
        self.gateway.return_value = httpx.Response(
            200,
            json={"valida": False},
            request=httpx.Request(
                "POST",
                _CONFIRMACAO,
            ),
        )

        resposta = self._emitir()

        assert resposta.status_code == 422
        assert self._ler_json(resposta) == {"codigo": "conta_invalida"}

    def test_timeout_na_confirmacao(self) -> None:
        """Retorna indisponibilidade quando a confirmação expira."""
        self.gateway.side_effect = httpx.ReadTimeout("timeout")

        resposta = self._emitir()

        assert resposta.status_code == 503

    def test_exige_api_key(self) -> None:
        """Bloqueia consumidores não autenticados."""
        for chave in ("", "incorreta"):
            with self.subTest(chave=chave):
                resposta = self._emitir(chave=chave)

                assert resposta.status_code == 401

        self.gateway.assert_not_called()

    def test_falha_na_assinatura(self) -> None:
        """Não entrega token quando a assinatura falha."""
        with patch(
            f"{_SERVICO}.jwt.encode",
            side_effect=jwt.InvalidKeyError,
        ):
            resposta = self._emitir()

        assert resposta.status_code == 503
        assert resposta.content == b""

    def test_gerador_rejeita_administrador_sem_nome(self) -> None:
        """Impede a assinatura quando o nome adm não foi resolvido."""
        with patch(f"{_SERVICO}.jwt.encode") as assinar:
            with self.assertRaisesRegex(
                ValueError,
                "Nome do administrador não resolvido.",
            ):
                gerar_token_legado(
                    login=_ENTRADA["login"],
                    nome=_ENTRADA["nome"],
                    rf=_ENTRADA["rf"],
                    perfil=UUID(_ENTRADA["perfil"]),
                    permissoes=[101],
                    configuracao=("emissor", "audiencia", _CHAVE),
                    login_adm="7654321",
                    nome_adm=None,
                )

            assinar.assert_not_called()
