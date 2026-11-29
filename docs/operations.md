# Operação

## Configuração de produção

Use `APP_ENV=production`. O processo se recusa a iniciar sem `DATABASE_URL`, `REDIS_URL`, `ALLOWED_ORIGINS` e `SESSION_SECRET_KEY`. A chave de sessão deve ter pelo menos 32 bytes aleatórios e nunca deve entrar no repositório.

Termine TLS no balanceador, encaminhe `X-Forwarded-Proto` e exponha somente o frontend. Cookies de produção usam `Secure`, `HttpOnly` e `SameSite=Lax`; HSTS é emitido apenas em produção.

## Deploy e migrações

1. Faça backup do MySQL.
2. Execute `flask --app app db upgrade` uma vez, antes de liberar as novas réplicas.
3. Inicie o backend com um worker por container e o `outbox-worker`.
4. Verifique `/health/live`, `/health/ready` e `/metrics`.
5. Faça rollback do artefato e `flask --app app db downgrade <revisão>` somente quando a revisão declarar rollback seguro.

O entrypoint do container executa a migração por padrão. Em orquestradores, prefira um job único de migração e use `RUN_MIGRATIONS=false` nas réplicas.

## Backup e restauração

Crie diariamente um dump consistente com `mysqldump --single-transaction --routines --triggers riffmatch`, criptografe-o e envie para armazenamento fora do cluster. Teste a restauração mensalmente em um banco isolado com `mysql riffmatch_restore < backup.sql`, depois execute as verificações de contagem e integridade.

Para S3-compatible, habilite versionamento e lifecycle no bucket. O banco e o bucket precisam usar o mesmo ponto de restauração para evitar referências órfãs.

## Rotação de segredos

- Banco e S3: crie uma credencial nova, atualize os containers, valide e só então revogue a anterior.
- Sessão: trocar `SESSION_SECRET_KEY` invalida cookies assinados. Faça a troca em janela anunciada e remova as chaves `riffmatch:session:*` do Redis depois que todas as réplicas estiverem na chave nova.
- Redis: aceite temporariamente a credencial antiga e a nova durante o rolling deploy, quando o provedor permitir.

Nunca registre cookies, tokens CSRF, senhas ou corpos de upload. O Sentry está desabilitado sem `SENTRY_DSN` e é inicializado com envio de PII desativado.

## Retenção e incidentes

Defina a retenção conforme o propósito acadêmico: notificações lidas por 90 dias, eventos publicados da outbox por 7 dias e mensagens conforme a política informada aos usuários. Faça exclusões em lotes pequenos e monitore locks.

Alertas mínimos: `/health/ready` indisponível, taxa de erro acima de 1%, p95 acima de 500 ms, crescimento de eventos não publicados e uso de conexões do MySQL. Logs são JSON e carregam `request_id`; o mesmo ID é devolvido em `X-Request-ID` e nos erros da API.

Após carregar um volume representativo, execute `backend/scripts/explain_indexes.sql` e arquive os planos. Consultas de descoberta devem usar os índices `ix_users_*_created`; históricos e notificações devem evitar filesort sobre a tabela inteira.

Em incidente, preserve logs, identifique a primeira versão afetada, revogue as credenciais expostas e documente causa, impacto e ações corretivas. Não apague evidências antes do backup.
