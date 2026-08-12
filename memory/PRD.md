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
- P1: Notificações WhatsApp/Telegram para líderes
- P1: Feedback mensal / pesquisa de satisfação; certificados de participação
- P2: Ownership check (líder só edita o próprio grupo); prevenção de frequência duplicada mesmo dia
- P2: Relatórios exportáveis (PDF/planilha); paginação
- P2: httpOnly cookie auth em vez de localStorage
