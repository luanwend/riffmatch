# Riffmatch

O Riffmatch conecta músicos por localização, instrumentos e preferências musicais. O projeto usa React, Flask, MySQL, Redis e Socket.IO em um monólito modular preparado para execução horizontal.

## O que já está implementado

- cadastro, login, descoberta, likes, matches, amizades, chat direto e bandas;
- sessão opaca no Redis com cookie `HttpOnly`, CSRF e logout com revogação;
- rate limiting compartilhado pelo Redis;
- upload validado pelo conteúdo, reencodado sem EXIF e com adapter local/S3;
- paginação por cursor em descoberta, mensagens e notificações;
- conversas diretas únicas, constraints e índices compostos;
- Socket.IO com rooms por usuário/banda e broker Redis;
- transactional outbox para publicação confiável de eventos;
- migrações Alembic, testes, lint, auditorias e CI;
- logs JSON, request ID, métricas Prometheus e health checks;
- imagens Docker e Compose com MySQL e Redis.

Detalhes de desenho e operação estão em [docs/architecture.md](docs/architecture.md) e [docs/operations.md](docs/operations.md).

## Ambiente com Docker

Requisitos: Docker com Compose.

```powershell
Copy-Item .env.compose.example .env
# Troque todas as senhas e gere SESSION_SECRET_KEY com pelo menos 32 bytes aleatórios.
docker compose up --build
```

A aplicação fica em `http://localhost:8080`. O backend usa Gunicorn; as migrações são aplicadas pelo entrypoint e um processo separado despacha a outbox. O Compose usa `APP_ENV=development` por padrão para funcionar em HTTP local. Produção exige HTTPS e `APP_ENV=production`.

## Ambiente local

Requisitos: Python 3.12+, Node 24+, MySQL 8.4 e Redis 7.

Backend:

```powershell
Set-Location backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Configure DATABASE_URL, REDIS_URL e SESSION_SECRET_KEY.
flask --app app db upgrade
python seed.py                 # opcional; senha dos usuários demo: password1234
python app.py                  # somente desenvolvimento
```

Frontend, em outro terminal:

```powershell
Set-Location frontend
npm install
npm run dev
```

Não use `python app.py` em produção. O container inicia `gunicorn` com um worker e threads; escale replicando o container e mantenha sticky sessions no balanceador.

## Qualidade e segurança

```powershell
# Backend
Set-Location backend
.\venv\Scripts\ruff.exe check .
.\venv\Scripts\ruff.exe format --check .
.\venv\Scripts\python.exe -m pytest --cov=.
.\venv\Scripts\pip-audit.exe -r requirements-dev.txt

# Frontend
Set-Location ..\frontend
npm run lint
npm run format:check
npm run test
npm run build
npm audit --omit=dev --audit-level=high
```

O workflow em `.github/workflows/ci.yml` também valida uma sequência upgrade/rollback/upgrade das migrações e executa detecção de segredos.

## API de sessão

- `POST /api/auth/register` e `POST /api/auth/login` criam o cookie e retornam apenas o usuário.
- `GET /api/auth/session` restaura a sessão do frontend.
- `POST /api/auth/logout` revoga a sessão.
- mutações autenticadas enviam o valor do cookie `csrf_token` no header `X-CSRF-Token`.

Erros seguem o formato:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Dados inválidos.",
    "details": {},
    "request_id": "..."
  }
}
```

Listas paginadas retornam `{ "items": [], "next_cursor": null }`. O cursor é opaco e assinado pelo backend.

## Migrações e carga

Crie uma revisão com `flask --app app db migrate -m "descrição"` e revise o arquivo antes de executar `flask --app app db upgrade`. O startup nunca chama `db.create_all()`.

O cenário de referência para 100 usuários HTTP e 500 sockets está em `load/k6.js`. Para os sockets, forneça uma sessão de teste dedicada:

```powershell
k6 run -e BASE_URL=http://localhost:8080 -e SESSION_COOKIE=<id-da-sessao> load/k6.js
```

Use apenas dados descartáveis no teste de carga.
