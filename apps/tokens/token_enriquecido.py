"""Compõe e assina o JWT enriquecido do Token-MS."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from django.conf import settings

from apps.perfil.models import ProjecaoUsuario
from apps.tokens.libs.jwt_chaves import obter_chave_privada

_ISSUER = "sme-token-ms"


def _vinculos_funcionais(
    projecao_usuario: ProjecaoUsuario,
) -> list[dict[str, Any]]:
    """Monta a claim de vínculos funcionais vigentes de um servidor.

    O vínculo entre ``ProjecaoUsuario`` e ``AtributoComplementarUsuario``
    é best-effort (resolvido por RF/CPF em ``servicos.sincronizar_lote``
    do app ``atributos_complementares`` — pode não existir ainda),
    então o resultado é vazio quando não há atributo complementar
    associado. Um servidor pode ter múltiplos vínculos simultâneos
    (cargo base, cargo sobreposto, função/atividade), por isso a claim
    é uma lista, no mesmo padrão de ``perfis``/``permissoes``.
    """
    atributo = projecao_usuario.atributos_complementares.first()
    if atributo is None:
        return []
    return [
        {
            "tipo_vinculo": vinculo.tipo_vinculo,
            "cargo_codigo": vinculo.cargo_codigo,
            "cargo_nome": vinculo.cargo_nome,
            "unidade_codigo": vinculo.unidade_codigo,
            "unidade_nome": vinculo.unidade_nome,
            "dre_codigo": vinculo.dre_codigo,
            "situacao": vinculo.situacao,
        }
        for vinculo in atributo.vinculos.filter(vigente=True)
    ]


def compor_token_enriquecido(
    conta_identidade: dict[str, Any],
    projecao_usuario: ProjecaoUsuario | None,
    perfil: str | None = None,
) -> tuple[str, datetime, list[dict[str, Any]]]:
    """Compõe e assina um JWT enriquecido.

    Args:
        conta_identidade: Dados normalizados da conta fornecidos pelo Gateway.
        projecao_usuario: Projeção do usuário utilizada para enriquecer token.
        perfil: Identificador do perfil selecionado.

    Returns:
        Uma tupla contendo o JWT assinado, sua data de expiração
        e as permissões associadas ao usuário.
    """
    agora = datetime.now(UTC)
    ttl = settings.JWT_ENRIQUECIDO_TTL_SEGUNDOS
    expiracao = agora + timedelta(seconds=ttl)

    claims: dict[str, Any] = {
        "iss": _ISSUER,
        "iat": int(agora.timestamp()),
        "exp": int(expiracao.timestamp()),
        "sub": str(conta_identidade.get("kc_user_id", "")),
        "preferred_username": conta_identidade.get("username", ""),
        "email": conta_identidade.get("email"),
        "rf": conta_identidade.get("rf"),
        "cpf": conta_identidade.get("cpf"),
        "perfis": [],
        "permissoes": [],
    }

    if projecao_usuario:
        claims.update(
            {
                "rf": projecao_usuario.rf,
                "nome": projecao_usuario.nome,
                "cpf": projecao_usuario.cpf,
                "situacao": projecao_usuario.situacao,
                "dre_codigo": projecao_usuario.dre_codigo,
                "contrato_externo": projecao_usuario.contrato_externo,
                "vinculos": _vinculos_funcionais(projecao_usuario),
                "perfis": [
                    {
                        "id": str(perfil_usuario.id),
                        "nome": perfil_usuario.nome,
                        "ativo": perfil_usuario.ativo,
                    }
                    for perfil_usuario in projecao_usuario.perfis.all()
                ],
                "permissoes": [
                    {
                        "sistema_id": permissao.sistema_id,
                        "sistema_nome": permissao.sistema_nome,
                        "modulo_id": permissao.modulo_id,
                        "modulo_nome": permissao.modulo_nome,
                        "consultar": permissao.consultar,
                        "inserir": permissao.inserir,
                        "alterar": permissao.alterar,
                        "excluir": permissao.excluir,
                    }
                    for permissao in (projecao_usuario.modulos_permissao.all())
                ],
            }
        )

    if perfil:
        claims["perfilSelecionado"] = perfil

    headers = {
        "kid": settings.JWT_ENRIQUECIDO_KID,
    }

    permissoes: list[dict[str, Any]] = claims["permissoes"]

    token = jwt.encode(
        claims,
        obter_chave_privada(),
        algorithm=settings.JWT_ENRIQUECIDO_ALGORITMO,
        headers=headers,
    )

    return token, expiracao, permissoes
