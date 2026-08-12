# PRD — Aprisco Church Zona Norte · Gestão PGD

## Problema Original
Aplicativo web para a igreja "APRISCO CHURCH — ZONA NORTE" gerir os "Pequenos Grupos de Discipulado (PGD)" com base no documento "Plano de Gestão para Início dos Pequenos Grupos de Discipulado". Foco em organização, acompanhamento e indicadores.

## Decisões do Usuário
- Autenticação: JWT email/senha com papéis (Coordenador / Líder / Membro)
- Telas: Painel de indicadores, Grupos & Líderes, Frequência semanal, Balcão de Informações, Calendário — todas
- Sem integração WhatsApp/Telegram por enquanto
- Visual definido pelo designer (tema escuro, laranja terracota + âmbar); logo em texto estilizado

## Arquitetura
- Frontend: React 19 + Tailwind + shadcn/ui + Recharts + framer. Auth via Bearer token (localStorage `aprisco_token`).
- Backend: FastAPI + Motor/MongoDB. Rotas sob `/api`. JWT (PyJWT), bcrypt.
- Seed automático no startup: coordenador, 6 líderes, 6 PGDs, membros, 6 semanas de frequência, eventos.

## Personas
- Coordenador: gestão total (CRUD grupos, eventos, vê contatos)
- Líder: registra frequência, gerencia membros, cria eventos
- Membro/Visitante: balcão público, solicita participação

## Implementado (2026-08-12)
- Auth JWT com papéis; registro/login; seed idempotente do coordenador
- Landing pública / Balcão de Informações: busca por bairro/categoria, filtro por dia, formulário "Quero participar"
- Painel: KPIs (PGDs ativos, membros, frequência média %, líderes), tendência de frequência (área), frequência por grupo (barras), grupos ≥75%
- Grupos & Líderes: CRUD, atribuição de líder/co-líder, gestão de membros
- Frequência: check-in por membro, visitantes, oferta, resumo da palavra, pedidos de oração; histórico
- Calendário: linha do tempo de fases/reuniões/capacitações; add/delete eventos
- Celebração: grupos destaque ≥75%, histórias
- Contatos: solicitações do balcão

## Credenciais
- Coordenador: coordenador@apriscozn.com / Aprisco@2026
- Líder: ana.lider@apriscozn.com / Lider@2026

## Backlog (P1/P2)

## Implementado — Iteração 2/3/4 (2026-08-12)
- Relatório Pastoral mensal em PDF (reportlab) + KPIs e tabela por grupo
- Certificados de Participação em PDF (individual + lote) com meta configurável
- Pesquisa de Satisfação (form público /pesquisa) + resultados agregados e por grupo
- Ambiente de Pedidos de Oração: form público /oracao (público/confidencial, nome obrigatório, "Vou orar"), gestão /oracoes (status novo/orando/respondido)
- Ranking dos Grupos no painel (frequência 70% + satisfação 30%)
- Meta Global de frequência (coordenador) aplicada em painel/celebração/certificados
- Upload de foto do grupo via Emergent Object Storage (exibida nos cards e no balcão)

## Backlog Restante (P1/P2)
- P1: Notificações WhatsApp/Telegram para líderes; envio do relatório por e-mail (Resend/SendGrid)
- P2: Ownership check (líder só edita o próprio grupo); prevenção de frequência duplicada
- P2: Rate-limit/captcha nos endpoints públicos (surveys/prayers/pray)
- P2: Modularizar server.py em routers; run_in_threadpool para PDF/storage
- P2: httpOnly cookie auth em vez de localStorage
