# Laboratorio de transacoes em streaming no Google Cloud

O laboratorio demonstra como uma transacao solicitada pela interface
vira um evento e chega a dois destinos, sem consulta periodica ao banco.

```text
HTML local + Firebase -> API Gateway -> Cloud Run / FastAPI
  -> Pub/Sub -> Apache Beam / Dataflow
                    -> BigQuery: analise e rejeicoes
                    -> PostgreSQL: persistencia operacional
```

O Gateway autentica o acesso HTTP. O FastAPI publica um evento por
transacao. A assinatura desacopla o produtor do consumidor. Beam valida
os eventos e Dataflow executa a pipeline continuamente. As duas gravacoes
sao independentes; a identificacao por transacao permite repetir a escrita.

O aceite exige login pelo HTML, 50 IDs distintos em cada destino para
o mesmo lote, valores e status reconciliados, rejeicao de evento invalido
e recuperacao de falha sem duplicar a outra gravacao.

Nao inclui Kafka, Spark, CDC nem Raw em Parquet.
