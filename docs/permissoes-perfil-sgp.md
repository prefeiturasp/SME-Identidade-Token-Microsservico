# Permissões por perfil SGP

## Objetivo

Traduzir as permissões obtidas do provedor de autorização para os códigos
do contrato legado, usando o catálogo do EOL DB APOIO.

O catálogo é persistido em `autorizacao_sgp.CodigoPermissaoSGP`.
A associação `PermissaoGrupoSGP`, correspondente a `public.permissoes`
de APOIO, é reservada para compatibilidade e não é usada na tradução nem
na decisão de acesso.

## Endpoint `POST /identidade-token/api/v1/autorizacao-sgp/permissoes/traduzir/`

A chamada exige a API Key do MS-Token, no cabeçalho definido por `API_KEY_HEADER`.

```json
{
  "acessos": [
    {
      "recurso": {
        "id": "recurso-10",
        "atributos": {
          "coresso_sis_id": ["1000"],
          "coresso_mod_id": ["10"],
          "modulo_raiz": ["true"]
        }
      },
      "acoes": ["consultar", "alterar"]
    }
  ]
}
```

O serviço recebe recursos e nomes de ações do provedor de autorização.
O identificador `recurso.id` é preservado sem interpretação. Os atributos
de origem relacionam o recurso ao sistema e ao módulo legados.

A tradução considera somente o sistema **1000** e recursos com
`modulo_raiz` igual a `true`. Converte `consultar` em **1**, `inserir` em
**2**, `excluir` em **3** e `alterar` em **4**, e consulta o catálogo local
para cada combinação de módulo e ação. Combinações sem código são ignoradas.
Atributos ausentes ou ambíguos e ações sem equivalência retornam `400`.

Para compatibilidade, o endpoint também aceita o formato anterior:

```json
{
  "acessos": [
    {"modulo_id": 10, "acao": 1},
    {"modulo_id": 10, "acao": 4}
  ]
}
```

Os formatos podem coexistir na lista, mas cada item deve usar apenas um
deles. O formato numérico pressupõe que os acessos já foram selecionados.

O catálogo também preserva códigos de APOIO com módulo CoreSSO nulo para
manter suas associações com grupos. Esses registros não participam da
tradução de acessos.

| HTTP | Comportamento |
| --- | --- |
| `200` | Lista de códigos inteiros, únicos e ordenados; pode ser vazia. |
| `400` | Corpo, atributos de origem ou ação inválidos. |
| `401` | API Key ausente ou inválida. |

Exemplo de resposta:

```json
[101, 104]
```

## Permissões do Sondagem

Use `POST /identidade-token/api/v1/autorizacao-sgp/permissoes/sondagem/traduzir/`
para traduzir as concessões dos módulos **16** (telas) e **17** (relatórios)
do sistema **1000**. A rota exige a API Key do MS-Token e aceita os mesmos
formatos de `acessos` e códigos HTTP da tradução geral.

Os acessos recebidos representam as concessões do perfil ativo no provedor
de autorização. No formato por recurso, a tradução aplica as equivalências
de origem e considera apenas módulos raiz.

O retorno é uma lista de inteiros únicos e ordenados, vazia quando não há
correspondências.

### Emissão do JWT da Sondagem

`POST /identidade-token/api/v1/token/sondagem/` exige a API key padrão do
ms-token e recebe `id_conta`, `login`, `nome`, `rf`, `perfil` (UUID) e
`acessos` no mesmo formato da tradução. A cada emissão o serviço confirma
o ID e o login no gateway, aplica a tradução dos módulos 16 e 17 e retorna
`token`, `dataExpiracaoToken` (UTC) e `permissoes` (lista de inteiros).
Uma conta inválida retorna HTTP 422 com `{"codigo":"conta_invalida"}`.
Falhas de comunicação ou uma resposta inválida do gateway retornam HTTP 503.

Configure `GATEWAY_MS_URL` com a origem do gateway, opcionalmente com o
prefixo `/identidade-gateway`. A credencial `API_KEY_GATEWAY_MS` referencia
a API key padrão do gateway. `API_KEY_GATEWAY_MS_HEADER` usa `X-API-Key`
por padrão e `GATEWAY_MS_TIMEOUT` é expresso em segundos.
Forneça ao ms-token os valores legados de `EOL_JWT_ISSUER`,
`EOL_JWT_AUDIENCE` e `EOL_JWT_SIGNING_KEY` para preservar a validação
dos tokens HS256 pela Sondagem.

## Consulta dos códigos cadastrados

Use `GET /identidade-token/api/v1/autorizacao-sgp/codigos-permissoes/`
para consultar o catálogo, sem aplicar a tradução de permissões.

O catálogo também pode ser consultado diretamente, com o ID local que
identifica o código nas associações de grupo. Essa consulta retorna os dados
persistidos; a tradução de pares de módulo e ação continua disponível
no endpoint existente. Nenhuma dessas operações concede acesso ao usuário.

## Carga pelo ETL

O catálogo entra pelo `POST /identidade-token/api/v1/autorizacao-sgp/push-batch/`,
na seção opcional `codigos_permissoes_sgp`:

```json
{
  "codigos_permissoes_sgp": [
    {"codigo": 101, "modulo_id": 10, "acao": 1},
    {"codigo": 104, "modulo_id": 10, "acao": 4}
  ]
}
```

Essa seção representa o catálogo completo do sistema 1000, obtido de
`public.modulos`: `id` é o código legado, `idmodcoresso` identifica o módulo
e `idacao` identifica a ação. O modelo `CodigoPermissaoSGP` mantém
esses dados separados das projeções de usuários existentes.

- Códigos repetidos no lote são rejeitados antes da gravação.
- Códigos omitidos de uma seção enviada são removidos do catálogo SGP.
- Uma seção vazia limpa o catálogo SGP, preservando outros sistemas.
- Omitir a seção preserva o catálogo e a resposta dos lotes anteriores.
- Todas as seções são validadas e gravadas na mesma transação.

O retorno apresenta `processados`, `criados`, `atualizados` e `removidos` dentro de
`codigos_permissoes_sgp`, somente quando a seção é enviada.

A rota de autorização recebe as tabelas em campos separados, sem atributos
de usuários. A persistência usa operações em lote de até 500 registros e
uma única transação. IDs locais são preservados nas reexecuções.

O campo `codigos_permissoes_sgp` continua aceito no `etl/push-batch` anterior
para compatibilidade. As demais tabelas SGP devem usar a rota dedicada.
