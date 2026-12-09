"""Contrato de emissão do JWT legado da Sondagem."""

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock, patch

import httpx
import jwt
import pytest
from django.urls import reverse
from rest_framework.response import Response
from rest_framework.test import APIClient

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
_CONFIRMACAO = "https://gateway.test/identidade-gateway/api/v1/eol-autenticacao/conta/validar/"


@pytest.fixture
def gateway(settings: Any) -> Iterator[Mock]:
    """Configura os serviços com credenciais distintas e simula o callback."""
    settings.API_KEY = "ms-token"
    settings.API_KEY_HEADER = "X-API-Key"
    settings.GATEWAY_MS_URL = "https://gateway.test"
    settings.API_KEY_GATEWAY_MS = "gateway"
    settings.API_KEY_GATEWAY_MS_HEADER = "X-Chave"
    settings.EOL_JWT_SIGNING_KEY = _CHAVE
    settings.EOL_JWT_ISSUER = "emissor"
    settings.EOL_JWT_AUDIENCE = "sondagem"
    with patch(
        "apps.autorizacao_sgp.services.token_sondagem.httpx.post"
    ) as consulta:
        consulta.return_value = httpx.Response(
            200,
            json={"valida": True},
            request=httpx.Request("POST", _CONFIRMACAO),
        )
        yield consulta


def _emitir(chave: str = "ms-token", **campos: Any) -> Response:
    """Solicita a emissão pela rota autenticada."""
    return APIClient().post(
        reverse("token-sondagem"),
        {**_ENTRADA, **campos},
        format="json",
        HTTP_X_API_KEY=chave,
    )


@pytest.mark.django_db
@pytest.mark.parametrize("modulos", [[], [16], [16, 17]])
def test_emite_com_permissoes_do_catalogo(
    gateway: Mock, settings: Any, modulos: list[int]
) -> None:
    """Confere claims, expiração e permissões usando o tradutor real."""
    settings.GATEWAY_MS_URL += "/identidade-gateway/"
    for modulo in modulos:
        CodigoPermissaoSGP.objects.create(
            sistema_id=1000, modulo_id=modulo, acao=1, codigo=modulo
        )
    acessos = [
        {
            "recurso": {
                "id": str(m),
                "atributos": {
                    "coresso_sis_id": ["1000"],
                    "coresso_mod_id": [str(m)],
                    "modulo_raiz": ["true"],
                },
            },
            "acoes": ["consultar"],
        }
        for m in modulos
    ]
    inicio = int(datetime.now(UTC).timestamp())
    resposta = _emitir(acessos=acessos)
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
    assert inicio <= claims["nbf"] <= int(datetime.now(UTC).timestamp())
    esperadas = {
        "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name": _ENTRADA[
            "login"
        ],
        **{
            campo: _ENTRADA[campo]
            for campo in ("login", "nome", "rf", "perfil")
        },
        "iss": "emissor",
        "aud": "sondagem",
        "nbf": claims["nbf"],
        "exp": claims["nbf"] + 3 * 60 * 60,
    }
    roles = [str(m) for m in modulos]
    if roles:
        esperadas["roles"] = roles[0] if len(roles) == 1 else roles
    assert claims == esperadas
    assert dados == {
        "token": dados["token"],
        "dataExpiracaoToken": datetime.fromtimestamp(
            claims["exp"], UTC
        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "permissoes": modulos,
    }
    gateway.assert_called_once_with(
        _CONFIRMACAO,
        json={"id_conta": _ENTRADA["id_conta"], "login": _ENTRADA["login"]},
        headers={"X-Chave": "gateway"},
        timeout=settings.GATEWAY_MS_TIMEOUT,
    )


@pytest.mark.parametrize(
    ("status_gateway", "corpo", "esperado"),
    [
        (200, {"valida": False}, 422),
        (200, {}, 503),
        (200, {"valida": "true"}, 503),
        (200, {"valida": 1}, 503),
        (200, [True], 503),
        (201, {"valida": True}, 503),
        (401, {"valida": True}, 503),
        (503, {}, 503),
    ],
)
def test_exige_confirmacao_positiva(
    gateway: Mock, status_gateway: int, corpo: Any, esperado: int
) -> None:
    """Rejeita a emissão antes de traduzir os acessos ou assinar."""
    gateway.return_value = httpx.Response(
        status_gateway, json=corpo, request=httpx.Request("POST", _CONFIRMACAO)
    )
    with patch(
        "apps.autorizacao_sgp.services.token_sondagem.traduzir_permissoes_sondagem"
    ) as traduzir:
        resposta = _emitir()
    traduzir.assert_not_called()
    assert resposta.status_code == esperado
    if esperado == 422:
        assert resposta["Content-Type"].split(";")[0] == "application/json"
        assert json.loads(resposta.content) == {"codigo": "conta_invalida"}


def test_timeout_no_gateway(gateway: Mock) -> None:
    """Impede a emissão quando a consulta expira."""
    gateway.side_effect = httpx.ReadTimeout("timeout")
    assert _emitir().status_code == 503


def test_json_invalido_no_gateway(gateway: Mock) -> None:
    """Impede a emissão quando a confirmação não contém JSON."""
    gateway.return_value = httpx.Response(
        200, text="invalido", request=httpx.Request("POST", _CONFIRMACAO)
    )
    assert _emitir().status_code == 503


@pytest.mark.parametrize("chave", ["", "incorreta"])
def test_exige_api_key(gateway: Mock, chave: str) -> None:
    """Recusa o pedido antes de chamar o gateway."""
    assert _emitir(chave=chave).status_code == 401
    gateway.assert_not_called()


def test_rejeita_pacote_invalido(gateway: Mock) -> None:
    """Valida o contrato do pacote antes da confirmação da conta."""
    assert _emitir(acessos=[{"acoes": []}]).status_code == 400
    gateway.assert_not_called()


def test_rejeita_recurso_sem_origem(gateway: Mock) -> None:
    """Devolve o erro da tradução no campo acessos após confirmar a conta."""
    acesso = {"recurso": {"id": "16", "atributos": {}}, "acoes": ["consultar"]}
    resposta = _emitir(acessos=[acesso])
    gateway.assert_called_once()
    assert resposta.status_code == 400
    assert json.loads(resposta.content) == {
        "acessos": "Recurso sem atributo de origem único."
    }


@pytest.mark.parametrize("campo", ["GATEWAY_MS_URL", "API_KEY_GATEWAY_MS"])
def test_configuracao_gateway_ausente(
    gateway: Mock, settings: Any, campo: str
) -> None:
    """Retorna 503 antes da consulta quando falta a URL ou a credencial."""
    setattr(settings, campo, "")
    assert _emitir().status_code == 503
    gateway.assert_not_called()


@pytest.mark.parametrize(
    "campo", ["EOL_JWT_ISSUER", "EOL_JWT_AUDIENCE", "EOL_JWT_SIGNING_KEY"]
)
def test_configuracao_jwt_ausente(
    gateway: Mock, settings: Any, campo: str
) -> None:
    """Exige emissor, audiência e chave para assinar o JWT legado."""
    setattr(settings, campo, "")
    assert _emitir().status_code == 503
    gateway.assert_called_once()


def test_falha_na_assinatura(gateway: Mock) -> None:
    """Retorna 503 sem entregar um token quando a assinatura falha."""
    with patch(
        "apps.autorizacao_sgp.services.token_sondagem.jwt.encode",
        side_effect=jwt.InvalidKeyError,
    ):
        resposta = _emitir()
    gateway.assert_called_once()
    assert resposta.status_code == 503
    assert resposta.content == b""
