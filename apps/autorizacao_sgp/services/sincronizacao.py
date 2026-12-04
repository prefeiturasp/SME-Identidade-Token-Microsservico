"""Sincronização de grupos e permissões SGP."""

from typing import Any

from django.db import connection, transaction

from apps.autorizacao_sgp.models import (
    CodigoPermissaoSGP,
    GrupoCargoSGP,
    GrupoFuncaoAtividadeSGP,
    GrupoFuncaoExternaSGP,
    GrupoSGP,
    PermissaoGrupoSGP,
)


def bloquear_catalogos_sgp() -> None:
    """Serializa gravações concorrentes do catálogo no PostgreSQL.

    A chamada deve ocorrer dentro da transação que aplica o lote.
    O lock é liberado automaticamente ao finalizar a transação.

    Raises:
        django.db.DatabaseError: Se a obtenção do lock falhar.
    """
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [162017])


def _sincronizar_registros(
    modelo: Any,
    registros: list[dict[str, Any]],
    chaves: tuple[str, ...],
    *,
    remover_ausentes: bool = True,
    queryset: Any = None,
) -> dict[str, int]:
    """Aplica registros por chave natural preservando seus IDs locais.

    Args:
        modelo: Modelo do catálogo.
        registros: Registros normalizados para os campos do modelo.
        chaves: Campos da chave natural.
        remover_ausentes: Indica se registros omitidos devem ser excluídos.
        queryset: Conjunto de registros pertencentes ao snapshot.

    Returns:
        Totais de registros processados, criados, atualizados e removidos.

    Raises:
        django.db.DatabaseError: Se a gravação ou a remoção falhar.
    """
    if queryset is None:
        queryset = modelo.objects.all()
    existentes = {
        tuple(getattr(objeto, campo) for campo in chaves): objeto
        for objeto in queryset
    }
    criar = []
    atualizar = []
    objetos = []
    campos = set()
    for registro in registros:
        chave = tuple(registro[campo] for campo in chaves)
        objeto = existentes.get(chave)
        if objeto is None:
            objeto = modelo(**registro)
            criar.append(objeto)
        else:
            for campo, valor in registro.items():
                if campo not in chaves:
                    setattr(objeto, campo, valor)
                    campos.add(modelo._meta.get_field(campo).name)
            atualizar.append(objeto)
        objetos.append(objeto)
    modelo.objects.bulk_create(criar, batch_size=500)
    if atualizar and campos:
        modelo.objects.bulk_update(atualizar, sorted(campos), batch_size=500)
    removidos = 0
    if remover_ausentes:
        ausentes = queryset.exclude(pk__in=[objeto.pk for objeto in objetos])
        removidos = ausentes.count()
        ausentes.delete()
    return {
        "processados": len(registros),
        "criados": len(criar),
        "atualizados": len(atualizar),
        "removidos": removidos,
    }


@transaction.atomic
def sincronizar_autorizacao_sgp(
    dados: dict[str, Any],
) -> dict[str, dict[str, int]]:
    """Reconcilia grupos e relações após a aplicação do catálogo de códigos.

    Args:
        dados: Snapshot validado dos cinco conjuntos relacionados.

    Returns:
        Totais de sincronização de cada conjunto.

    Raises:
        KeyError: Se um código referenciado não existir no catálogo SGP.
        django.db.DatabaseError: Se a sincronização dos mapeamentos falhar.
    """
    bloquear_catalogos_sgp()
    resultado = {
        "grupos": _sincronizar_registros(
            GrupoSGP, dados["grupos"], ("id",), remover_ausentes=False
        ),
    }
    configuracoes = (
        ("cargos", GrupoCargoSGP, ("grupo_id", "cargo_codigo")),
        ("funcoes_atividade", GrupoFuncaoAtividadeSGP, ("id",)),
        (
            "funcoes_externas",
            GrupoFuncaoExternaSGP,
            ("grupo_id", "funcao_externa_codigo"),
        ),
    )
    for secao, modelo, chaves in configuracoes:
        registros = [
            {
                **{c: v for c, v in item.items() if c != "grupo"},
                "grupo_id": item["grupo"],
            }
            for item in dados[secao]
        ]
        resultado[secao] = _sincronizar_registros(modelo, registros, chaves)
    catalogo = dict(
        CodigoPermissaoSGP.objects.filter(sistema_id=1000).values_list(
            "codigo", "pk"
        )
    )
    permissoes = [
        {
            "grupo_id": item["grupo"],
            "permissao_id": catalogo[item["permissao_codigo"]],
        }
        for item in dados["permissoes"]
    ]
    resultado["permissoes"] = _sincronizar_registros(
        PermissaoGrupoSGP, permissoes, ("grupo_id", "permissao_id")
    )
    ausentes = GrupoSGP.objects.exclude(
        pk__in=[grupo["id"] for grupo in dados["grupos"]]
    )
    resultado["grupos"]["removidos"] = ausentes.count()
    ausentes.delete()
    return resultado


