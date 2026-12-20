# Plano de modularizacao do laboratorio GCP

Manter o fluxo Firebase, Gateway, Cloud Run, Pub/Sub e Dataflow com destinos BigQuery e Cloud SQL configuravel por perfil, sem alterar codigo para trocar de ambiente.

1. Registrar commit, divergencia Git, identidade CLI e ADC, recursos e estado dos servicos antes de modificar a nuvem.
2. Configurar recursos e identidades em `.env`, com exemplos ficticios; guardar senhas somente no Secret Manager.
3. Validar variaveis, autenticacao e existencia de recursos por diagnostico somente leitura, sem expor segredos.
4. Permitir configurar workers e IP publico ou privado; documentar requisitos de rede privada e custos.
5. Executar testes locais, verificar exclusao de credenciais dos pacotes e auditar historico Git antes de qualquer publicacao.
6. Em recursos de teste isolados, executar lote autenticado de 50, reconciliar os dois destinos, testar repeticao, rejeicao e recuperacao.
7. Registrar evidencias e encerrar recursos de teste somente depois de verificar dependencias. Nao alterar recursos compartilhados nem fazer push automaticamente.
