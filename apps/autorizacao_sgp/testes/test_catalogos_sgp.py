"""Carga e consumo dos catálogos usados pelos contratos SGP."""

from copy import deepcopy
from typing import Any
from unittest.mock import patch

from django.db import DatabaseError, connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from apps.atributos_complementares.models import AtributoComplementarUsuario
from apps.autorizacao_sgp.models import (
    CodigoPermissaoSGP,
    GrupoCargoSGP,
    GrupoFuncaoAtividadeSGP,
    GrupoFuncaoExternaSGP,
    GrupoSGP,
    PermissaoGrupoSGP,
)
from apps.parametros_sgp.models import ParametroSGP

BASE = "/identidade-token/api/v1/"
BATCH = BASE + "autorizacao-sgp/push-batch/"
GUID = "aaaaaaaa-0000-0000-0000-000000000001"
SECOES_SGP = (
    "grupos_sgp",
    "grupos_cargos_sgp",
    "grupos_funcoes_atividade_sgp",
    "grupos_funcoes_externas_sgp",
    "grupos_permissoes_sgp",
)


def snapshot() -> dict:
    """Monta uma carga que distingue ID interno, código e módulo.

    Returns:
        Snapshot com códigos, mapeamentos e parâmetros de teste.
    """
    return {
        "codigos_permissoes_sgp": [
            {"codigo": 10, "modulo_id": 99, "acao": 1},
            {"codigo": 11, "modulo_id": None, "acao": 1},
        ],
        "grupos_sgp": [
            {
                "id": 1,
                "guid_perfil": GUID,
                "nome": "Professor",
                "abrangencia_codigo": 2,
                "perfil_manual": False,
            },
            {
                "id": 2,
                "guid_perfil": GUID,
                "nome": "Professor manual",
                "abrangencia_codigo": 2,
                "perfil_manual": True,
            },
        ],
        "grupos_cargos_sgp": [{"grupo": 1, "cargo_codigo": 3379}],
        "grupos_funcoes_atividade_sgp": [
            {"id": 50, "grupo": 1, "funcao_atividade_codigo": None},
            {"id": 51, "grupo": 2, "funcao_atividade_codigo": 42},
        ],
        "grupos_funcoes_externas_sgp": [
            {"grupo": 2, "funcao_externa_codigo": 3}
        ],
        "grupos_permissoes_sgp": [
            {"grupo": 1, "permissao_codigo": 10},
            {"grupo": 2, "permissao_codigo": 11},
        ],
        "parametros_sgp": [
            {"nome": "codigos_componentes_cj", "valor": " 514,526 "},
            {"nome": "etapas_por_modalidade", "valor": None},
            {"nome": "codigos_componentes_pap", "valor": ""},
            {"nome": "parametro_adicional", "valor": "valor livre"},
        ],
    }