@transaction.atomic
def sincronizar_codigos_permissoes_sgp(
    codigos: list[dict[str, Any]],
) -> dict[str, int]:
    """Substitui somente o catálogo do sistema 1000 enviado pelo ETL.

    Args:
        codigos: Catálogo completo do EOL DB APOIO, sem vínculo com perfis.

    Returns:
        Totais de códigos processados, criados, atualizados e removidos.

    Raises:
        django.db.DatabaseError: Se a sincronização do catálogo falhar.
    """
    bloquear_catalogos_sgp()
    return _sincronizar_registros(
        CodigoPermissaoSGP,
        [{"sistema_id": 1000, **item} for item in codigos],
        ("sistema_id", "codigo"),
        queryset=CodigoPermissaoSGP.objects.filter(sistema_id=1000),
    )


@transaction.atomic
def sincronizar_lote_autorizacao_sgp(dados: dict[str, Any]) -> dict[str, Any]:
    """Aplica as tabelas de autorização em uma transação.

    Args:
        dados: Tabelas e referências previamente validadas.

    Returns:
        Totais de cada tabela, incluindo as exclusões em cascata.

    Raises:
        django.db.DatabaseError: Se a persistência de qualquer tabela falhar.
    """
    from apps.parametros_sgp.models import ParametroSGP
    from apps.parametros_sgp.services import sincronizar_parametros_sgp

    bloquear_catalogos_sgp()
    conjuntos = {
        "codigos_permissoes_sgp": CodigoPermissaoSGP.objects.filter(
            sistema_id=1000
        ),
        "grupos_sgp": GrupoSGP.objects.all(),
        "grupos_cargos_sgp": GrupoCargoSGP.objects.all(),
        "grupos_funcoes_atividade_sgp": GrupoFuncaoAtividadeSGP.objects.all(),
        "grupos_funcoes_externas_sgp": GrupoFuncaoExternaSGP.objects.all(),
        "grupos_permissoes_sgp": PermissaoGrupoSGP.objects.all(),
        "parametros_sgp": ParametroSGP.objects.all(),
    }
    anteriores = {
        campo: conjunto.count()
        for campo, conjunto in conjuntos.items()
        if campo in dados
    }
    resultado = {}
    if "codigos_permissoes_sgp" in dados:
        resultado["codigos_permissoes_sgp"] = (
            sincronizar_codigos_permissoes_sgp(dados["codigos_permissoes_sgp"])
        )
    secoes = {
        "grupos_sgp": "grupos",
        "grupos_cargos_sgp": "cargos",
        "grupos_funcoes_atividade_sgp": "funcoes_atividade",
        "grupos_funcoes_externas_sgp": "funcoes_externas",
        "grupos_permissoes_sgp": "permissoes",
    }
    if "grupos_sgp" in dados:
        autorizacao = sincronizar_autorizacao_sgp(
            {secao: dados[campo] for campo, secao in secoes.items()}
        )
        resultado.update(
            {campo: autorizacao[secao] for campo, secao in secoes.items()}
        )
    if "parametros_sgp" in dados:
        resultado["parametros_sgp"] = sincronizar_parametros_sgp(
            dados["parametros_sgp"]
        )
    for campo, totais in resultado.items():
        totais["removidos"] = (
            anteriores[campo] + totais["criados"] - conjuntos[campo].count()
        )
    return resultado
