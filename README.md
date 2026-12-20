# GCP Streaming Data Pipeline

Laboratorio de streaming em Python para demonstrar autenticacao de usuario, publicacao de eventos e processamento em dois destinos. Os dados gerados sao sinteticos.

## Arquitetura

```text
Pessoa
  -> interface HTML local
  -> Firebase Authentication emite ID token
  -> API Gateway valida o token e chama o backend privado
  -> FastAPI no Cloud Run autoriza o usuario e publica no Pub/Sub
  -> assinatura dedicada entrega as mensagens ao Apache Beam no Dataflow
       -> BigQuery: staging, visao deduplicada e rejeicoes de validacao
       -> Cloud SQL: tabela operacional com chave idempotente
```

O token Firebase autentica a pessoa, mas nao concede permissao GCP. O backend e o worker usam identidades de servico distintas, autorizadas por IAM. Uma resposta positiva de `POST /jobs` confirma somente a publicacao no Pub/Sub; nao confirma processamento nem gravacao nos destinos. BigQuery e PostgreSQL nao participam de uma transacao distribuida. O pipeline usa escrita idempotente por `transaction_id`, mas isso nao e uma garantia geral de entrega exatamente uma vez.

## Requisitos

- Python 3.11, Bash e Google Cloud CLI.
- Projeto GCP com as APIs, identidades e recursos descritos abaixo.
- Firebase Authentication com provedor Google, app Web e dominio local autorizado.
- Acesso autorizado ao projeto GCP. Para comandos locais, configure ADC; para a aplicacao no Cloud Run e Dataflow, configure service accounts e IAM.
- Docker e Terraform nao sao necessarios para executar os scripts atuais.

## Configuracao

Copie `.env.example` para `.env` e substitua os exemplos pelos recursos da sua instalacao. O arquivo `.env` e ignorado pelo Git. Nao coloque senha, chave privada ou arquivo de credenciais nele; senhas do PostgreSQL sao lidas do Secret Manager. Os campos `FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN` e `FIREBASE_APP_ID` sao configuracao Web publica do Firebase, nao credenciais de service account.

O perfil pode ser selecionado sem editar o codigo:

```bash
LAB_ENV_FILE=/caminho/absoluto/perfil.env bash executar_local.sh
```

Os scripts carregam o perfil selecionado. Variaveis exportadas no shell podem ser substituidas pelos valores do arquivo. `PYTHON_EXECUTABLE`, se definido, escolhe explicitamente o interpretador Python; caso contrario, a ordem e ambiente virtual ativo, ambiente local conhecido e `python3`.

Grupos principais do perfil:

- GCP: projeto, regiao, topico Pub/Sub, assinatura, bucket temporario e limites de workers.
- BigQuery: dataset de destino.
- PostgreSQL: conexao Cloud SQL, tipo de IP, banco, schema, usuario gravador e referencia ao segredo da senha.
- Firebase: projeto e configuracao publica do app Web, alem do e-mail autorizado pelo backend.
- Gateway e Cloud Run: nomes dos recursos, regiao e identidades de servico.
- Diagnostico: `VERIFICAR_ANTES_DEPLOY=true` exige que a verificacao local seja aprovada antes dos scripts de deploy.

Alterar `.env` nao cria recursos nem configura Firebase/IAM. O Cloud SQL com IP privado requer conectividade de rede configurada para Dataflow e para qualquer cliente local que faca conciliacao.

## Identidades e permissoes

Use identidades separadas e conceda acesso no menor escopo possivel. Os nomes das contas sao configurados no perfil; a tabela abaixo descreve o acesso que o fluxo precisa, nao nomes fixos de contas:

