# Arquitetura

O Riffmatch é um monólito modular: uma aplicação React, uma API Flask e um banco MySQL. Redis é compartilhado pelas sessões opacas, rate limiting e pelo broker do Socket.IO. Essa divisão mantém um único deploy de backend, mas preserva limites de domínio em `routes/auth.py`, `users.py`, `matches.py`, `chat.py` e `bands.py`.

## Fluxos principais

- Autenticação: o backend grava apenas um identificador opaco no cookie `riffmatch_session`. Os dados da sessão ficam no Redis. O cookie CSRF legível pelo frontend deve voltar no header `X-CSRF-Token` em toda mutação.
- Persistência: cada caso de uso conclui sua transação antes de publicar eventos. Eventos realtime também são gravados em `outbox_events`, são acelerados pela fila RQ/Redis e o worker de varredura republica os que ficaram pendentes.
- Realtime: cada conexão autenticada entra em `user:{id}` e, sob autorização, em `band:{id}`. Todas as instâncias usam o Redis como message queue.
- Imagens: o conteúdo é decodificado pelo Pillow, limitado, reencodado como JPEG sem EXIF e salvo por um adapter local ou S3-compatible. O banco armazena somente a chave do objeto.
- Listas grandes: descoberta, mensagens e notificações usam cursores assinados e ordem estável.

## Escala horizontal

Cada container de backend usa exatamente um worker Gunicorn com threads. Para aumentar capacidade, replique o container inteiro. O balanceador precisa manter afinidade por cliente para Socket.IO, enquanto o Redis distribui eventos entre réplicas. Fotos devem usar `STORAGE_BACKEND=s3`; o volume local existe somente para desenvolvimento.

O schema evolui exclusivamente pelas revisões em `backend/migrations`. Nunca execute `db.create_all()` no startup.

## Fronteiras para evolução

As rotas são adaptadores HTTP. Regras novas devem ser extraídas para serviços do domínio correspondente e persistir por meio do SQLAlchemy, mantendo uma transação por caso de uso. Integrações externas devem publicar uma intenção na outbox para não ficarem acopladas à transação HTTP.
