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

Durante a emissão do JWT, o MS-Token traduz as concessões do perfil ativo
para os códigos dos módulos **16** (telas) e **17** (relatórios) do sistema
**1000**. No formato por recurso, a tradução considera apenas módulos raiz.

### Emissão do JWT da Sondagem

`POST /identidade-token/api/v1/token/sondagem/` exige a API key padrão do
ms-token e recebe `id_conta`, `login`, `nome`, `rf`, `perfil` (UUID) e
`acessos` nos mesmos formatos da tradução geral. A cada emissão, o serviço
confirma o ID e o login no gateway e retorna `token`, `dataExpiracaoToken`
(UTC) e `permissoes`. Essa lista contém códigos inteiros únicos e ordenados
e fica vazia quando o catálogo não contém correspondências.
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

## Emissão do JWT do SGP

`POST /identidade-token/api/v1/token/sgp/` disponibiliza a emissão
do JWT compatível com o contrato legado de autenticação do SGP.

A chamada exige a API Key do MS-Token no cabeçalho definido por
`API_KEY_HEADER` e deve ser realizada por consumidores autorizados.

O endpoint recebe os dados de identidade consultados pelo Gateway,
as concessões do perfil e, opcionalmente, a identificação do
administrador de suporte.

### Requisição

```http
POST /identidade-token/api/v1/token/sgp/ HTTP/1.1
X-API-Key: <chave-do-ms-token>
Content-Type: application/json
```

```json
{
  "id_conta": "338651b8-fc20-46f2-99e0-cffba99efa91",
  "login": "1234567",
  "nome": "USUARIO TESTE",
  "rf": "1234567",
  "perfil": "aaaaaaaa-0000-0000-0000-000000000001",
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
  ],
  "login_adm": "7654321",
  "nome_adm": "ADMINISTRADOR TESTE"
}
```

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `id_conta` | Texto | Sim | Identificador da conta no provedor de identidade. |
| `login` | Texto | Sim | Login recebido pelo Gateway. |
| `nome` | Texto | Sim | Nome do usuário. |
| `rf` | Texto | Sim | Identificador recebido do Gateway para composição da claim legada `rf`. Aceita string vazia. |
| `perfil` | UUID | Sim | GUID original do perfil no CoreSSO. |
| `acessos` | Lista | Sim | Recursos e ações concedidos ao perfil. |
| `login_adm` | Texto | Não | Login do administrador de suporte. |
| `nome_adm` | Texto | Condicional | Nome previamente resolvido pelo Gateway quando houver login administrativo. |

Os acessos utilizam os mesmos formatos aceitos pelo endpoint
de tradução de permissões.

### Fluxo de emissão

1. Validar os dados recebidos.
2. Confirmar o identificador e o login da conta no Gateway.
3. Validar a existência de acessos elegíveis ao SGP.
4. Traduzir os acessos para os códigos legados utilizando
   o catálogo local.
5. Compor as claims obrigatórias e administrativas, quando
   informadas.
6. Assinar o JWT utilizando HS256, com validade de 180 minutos.
7. Retornar o token, a expiração em UTC e os códigos de permissão.

A confirmação da conta utiliza
`POST /identidade-gateway/api/v1/eol-autenticacao/conta/validar/`.

A emissão utiliza a infraestrutura compartilhada com o JWT da
Sondagem, preservando as regras específicas de cada contexto.

### Regras de autorização

A tradução considera os módulos do sistema 1000. No formato por
recurso, somente módulos raiz participam da tradução.

Diferentemente da Sondagem, a emissão do JWT do SGP exige pelo
menos uma combinação elegível de módulo e ação.

A ausência de acessos elegíveis retorna HTTP 400.

Quando existem acessos elegíveis, mas nenhuma correspondência
no catálogo local, o JWT é emitido sem roles e a lista de
permissões permanece vazia.

As permissões são representadas por códigos inteiros, únicos
e ordenados.

O serviço utiliza as concessões do perfil solicitado, sem
combinar permissões de outros perfis ou do administrador.

### Claims do JWT legado do SGP

| Claim | Descrição |
|---|---|
| `_CLAIM_NOME_IDENTIDADE` | Login informado. |
| `login` | Login informado pelo consumidor. |
| `nome` | Nome do usuário. |
| `rf` | RF recebido do Gateway. |
| `perfil` | GUID do perfil solicitado. |
| `roles` | Códigos legados de permissão representados como texto. |
| `login_adm_suporte` | Login do administrador, quando informado. |
| `nome_adm_suporte` | Nome do administrador, quando informado o login administrativo. |
| `iss` | Emissor configurado em `EOL_JWT_ISSUER`. |
| `aud` | Audiência configurada em `EOL_JWT_AUDIENCE`. |
| `nbf` | Início da validade do JWT. |
| `exp` | Expiração do JWT. |

A representação da claim `roles` preserva o comportamento
do gerador legado:

- Sem permissões: a claim não é adicionada.
- Uma permissão: a claim contém uma string.
- Múltiplas permissões: a claim contém uma lista de strings.

Os dados administrativos não modificam as permissões ou a
identidade do usuário principal.

Quando não houver `login_adm`, as claims administrativas
são omitidas, mesmo que `nome_adm` seja informado.

### Respostas da emissão SGP

| HTTP | Comportamento |
|---|---|
| `200` | JWT emitido com sucesso. |
| `400` | Dados inválidos, ausência de acessos elegíveis ou erro de tradução. |
| `401` | API Key ausente ou inválida. |
| `422` | Conta não confirmada pelo Gateway. |
| `503` | Falha de confirmação, configuração, consulta ou assinatura. |

Exemplo de resposta de sucesso:

```json
{
  "token": "<jwt-assinado>",
  "dataExpiracaoToken": "2026-12-16T18:00:00Z",
  "permissoes": [101, 104]
}
```

Os códigos de permissão dependem do catálogo sincronizado
pelo ETL.

Quando a conta não for confirmada, o serviço retorna:

```json
{
  "codigo": "conta_invalida"
}
```