| Identidade | Acesso necessario | Escopo recomendado |
|---|---|---|
| Backend Cloud Run | Publicar mensagens | `roles/pubsub.publisher` no topico |
| Gateway | Invocar a API privada | `roles/run.invoker` no servico Cloud Run |
| Worker Dataflow | Executar workers | `roles/dataflow.worker` no projeto |
| Worker Dataflow | Ler eventos | `roles/pubsub.subscriber` na assinatura; `roles/pubsub.viewer` e recomendado para consultar configuracoes |
| Worker Dataflow | Escrever resultados | `roles/bigquery.jobUser` no projeto e `roles/bigquery.dataEditor` no dataset do laboratorio |
| Worker Dataflow | Conectar e ler a senha | `roles/cloudsql.client` na instancia e `roles/secretmanager.secretAccessor` somente no secret do gravador |
| Worker Dataflow | Staging do job | `roles/storage.objectAdmin` no bucket configurado |
| Usuario local de conciliacao | Consultar BigQuery e PostgreSQL | `roles/bigquery.jobUser` no projeto, `roles/bigquery.dataViewer` no dataset, `roles/cloudsql.client` na instancia e `roles/secretmanager.secretAccessor` somente no secret de leitura |

A pessoa ou automacao que implanta precisa, separadamente, de permissao para implantar no Cloud Run/API Gateway e executar jobs Dataflow como a service account selecionada. Nao conceda essas permissoes de deploy ao worker. O Dataflow precisa de uma service account de worker distinta da identidade que submete o job. Consulte [Dataflow: seguranca e permissoes](https://cloud.google.com/dataflow/docs/concepts/security-and-permissions), [Cloud SQL Connectors](https://cloud.google.com/sql/docs/postgres/connect-connectors) e [Secret Manager: controle de acesso](https://cloud.google.com/secret-manager/docs/access-control) antes de adaptar roles a um ambiente com politicas organizacionais ou Shared VPC.

## Executar localmente

Crie e ative um ambiente Python, instale as dependencias da API e inicie o backend:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# Edite .env com valores da sua instalacao.
bash executar_local.sh
```

Abra `http://localhost:8001`. A interface deve ser servida pelo FastAPI, nao por `file://`. Configure tambem `FRONTEND_ORIGIN` no perfil e a origem CORS da API implantada.

Para usar recursos GCP a partir da maquina, autentique ADC uma vez com a conta autorizada e confira o projeto ativo. O login interativo do `gcloud` e ADC sao contextos separados.

## Diagnostico e implantacao

`verificar_ambiente.sh` faz verificacoes somente de leitura. Ele consulta configuracao, identidade e recursos, mas nao prova todas as permissoes efetivas do worker nem conectividade de rede:

```bash
bash verificar_ambiente.sh
```

Antes de implantar, confira o projeto, IAM, topico, assinatura, bucket, dataset, instancia Cloud SQL, segredo e contas de servico. Os nomes precisam ser exclusivos da instalacao ou explicitamente aprovados para compartilhamento. Os recursos em nuvem podem gerar custos.

Com o perfil revisado e os recursos previamente provisionados:

```bash
bash implantar_api.sh
```

O script publica o backend privado no Cloud Run, configura a identidade do API Gateway e atualiza o Gateway. Depois, atualize `GATEWAY_URL` no `.env` com o hostname apresentado. O script nao cria um projeto GCP completo nem configura o provedor Firebase.

## Dataflow

Use um ambiente separado para as dependencias Beam:

```bash
python3 -m venv .runtime/venv-beam
source .runtime/venv-beam/bin/activate
python -m pip install -r requirements-beam.txt
bash executar_dataflow.sh
```

O script submete um job streaming e informa o nome para acompanhamento no Console Dataflow. Configure `DATAFLOW_NUM_WORKERS` e `DATAFLOW_MAX_WORKERS` de acordo com a cota e o custo desejados. `POSTGRES_IP_TYPE` aceita `PUBLIC` ou `PRIVATE`.

O worker precisa ler a assinatura, gravar no BigQuery, conectar ao Cloud SQL e ler a referencia da senha no Secret Manager. A conta do backend precisa publicar no topico. A conta que executa conciliacao precisa de permissao de leitura nos dois destinos. A tabela PostgreSQL e o schema sao preparados com `schema.sql`, executado por um administrador antes da primeira carga:

```bash
psql "$POSTGRES_DB" \
  -v schema_postgres="${POSTGRES_SCHEMA:-streaming_lab}" \
  -v usuario_postgres="$POSTGRES_USER" \
  -f schema.sql
```

O usuario gravador precisa inserir e consultar a chave `transaction_id` para `ON CONFLICT DO NOTHING`; nao precisa ler as demais colunas. O usuario de leitura usado pela conciliacao deve ter `USAGE` no schema e `SELECT` na tabela.

Se o usuario de leitura ja existir, aplique o mesmo DDL novamente passando tambem `-v usuario_leitura="$POSTGRES_READER_USER"`. O script cria o schema e a tabela se estiverem ausentes e reaplica os grants declarados.

Para preparar uma identidade de leitura que ainda nao existe, conecte-se ao banco como administrador e execute, substituindo o nome pelo valor de `POSTGRES_READER_USER`:

```sql
CREATE ROLE transacoes_reader_demo LOGIN;
```

Ainda no `psql`, defina a senha interativamente, sem coloca-la no comando ou no historico do shell:

```text
\password transacoes_reader_demo
```

Guarde a mesma senha como uma versao do secret indicado em `POSTGRES_READER_PASSWORD_SECRET`. O `.env` contem somente o nome do secret. A identidade Google usada localmente para conciliar precisa ler esse secret, conectar ao Cloud SQL e consultar o dataset/tabela no BigQuery; ela nao precisa de permissao de escrita. Em seguida, aplique `schema.sql` passando `-v usuario_leitura="$POSTGRES_READER_USER"` para conceder somente `USAGE` no schema e `SELECT` na tabela de transacoes.

Para inspecionar uma publicacao, use a assinatura de demonstracao configurada e faca Pull pela Console Pub/Sub. O Pull nao e uma consulta historica: mensagens confirmadas podem deixar de ser entregues naquela assinatura. Mantenha uma assinatura separada para o worker Dataflow.

## Testes locais e CI

Os testes nao publicam na nuvem. O teste Beam e ignorado quando `apache_beam` nao esta instalado:

```bash
python -m unittest discover -s tests -v
bash -n executar_local.sh executar_dataflow.sh implantar_api.sh verificar_ambiente.sh
python -m compileall -q main.py pipeline.py validacao.py conciliar_lote.py
git diff --check
```

O GitHub Actions executa os testes e verificacoes de sintaxe em cada push e pull request. O workflow nao autentica na GCP nem provisiona recursos.

Depois de publicar um lote, a conciliacao compara os IDs, cliente, valor, regiao e status por `job_id`, sem imprimir os dados:

```bash
python conciliar_lote.py UUID_DO_JOB QUANTIDADE_ESPERADA
```

Configure `POSTGRES_READER_USER` e `POSTGRES_READER_PASSWORD_SECRET` antes da conciliacao. Uma configuracao ausente e apontada como erro de uso antes das consultas aos destinos.

## Seguranca e publicacao

- `.env`, artefatos, logs, ambiente virtual e caches nao devem ser commitados.
- `.env.example` usa nomes e valores demonstrativos; substitua todos os campos antes de executar.
- Revise arquivos e historico Git separadamente. Apagar um arquivo na arvore atual nao remove seu conteudo de commits antigos.
- A chave Web do Firebase e entregue ao navegador e nao e uma chave de service account. Restrinja seu uso as APIs necessarias no Google Cloud.
- Nao publique este historico Git enquanto houver identificadores internos ou dados que nao devam ser publicos. Para uma primeira publicacao limpa, use um historico revisado e sem os commits antigos, preservando a copia privada original.

Consulte [PROPOSTA.md](PROPOSTA.md) para o objetivo do laboratorio e [PLANO_MODULARIZACAO_GCP.md](PLANO_MODULARIZACAO_GCP.md) para o roteiro de configuracao e verificacao.
