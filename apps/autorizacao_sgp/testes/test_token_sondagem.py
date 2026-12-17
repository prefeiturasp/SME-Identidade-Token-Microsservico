"""Contrato de emissão do JWT legado da Sondagem."""

import json
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import httpx
import jwt
from django.test import override_settings
from django.urls import reverse
from rest_framework.response import Response
from rest_framework.test import APITestCase

from apps.autorizacao_sgp.models import CodigoPermissaoSGP

_CHAVE = "chave-sintetica-somente-para-os-testes"

_ENTRADA = {
    "id_conta": "id-do-provedor",
    "login": "Maria.Silva",
    "nome": "Maria Silva",
    "rf": "",
    "perfil": "aaaaaaaa-0000-0000-0000-000000000001",
    "acessos": [],
}

_CONFIRMACAO = (
    "https://gateway.test/identidade-gateway/api/v1/"
    "eol-autenticacao/conta/validar/"
)

_CLAIM_NOME = "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name"

_SERVICO = "apps.autorizacao_sgp.services.token_legado"


@override_settings(
    API_KEY="ms-token",
    API_KEY_HEADER="X-API-Key",
    GATEWAY_MS_URL="https://gateway.test",
    API_KEY_GATEWAY_MS="gateway",
    API_KEY_GATEWAY_MS_HEADER="X-Chave",
    GATEWAY_MS_TIMEOUT=2.5,
    EOL_JWT_SIGNING_KEY=_CHAVE,
    EOL_JWT_ISSUER="emissor",
    EOL_JWT_AUDIENCE="sondagem",
)
class TestTokenSondagem(APITestCase):
    """Verifica o contrato de emissão do JWT legado."""

    def setUp(self) -> None:
        """Simula a confirmação da conta pelo gateway."""
        self.gateway = self.enterContext(patch(f"{_SERVICO}.httpx.post"))

        self.gateway.return_value = httpx.Response(
            200,
            json={"valida": True},
            request=httpx.Request("POST", _CONFIRMACAO),
        )

    def _emitir(
        self,
        chave: str = "ms-token",
        **campos: Any,
    ) -> Response:
        """Solicita a emissão pela rota autenticada."""
        return self.client.post(
            reverse("token-sondagem"),
            {**_ENTRADA, **campos},
            format="json",
            HTTP_X_API_KEY=chave,
        )

    def _conferir_emissao(
        self,
        modulos: list[int],
    ) -> None:
        """Confere claims, expiração e permissões reais."""
        for modulo in modulos:
            CodigoPermissaoSGP.objects.create(
                sistema_id=1000,
                modulo_id=modulo,
                acao=1,
                codigo=modulo,
            )

        acessos = [
            {
                "recurso": {
                    "id": str(modulo),
                    "atributos": {
                        "coresso_sis_id": ["1000"],
                        "coresso_mod_id": [str(modulo)],
                        "modulo_raiz": ["true"],
                    },
                },
                "acoes": ["consultar"],
            }
            for modulo in modulos
        ]

        inicio = int(datetime.now(UTC).timestamp())

        resposta = self._emitir(acessos=acessos)

        assert resposta.status_code == 200
        assert resposta["Content-Type"].split(";")[0] == "application/json"

        dados = json.loads(resposta.content)

        claims = jwt.decode(
            dados["token"],
            _CHAVE,
            algorithms=["HS256"],
            audience="sondagem",
            issuer="emissor",
        )

        assert inicio <= claims["nbf"]
        assert claims["nbf"] <= int(datetime.now(UTC).timestamp())

        permissoes = [modulo for modulo in modulos if modulo in (16, 17)]

        esperadas = {
            _CLAIM_NOME: _ENTRADA["login"],
            **{
                campo: _ENTRADA[campo]
                for campo in (
                    "login",
                    "nome",
                    "rf",
                    "perfil",
                )
            },
            "iss": "emissor",
            "aud": "sondagem",
            "nbf": claims["nbf"],
            "exp": claims["nbf"] + 3 * 60 * 60,
        }

        roles = [str(modulo) for modulo in permissoes]

        if roles:
            esperadas["roles"] = roles[0] if len(roles) == 1 else roles

        assert claims == esperadas

        assert dados == {
            "token": dados["token"],
            "dataExpiracaoToken": datetime.fromtimestamp(
                claims["exp"],
                UTC,
            ).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "permissoes": permissoes,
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

    def test_emite_sem_permissoes(self) -> None:
        """Omite roles quando não há concessões."""
        self._conferir_emissao([])

    def test_emite_com_uma_permissao(self) -> None:
        """Representa uma única permissão como texto."""
        self._conferir_emissao([16])

    @override_settings(
        GATEWAY_MS_URL=("https://gateway.test/identidade-gateway/")
    )
    def test_emite_com_varias_permissoes(self) -> None:
        """Emite roles como lista e preserva o prefixo."""
        self._conferir_emissao([16, 17])

    def test_ignora_modulos_externos_a_sondagem(self) -> None:
        """Preserva o filtro dos módulos 16 e 17."""
        self._conferir_emissao([16, 17, 30])

    def test_exige_confirmacao_positiva(self) -> None:
        """Rejeita a emissão antes de traduzir ou assinar."""
        cenarios = [
            (200, {"valida": False}, 422),
            (200, {}, 503),
            (200, {"valida": "true"}, 503),
            (200, {"valida": 1}, 503),
            (200, [True], 503),
            (201, {"valida": True}, 503),
            (401, {"valida": True}, 503),
            (503, {}, 503),
        ]

        for status_gateway, corpo, esperado in cenarios:
            with self.subTest(
                status_gateway=status_gateway,
                corpo=corpo,
            ):
                self.gateway.return_value = httpx.Response(
                    status_gateway,
                    json=corpo,
                    request=httpx.Request(
                        "POST",
                        _CONFIRMACAO,
                    ),
                )

                with patch(
                    "apps.autorizacao_sgp.services."
                    "token_sondagem."
                    "traduzir_permissoes_sondagem"
                ) as traduzir:
                    resposta = self._emitir()

                traduzir.assert_not_called()

                assert resposta.status_code == esperado

                if esperado == 422:
                    assert (
                        resposta["Content-Type"].split(";")[0]
                        == "application/json"
                    )

                    assert json.loads(resposta.content) == {
                        "codigo": "conta_invalida"
                    }

    def test_timeout_no_gateway(self) -> None:
        """Impede a emissão quando a consulta expira."""
        self.gateway.side_effect = httpx.ReadTimeout("timeout")

        assert self._emitir().status_code == 503

    def test_json_invalido_no_gateway(self) -> None:
        """Impede a emissão sem confirmação em JSON."""
        self.gateway.return_value = httpx.Response(
            200,
            text="invalido",
            request=httpx.Request(
                "POST",
                _CONFIRMACAO,
            ),
        )

        assert self._emitir().status_code == 503

    def test_exige_api_key(self) -> None:
        """Recusa pedidos não autenticados."""
        for chave in ("", "incorreta"):
            with self.subTest(chave=chave):
                assert self._emitir(chave=chave).status_code == 401

                self.gateway.assert_not_called()

    def test_rejeita_pacote_invalido(self) -> None:
        """Valida o pacote antes de confirmar a conta."""
        resposta = self._emitir(acessos=[{"acoes": []}])

        assert resposta.status_code == 400
        self.gateway.assert_not_called()

    def test_rejeita_recurso_sem_origem(self) -> None:
        """Retorna erro de tradução para recurso sem origem."""
        acesso = {
            "recurso": {
                "id": "16",
                "atributos": {},
            },
            "acoes": ["consultar"],
        }

        resposta = self._emitir(acessos=[acesso])

        self.gateway.assert_called_once()

        assert resposta.status_code == 400

        assert json.loads(resposta.content) == {
            "acessos": "Recurso sem atributo de origem único."
        }

    def test_configuracao_gateway_ausente(self) -> None:
        """Exige URL e credencial de confirmação."""
        campos = (
            "GATEWAY_MS_URL",
            "API_KEY_GATEWAY_MS",
        )

        for campo in campos:
            with (
                self.subTest(campo=campo),
                self.settings(**{campo: ""}),
            ):
                assert self._emitir().status_code == 503
                self.gateway.assert_not_called()

    def test_configuracao_jwt_ausente(self) -> None:
        """Exige emissor, audiência e chave de assinatura."""
        campos = (
            "EOL_JWT_ISSUER",
            "EOL_JWT_AUDIENCE",
            "EOL_JWT_SIGNING_KEY",
        )

        for campo in campos:
            with (
                self.subTest(campo=campo),
                self.settings(**{campo: ""}),
            ):
                self.gateway.reset_mock()

                assert self._emitir().status_code == 503
                self.gateway.assert_called_once()

    def test_falha_na_assinatura(self) -> None:
        """Não retorna token quando a assinatura falha."""
        with patch(
            f"{_SERVICO}.jwt.encode",
            side_effect=jwt.InvalidKeyError,
        ):
            resposta = self._emitir()

        self.gateway.assert_called_once()

        assert resposta.status_code == 503
        assert resposta.content == b""