@override_settings(API_KEY="teste")
class TestCatalogosSGP(TestCase):
    """Verifica atomicidade, referências e consultas públicas."""

    def setUp(self) -> None:
        """Prepara o cliente autenticado e um ID local distinto da origem."""
        self.cliente = APIClient()
        self.cliente.credentials(HTTP_X_API_KEY="teste")
        CodigoPermissaoSGP.objects.create(
            id=80, sistema_id=1000, codigo=10, modulo_id=1, acao=2
        )

    def publicar(self, dados: dict) -> Any:
        """Publica o snapshot pelo contrato compartilhado do ETL.

        Args:
            dados: Seções do snapshot.

        Returns:
            Resposta do endpoint.
        """
        return self.cliente.post(BATCH, dados, format="json")

    def test_carga_idempotente_preserva_ids_e_formatos(self) -> None:
        """Preserva IDs locais, grupos mistos, nulos e valores textuais."""
        resposta = self.publicar(snapshot())
        assert resposta.status_code == 200, resposta.data
        assert "autorizacao_sgp" not in resposta.data
        assert resposta.data["grupos_sgp"]["processados"] == 2
        vinculo = PermissaoGrupoSGP.objects.get(grupo_id=1)
        assert vinculo.permissao_id == 80
        assert vinculo.permissao.codigo == 10
        assert vinculo.permissao.modulo_id == 99
        modelos = (
            CodigoPermissaoSGP,
            GrupoSGP,
            GrupoCargoSGP,
            GrupoFuncaoAtividadeSGP,
            GrupoFuncaoExternaSGP,
            PermissaoGrupoSGP,
            ParametroSGP,
        )
        ids_originais = {
            modelo: list(
                modelo.objects.order_by("pk").values_list("pk", flat=True)
            )
            for modelo in modelos
        }
        for _ in range(3):
            repeticao = self.publicar(snapshot())
            assert repeticao.status_code == 200, repeticao.data
            totais = [
                repeticao.data["codigos_permissoes_sgp"],
                repeticao.data["parametros_sgp"],
                *(repeticao.data[secao] for secao in SECOES_SGP),
            ]
            for total in totais:
                assert total["criados"] == 0
                assert total["removidos"] == 0
                assert total["atualizados"] == total["processados"]
            for modelo, ids in ids_originais.items():
                assert (
                    list(
                        modelo.objects.order_by("pk").values_list(
                            "pk", flat=True
                        )
                    )
                    == ids
                )
        assert GrupoSGP.objects.filter(guid_perfil=GUID).count() == 2
        funcao = GrupoFuncaoAtividadeSGP.objects.get(pk=50)
        assert funcao.funcao_atividade_codigo is None
        assert (
            ParametroSGP.objects.get(nome="codigos_componentes_cj").valor
            == " 514,526 "
        )
        assert (
            ParametroSGP.objects.get(nome="codigos_componentes_pap").valor
            == ""
        )
        assert (
            ParametroSGP.objects.get(nome="etapas_por_modalidade").valor
            is None
        )
        traducao = self.cliente.post(
            BASE + "autorizacao-sgp/permissoes/traduzir/",
            {"acessos": [{"modulo_id": 99, "acao": 1}]},
            format="json",
        )
        assert traducao.json() == [10]

    def test_reconciliacao_e_omissao_de_secoes(self) -> None:
        """Remove ausentes sem apagar outros sistemas nem seções omitidas."""
        self.publicar(snapshot())
        CodigoPermissaoSGP.objects.create(
            sistema_id=176, codigo=10, modulo_id=99, acao=1
        )
        self.cliente.post(
            BASE + "etl/push-batch", {"usuarios": []}, format="json"
        )
        assert GrupoSGP.objects.count() == 2
        dados = snapshot()
        for campo in SECOES_SGP:
            dados[campo] = []
        dados["parametros_sgp"] = []
        dados["codigos_permissoes_sgp"] = []
        assert self.publicar(dados).status_code == 200
        for modelo in (
            GrupoSGP,
            GrupoCargoSGP,
            GrupoFuncaoAtividadeSGP,
            GrupoFuncaoExternaSGP,
            PermissaoGrupoSGP,
            ParametroSGP,
        ):
            assert not modelo.objects.exists()
        assert CodigoPermissaoSGP.objects.get().sistema_id == 176

    def test_rejeita_snapshot_parcial_duplicado_ou_orfao(self) -> None:
        """Valida todo o grafo antes de gravar qualquer seção do lote."""
        base = snapshot()
        invalidos = []
        dados = deepcopy(base)
        del dados["grupos_cargos_sgp"]
        invalidos.append(dados)
        dados = deepcopy(base)
        dados["grupos_cargos_sgp"][0]["grupo"] = 999
        invalidos.append(dados)
        dados = deepcopy(base)
        dados["grupos_permissoes_sgp"][0]["permissao_codigo"] = 999
        invalidos.append(dados)
        for secao in SECOES_SGP:
            dados = deepcopy(base)
            dados[secao].append(dados[secao][0])
            invalidos.append(dados)
        dados = deepcopy(base)
        del dados["codigos_permissoes_sgp"]
        invalidos.append(dados)
        dados = deepcopy(base)
        dados["parametros_sgp"].append(dados["parametros_sgp"][0])
        invalidos.append(dados)
        dados = deepcopy(base)
        dados["parametros_sgp"] = [{"nome": "x" * 101, "valor": "nome longo"}]
        invalidos.append(dados)
        for dados in invalidos:
            with self.subTest(dados=dados):
                assert self.publicar(dados).status_code == 400
                assert not GrupoSGP.objects.exists()
                assert not AtributoComplementarUsuario.objects.exists()
                assert CodigoPermissaoSGP.objects.get(pk=80).modulo_id == 1

    def test_rejeita_envelope_antigo_sem_descartar_dados(self) -> None:
        """Recusa o agrupamento antigo em vez de ignorar seus registros."""
        dados = snapshot()
        dados["autorizacao_sgp"] = {
            campo: dados.pop(campo) for campo in SECOES_SGP
        }
        resposta = self.publicar(dados)
        assert resposta.status_code == 400
        assert "autorizacao_sgp" in resposta.data
        assert not GrupoSGP.objects.exists()
        assert CodigoPermissaoSGP.objects.get(pk=80).modulo_id == 1

    def test_falha_na_gravacao_reverte_ate_o_catalogo(self) -> None:
        """Uma falha tardia não deixa o catálogo atualizado parcialmente."""
        with (
            patch(
                "apps.parametros_sgp.services.sincronizar_parametros_sgp",
                side_effect=DatabaseError("falha simulada"),
            ),
            self.assertRaises(DatabaseError),
        ):
            self.publicar(snapshot())
        assert not GrupoSGP.objects.exists()
        assert CodigoPermissaoSGP.objects.get(pk=80).modulo_id == 1

    def test_seis_consultas_filtros_e_autenticacao(self) -> None:
        """Exige API Key e preserva o formato de array sem paginação."""
        self.publicar(snapshot())
        assert (
            len(self.cliente.get(BASE + "autorizacao-sgp/grupos/").json()) == 2
        )
        consultas: list[tuple[str, dict[str, Any], int]] = [
            ("autorizacao-sgp/grupos/", {"perfil_manual": "false"}, 1),
            ("autorizacao-sgp/grupos-cargos/", {"cargo_codigo": 3379}, 1),
            (
                "autorizacao-sgp/grupos-funcoes-atividade/",
                {"funcao_atividade_codigo": 42},
                1,
            ),
            ("autorizacao-sgp/grupos-funcoes-externas/", {"grupo": 2}, 1),
            ("autorizacao-sgp/grupos-permissoes/", {"permissao": 80}, 1),
            ("parametros-sgp/", {"nome": "codigos_componentes_cj"}, 1),
        ]
        for rota, filtros, quantidade in consultas:
            with self.subTest(rota=rota):
                url = BASE + rota
                assert APIClient().get(url).status_code == 401
                resposta = self.cliente.get(url, filtros)
                assert resposta.status_code == 200
                assert isinstance(resposta.json(), list)
                assert len(resposta.json()) == quantidade
                assert (
                    self.cliente.post(url, {}, format="json").status_code
                    == 405
                )
        assert (
            self.cliente.get(
                BASE + "autorizacao-sgp/grupos/",
                {"perfil_manual": "false", "id": "2"},
            ).json()
            == []
        )
        for rota, filtros in (
            ("grupos/", {"guid_perfil": "invalido"}),
            ("grupos/", {"perfil_manual": "invalido"}),
            ("grupos-cargos/", {"grupo": "invalido"}),
            ("grupos-permissoes/", {"permissao": "invalido"}),
        ):
            assert (
                self.cliente.get(
                    BASE + "autorizacao-sgp/" + rota, filtros
                ).status_code
                == 400
            )

    def test_rotas_separam_autorizacao_de_atributos_de_usuarios(self) -> None:
        """Recusa tabelas na rota antiga e usuários na rota dedicada."""
        assert APIClient().post(BATCH, {}, format="json").status_code == 401
        assert self.cliente.get(BATCH).status_code == 405
        assert self.publicar({}).status_code == 400
        dados = snapshot()
        dados["usuarios"] = [{"rf": "1234567"}]
        assert self.publicar(dados).status_code == 400
        assert not AtributoComplementarUsuario.objects.exists()
        dados = snapshot()
        dados["usuarios"] = []
        resposta = self.cliente.post(
            BASE + "etl/push-batch", dados, format="json"
        )
        assert resposta.status_code == 400
        assert not GrupoSGP.objects.exists()
        assert not ParametroSGP.objects.exists()

    def test_totais_incluem_associacoes_removidas_por_cascata(self) -> None:
        """Conta a relação excluída com seu código de permissão."""
        assert self.publicar(snapshot()).status_code == 200
        dados = snapshot()
        dados["codigos_permissoes_sgp"] = [
            item
            for item in dados["codigos_permissoes_sgp"]
            if item["codigo"] != 10
        ]
        dados["grupos_permissoes_sgp"] = [
            item
            for item in dados["grupos_permissoes_sgp"]
            if item["permissao_codigo"] != 10
        ]
        resposta = self.publicar(dados)
        assert resposta.status_code == 200
        assert resposta.data["codigos_permissoes_sgp"]["removidos"] == 1
        assert resposta.data["grupos_permissoes_sgp"]["removidos"] == 1
        assert PermissaoGrupoSGP.objects.count() == 1

    def test_carga_em_lote_limita_consultas_e_preserva_ids(self) -> None:
        """Grava centenas de registros sem consultas individuais por linha."""
        CodigoPermissaoSGP.objects.filter(pk=80).delete()
        dados = {
            "grupos_sgp": [
                {
                    "id": i,
                    "guid_perfil": GUID,
                    "nome": f"Grupo {i}",
                    "abrangencia_codigo": 2,
                    "perfil_manual": False,
                }
                for i in range(1, 201)
            ],
            "codigos_permissoes_sgp": [
                {"codigo": i, "modulo_id": i, "acao": 1} for i in range(1, 201)
            ],
            "grupos_cargos_sgp": [
                {"grupo": i, "cargo_codigo": 3379} for i in range(1, 201)
            ],
            "grupos_funcoes_atividade_sgp": [],
            "grupos_funcoes_externas_sgp": [],
            "grupos_permissoes_sgp": [
                {"grupo": i, "permissao_codigo": i} for i in range(1, 201)
            ],
            "parametros_sgp": [
                {"nome": f"parametro_{i}", "valor": str(i)}
                for i in range(1, 201)
            ],
        }
        for tentativa in range(2):
            with CaptureQueriesContext(connection) as consultas:
                resposta = self.publicar(dados)
            assert resposta.status_code == 200, resposta.data
            assert len(consultas) < 100, len(consultas)
            ids = list(
                PermissaoGrupoSGP.objects.order_by("pk").values_list(
                    "pk", flat=True
                )
            )
            if tentativa == 0:
                ids_originais = ids
            else:
                assert ids == ids_originais
                assert resposta.data["grupos_permissoes_sgp"]["criados"] == 0
            assert ParametroSGP.objects.count() == 200

    def test_consulta_codigos_permissoes_com_filtros_exatos(self) -> None:
        """Consulta IDs locais e filtra códigos sem traduzir permissões."""
        assert self.publicar(snapshot()).status_code == 200
        CodigoPermissaoSGP.objects.create(
            sistema_id=176, codigo=10, modulo_id=99, acao=2
        )
        url = BASE + "autorizacao-sgp/codigos-permissoes/"
        assert APIClient().get(url).status_code == 401
        assert self.cliente.post(url, {}, format="json").status_code == 405
        resposta = self.cliente.get(url)
        assert resposta.status_code == 200
        registros = resposta.json()
        assert len(registros) == 3
        assert next(item for item in registros if item["id"] == 80) == {
            "id": 80,
            "sistema_id": 1000,
            "codigo": 10,
            "modulo_id": 99,
            "acao": 1,
        }
        assert any(item["modulo_id"] is None for item in registros)
        for filtros, quantidade in (
            ({"sistema_id": 1000}, 2),
            ({"codigo": 10}, 2),
            ({"modulo_id": 99}, 2),
            ({"acao": 2}, 1),
            ({"sistema_id": 1000, "codigo": 10, "acao": 1}, 1),
            ({"sistema_id": 1000, "acao": 2}, 0),
            ({"codigo": 999}, 0),
        ):
            with self.subTest(filtros=filtros):
                resposta = self.cliente.get(url, filtros)
                assert resposta.status_code == 200
                assert len(resposta.json()) == quantidade
        for campo in ("sistema_id", "codigo", "modulo_id", "acao"):
            with self.subTest(campo=campo):
                assert (
                    self.cliente.get(url, {campo: "invalido"}).status_code
                    == 400
                )
        assert self.cliente.get(url, {"acao": 5}).status_code == 400

    def test_filtro_parametro_preserva_espacos_no_nome(self) -> None:
        """Distingue nomes com espaços dos nomes sem espaços."""
        dados = snapshot()
        dados["parametros_sgp"] = [
            {"nome": " parametro ", "valor": "com espacos"},
            {"nome": "parametro", "valor": "sem espacos"},
        ]
        assert self.publicar(dados).status_code == 200
        for nome, valor in (
            (" parametro ", "com espacos"),
            ("parametro", "sem espacos"),
        ):
            with self.subTest(nome=nome):
                resposta = self.cliente.get(
                    BASE + "parametros-sgp/", {"nome": nome}
                )
                assert resposta.status_code == 200
                registros = resposta.json()
                assert len(registros) == 1
                assert registros[0]["nome"] == nome
                assert registros[0]["valor"] == valor

    def test_schema_documenta_filtros_e_consulta_inclui_todos_parametros(
        self,
    ) -> None:
        """Documenta os tipos e inclui nomes sem lista de permissão."""
        dados = snapshot()
        dados["parametros_sgp"] = [
            {"nome": "parametro_adicional", "valor": "  valor livre  "}
        ]
        assert self.publicar(dados).status_code == 200
        resposta = self.cliente.get(BASE + "parametros-sgp/")
        assert resposta.status_code == 200
        assert len(resposta.json()) == 1
        assert resposta.json()[0]["nome"] == "parametro_adicional"
        assert resposta.json()[0]["valor"] == "  valor livre  "
        schema = SchemaGenerator().get_schema(request=None, public=True)
        assert schema is not None
        grupos = schema["paths"][BASE + "autorizacao-sgp/grupos/"]["get"]
        nomes = {p["name"] for p in grupos["parameters"]}
        assert nomes == {
            "id",
            "guid_perfil",
            "abrangencia_codigo",
            "perfil_manual",
        }
        assert BASE + "parametros-sgp/" in schema["paths"]
        consulta = schema["paths"][
            BASE + "autorizacao-sgp/codigos-permissoes/"
        ]["get"]
        assert {p["name"] for p in consulta["parameters"]} == {
            "sistema_id",
            "codigo",
            "modulo_id",
            "acao",
        }

        propriedades = schema["components"]["schemas"][
            "PushBatchAutorizacaoSGP"
        ]["properties"]
        assert "autorizacao_sgp" not in propriedades
        assert set(SECOES_SGP).issubset(propriedades)
        assert "usuarios" not in propriedades
        lote_usuarios = schema["components"]["schemas"]["PushBatch"][
            "properties"
        ]
        assert not set(SECOES_SGP).intersection(lote_usuarios)
