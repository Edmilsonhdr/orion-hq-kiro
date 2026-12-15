-- Orion HQ — schema do domínio (Postgres / Neon)
--
-- Tudo idempotente (create ... if not exists) para poder rodar o setup várias vezes.
-- Domínio em português; full-text search com config `portuguese` (tsvector).
-- As tabelas do checkpointer do LangGraph são criadas por PostgresSaver.setup()
-- no scripts/setup_db.py, não aqui.

-- Chat do grupo: perguntas dos sócios e respostas do Orquestrador.
create table if not exists mensagens (
  id bigserial primary key,
  autor text not null,
  texto text not null,
  run_id text,
  criado_em timestamptz not null default now()
);

-- Atividades: cada passo de cada agente (observabilidade do escritório/log).
create table if not exists atividades (
  id bigserial primary key,
  run_id text,
  agente text not null,
  tipo text not null,
  detalhe text,
  dados jsonb,
  tokens integer not null default 0,
  criado_em timestamptz not null default now()
);
create index if not exists atividades_criado_idx on atividades (criado_em);

-- Changelog: memória do projeto (PRs do GitHub, notas, resumos).
-- `busca` é um tsvector gerado a partir de titulo + resumo, config portuguese.
create table if not exists changelog (
  id bigserial primary key,
  fonte text not null,
  referencia text,
  titulo text not null,
  resumo text not null,
  url text,
  autor text,
  criado_em timestamptz not null default now(),
  busca tsvector generated always as (
    to_tsvector('portuguese', coalesce(titulo, '') || ' ' || coalesce(resumo, ''))
  ) stored
);
create index if not exists changelog_busca_idx on changelog using gin (busca);
-- Upsert de PR: um mesmo (fonte, referencia) não gera duas entradas.
create unique index if not exists changelog_ref_idx
  on changelog (fonte, referencia) where referencia is not null;

-- Aprovações: fila de ações que esperam decisão humana.
create table if not exists aprovacoes (
  id bigserial primary key,
  run_id text not null,
  chave text not null unique,              -- run_id:passo (idempotência do nó de aprovação)
  tipo text not null,
  proposta jsonb not null,
  pedido_por text,
  status text not null default 'pendente', -- pendente | aprovada | recusada | erro | obsoleta
  decidido_por text,
  criado_em timestamptz not null default now(),
  decidido_em timestamptz
);
-- Decisão gravada (true = aprovar), para retomar o run se a retomada falhar
-- (status 'erro').
alter table aprovacoes add column if not exists aprovado boolean;

-- Reuniões: criadas somente após aprovação humana.
create table if not exists reunioes (
  id bigserial primary key,
  titulo text not null,
  inicio timestamptz not null,
  fim timestamptz not null,
  participantes text[] not null default '{}',
  pauta text[] not null default '{}',
  criado_por text,
  run_id text,
  criado_em timestamptz not null default now()
);
-- Mesma chave da aprovação (run_id:passo): retomar o run não duplica a reunião.
alter table reunioes add column if not exists chave text;
create unique index if not exists reunioes_chave_idx on reunioes (chave);
-- Incidentes: erros de produção do Orion detectados pelo Vigia (Rui) via Sentry.
-- Deduplicados por sentry_issue_id; o diagnóstico do Rui fica em `diagnostico`.
create table if not exists incidentes (
  id                      bigserial primary key,
  sentry_issue_id         text not null unique,
  projeto                 text not null,            -- app | backend | desconhecido
  titulo                  text not null,
  nivel                   text,                     -- error | fatal | warning
  culpado                 text,
  release                 text,
  ambiente                text,
  url                     text,
  stack                   jsonb,                    -- frames já filtrados pela whitelist
  ocorrencias             integer not null default 1,
  usuarios_afetados       integer not null default 0,
  primeira_vez            timestamptz not null default now(),
  ultima_vez              timestamptz not null default now(),
  status                  text not null default 'aberto',  -- aberto | diagnosticado | resolvido | ignorado
  diagnostico             jsonb,
  diagnostico_iniciado_em timestamptz,
  diagnosticado_em        timestamptz,
  criado_em               timestamptz not null default now()
);
create index if not exists incidentes_status_idx on incidentes (status);

-- Docs: documentação e textos dos sócios, em markdown. `busca` pondera o título (A) acima do
-- conteúdo (B), config portuguese. `documento_versoes` guarda o estado ANTERIOR a cada edição.
create table if not exists documentos (
  id bigserial primary key,
  titulo text not null,
  conteudo text not null default '',
  pasta text,
  tags text[] not null default '{}',
  autor text not null,
  arquivado boolean not null default false,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now(),
  busca tsvector generated always as (
    setweight(to_tsvector('portuguese', coalesce(titulo, '')), 'A') ||
    setweight(to_tsvector('portuguese', coalesce(conteudo, '')), 'B')
  ) stored
);
create index if not exists documentos_busca_idx on documentos using gin (busca);
create index if not exists documentos_atualizado_idx on documentos (atualizado_em desc);

create table if not exists documento_versoes (
  id bigserial primary key,
  documento_id bigint not null references documentos(id) on delete cascade,
  titulo text not null,
  conteudo text not null,
  editado_por text not null,
  criado_em timestamptz not null default now()
);
create index if not exists documento_versoes_doc_idx
  on documento_versoes (documento_id, criado_em desc);

-- Comercial: CRM leve (spec `.kiro/specs/comercial`). Só dados COMERCIAIS, nunca dados de saúde.
-- Tipos, áreas, etapas e pacotes são text validados em código.
create table if not exists organizacoes (
  id bigserial primary key,
  nome text not null,
  tipo text not null default 'clinica',   -- clinica | autonomo | empresa | outro
  area text,                              -- nutricao | educacao_fisica | ambas | outra
  cidade text,
  site text,
  observacoes text,
  arquivada boolean not null default false,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now()
);
create unique index if not exists organizacoes_nome_ativa_idx
  on organizacoes (lower(nome)) where not arquivada;

create table if not exists contatos (
  id bigserial primary key,
  organizacao_id bigint not null references organizacoes(id) on delete cascade,
  nome text not null,
  cargo text,
  email text,
  telefone text,
  criado_em timestamptz not null default now()
);
create index if not exists contatos_org_idx on contatos (organizacao_id);
-- Especialização do contato (ex.: nutrição esportiva); usada no cadastro de lead.
alter table contatos add column if not exists especialidade text;
-- Instagram do contato, só o usuário (sem @ nem link).
alter table contatos add column if not exists instagram text;

create table if not exists negocios (
  id bigserial primary key,
  organizacao_id bigint not null references organizacoes(id),
  titulo text not null,
  etapa text not null default 'lead',     -- lead|contato|demonstracao|piloto|proposta|ganho|perdido
  valor_mensal numeric(12,2),
  pacientes_ativos integer,
  plano_interesse text,                   -- essencial | completo
  usa_hoje text,
  origem text,
  responsavel text not null,
  proximo_passo text,
  proximo_passo_em date,
  etapa_desde timestamptz not null default now(),
  fechado_em timestamptz,
  motivo_perda text,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now()
);
create index if not exists negocios_etapa_idx on negocios (etapa);
create index if not exists negocios_org_idx on negocios (organizacao_id);

create table if not exists interacoes (
  id bigserial primary key,
  negocio_id bigint not null references negocios(id) on delete cascade,
  tipo text not null,                     -- ligacao|reuniao|email|whatsapp|nota|etapa (etapa é do sistema)
  resumo text not null,
  ocorrida_em timestamptz not null default now(),
  autor text not null,
  criado_em timestamptz not null default now()
);
create index if not exists interacoes_negocio_idx on interacoes (negocio_id, ocorrida_em desc);

-- Docs: página pai (subpáginas). Nulo = página de topo; o pai nunca é apagado (só arquivado).
alter table documentos add column if not exists pai_id bigint references documentos(id) on delete set null;
create index if not exists documentos_pai_idx on documentos (pai_id);

-- Presença: quem está com o HQ aberto (heartbeat do front a cada ~30 s).
create table if not exists presenca (
  usuario text primary key,
  visto_em timestamptz not null default now()
);

-- Login: tentativas falhas recentes por usuário (limite de tentativas contra adivinhação de senha).
create table if not exists login_tentativas (
  id bigserial primary key,
  usuario text not null,
  criado_em timestamptz not null default now()
);
create index if not exists login_tentativas_idx on login_tentativas (usuario, criado_em);

-- Docs: ordem manual das subpáginas (menor primeiro) e comentários com menção (@usuario).
alter table documentos add column if not exists ordem integer not null default 0;

create table if not exists documento_comentarios (
  id bigserial primary key,
  documento_id bigint not null references documentos(id) on delete cascade,
  autor text not null,
  texto text not null,
  criado_em timestamptz not null default now()
);
create index if not exists documento_comentarios_doc_idx on documento_comentarios (documento_id, criado_em);

-- Chat: várias conversas. Mensagens sem conversa (conversa_id nulo) pertencem à conversa "Geral".
create table if not exists conversas (
  id bigserial primary key,
  titulo text not null,
  criado_por text not null,
  criado_em timestamptz not null default now(),
  arquivada boolean not null default false
);
alter table mensagens add column if not exists conversa_id bigint references conversas(id) on delete set null;
create index if not exists mensagens_conversa_idx on mensagens (conversa_id, id);

-- Chat privado: `usuario` é o dono da mensagem (quem escreveu, ou quem pediu a resposta do Orquestrador).
-- Nulo = aviso automático do sistema (Vigia, GitHub, resumos), visível a todos na "Geral".
alter table mensagens add column if not exists usuario text;
update mensagens set usuario = autor where usuario is null and autor <> 'Orquestrador';
update mensagens m set usuario = a.dados->>'autor'
  from atividades a
  where m.usuario is null and m.run_id is not null and a.run_id = m.run_id and a.tipo = 'inicio'
    and a.dados->>'autor' is not null;
create index if not exists mensagens_usuario_idx on mensagens (usuario, conversa_id, id);

-- Comercial: checklist do piloto (itens por negócio) e anexos (arquivos guardados no próprio banco).
create table if not exists piloto_itens (
  id bigserial primary key,
  negocio_id bigint not null references negocios(id) on delete cascade,
  texto text not null,
  feito boolean not null default false,
  feito_por text,
  feito_em timestamptz,
  ordem integer not null default 0,
  criado_em timestamptz not null default now()
);
create index if not exists piloto_itens_negocio_idx on piloto_itens (negocio_id, ordem, id);

create table if not exists anexos (
  id bigserial primary key,
  entidade text not null,                 -- documento | negocio
  entidade_id bigint not null,
  nome text not null,
  tipo text not null,                     -- tipo MIME
  tamanho integer not null,
  conteudo bytea not null,
  autor text not null,
  criado_em timestamptz not null default now()
);
create index if not exists anexos_entidade_idx on anexos (entidade, entidade_id, id);

-- Tarefas: quadro Kanban por pessoa (cada sócia tem o seu, e dá para ver o de todas).
create table if not exists tarefas (
  id bigserial primary key,
  titulo text not null,
  descricao text,
  status text not null default 'a_fazer',      -- a_fazer | fazendo | bloqueada | feito
  prioridade text not null default 'normal',   -- baixa | normal | alta
  responsavel text not null,
  criado_por text not null,
  prazo date,
  ordem integer not null default 0,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now(),
  concluida_em timestamptz
);
create index if not exists tarefas_quadro_idx on tarefas (responsavel, status, ordem);

-- Tarefas: colunas do quadro, uma lista por pessoa (`usuario`). Linhas com usuario = '' são o modelo antigo
-- (compartilhado): servem só para recuperar colunas personalizadas que ainda tenham tarefas.
create table if not exists tarefa_colunas (
  chave text not null,
  nome text not null,
  ordem integer not null default 0,
  concluida boolean not null default false   -- coluna de "feito": marca a conclusão e some do quadro após 14 dias
);
alter table tarefa_colunas add column if not exists usuario text not null default '';
do $$
begin
  if exists (select 1 from pg_constraint where conrelid = 'tarefa_colunas'::regclass and contype = 'p'
             and array_length(conkey, 1) = 1) then
    alter table tarefa_colunas drop constraint tarefa_colunas_pkey;
  end if;
  if not exists (select 1 from pg_constraint where conrelid = 'tarefa_colunas'::regclass and contype = 'p') then
    alter table tarefa_colunas add primary key (usuario, chave);
  end if;
end $$;
insert into tarefa_colunas (usuario, chave, nome, ordem, concluida) values
  ('', 'a_fazer', 'A fazer', 0, false), ('', 'fazendo', 'Fazendo', 1, false),
  ('', 'bloqueada', 'Bloqueada', 2, false), ('', 'feito', 'Feito', 3, true)
on conflict do nothing;
alter table tarefas add column if not exists documento_id bigint references documentos(id) on delete set null;
alter table tarefas add column if not exists negocio_id bigint references negocios(id) on delete set null;
create index if not exists tarefas_negocio_idx on tarefas (negocio_id);
create index if not exists tarefas_documento_idx on tarefas (documento_id);

-- Tarefas no estilo Jira: tipo, etiquetas, pontos, subtarefas (pai_id), épicos (tarefa do tipo 'epico',
-- ligada por epico_id), sprints, comentários, histórico de mudanças, vínculos entre tarefas e filtros salvos.
create table if not exists tarefa_sprints (
  id bigserial primary key,
  nome text not null,
  objetivo text,
  inicio date,
  fim date,
  estado text not null default 'planejada',   -- planejada | ativa | encerrada
  criado_por text not null,
  criado_em timestamptz not null default now(),
  iniciada_em timestamptz,
  encerrada_em timestamptz
);
create unique index if not exists tarefa_sprints_uma_ativa on tarefa_sprints ((estado)) where estado = 'ativa';

alter table tarefas add column if not exists tipo text not null default 'tarefa';  -- tarefa | bug | melhoria | historia | epico
alter table tarefas add column if not exists etiquetas text[] not null default '{}';
alter table tarefas add column if not exists pontos integer;
alter table tarefas add column if not exists pai_id bigint references tarefas(id) on delete cascade;
alter table tarefas add column if not exists epico_id bigint references tarefas(id) on delete set null;
alter table tarefas add column if not exists sprint_id bigint references tarefa_sprints(id) on delete set null;
alter table tarefas add column if not exists ordem_backlog integer not null default 0;
create index if not exists tarefas_pai_idx on tarefas (pai_id);
create index if not exists tarefas_epico_idx on tarefas (epico_id);
create index if not exists tarefas_sprint_idx on tarefas (sprint_id);

create table if not exists tarefa_comentarios (
  id bigserial primary key,
  tarefa_id bigint not null references tarefas(id) on delete cascade,
  autor text not null,
  texto text not null,
  criado_em timestamptz not null default now(),
  editado_em timestamptz
);
create index if not exists tarefa_comentarios_idx on tarefa_comentarios (tarefa_id, id);

create table if not exists tarefa_historico (
  id bigserial primary key,
  tarefa_id bigint not null references tarefas(id) on delete cascade,
  autor text not null,
  campo text not null,
  de text,
  para text,
  criado_em timestamptz not null default now()
);
create index if not exists tarefa_historico_idx on tarefa_historico (tarefa_id, id);

create table if not exists tarefa_vinculos (
  id bigserial primary key,
  origem_id bigint not null references tarefas(id) on delete cascade,
  destino_id bigint not null references tarefas(id) on delete cascade,
  tipo text not null,                          -- bloqueia | relacionada | duplica
  criado_por text not null,
  criado_em timestamptz not null default now(),
  unique (origem_id, destino_id, tipo)
);

create table if not exists tarefa_filtros (
  id bigserial primary key,
  usuario text not null,
  nome text not null,
  filtros jsonb not null default '{}',
  criado_em timestamptz not null default now()
);
create index if not exists tarefa_filtros_usuario_idx on tarefa_filtros (usuario, id);

-- Agentes: cadastro editável na tela Agentes. Os nativos (sistema = true) têm código próprio; só nome,
-- cor, sala, descrição (roteamento), instruções adicionais, posição e ativo são editáveis. Os criados
-- na tela rodam pelo especialista genérico, com as ferramentas do catálogo (api/_orion/agentes.py).
create table if not exists agentes (
  id text primary key,
  nome text not null,
  papel text not null,
  cor text not null default '#8FA3C7',
  sala text not null default 'Copa',
  modelo text not null default 'sonnet',          -- sonnet | haiku (só vale para os criados na tela)
  descricao text not null default '',             -- quando o Orquestrador deve chamar este agente
  instrucoes text not null default '',
  ferramentas text[] not null default '{}',
  exige_aprovacao boolean not null default true,
  ativo boolean not null default true,
  sistema boolean not null default false,
  pos_x integer,
  pos_y integer,
  passos jsonb,                                   -- reservado: encadeamento simples no futuro
  criado_por text,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now()
);
insert into agentes (id, nome, papel, cor, sala, modelo, descricao, sistema, pos_x, pos_y) values
  ('orq', 'Atlas', 'Orquestrador', '#4C8DFF', 'Sala do Chefe', 'sonnet', '', true, 330, 200),
  ('tech', 'Tobias', 'Tech', '#3FC1C9', 'Engenharia', 'sonnet',
   'produto/código/PRs do app Orion e documentação técnica', true, 60, 40),
  ('agenda', 'Lia', 'Agenda', '#7BD88F', 'Agenda', 'sonnet', 'reuniões e pautas', true, 600, 40),
  ('negocios', 'Bento', 'Negócios', '#A58BFF', 'Negócios', 'sonnet',
   'custos, métricas, decisões, documentos de negócio e o COMERCIAL (leads, funil de vendas, propostas, clínicas/empresas/autônomos clientes)',
   true, 60, 360),
  ('work', 'Pipo', 'Worker', '#8FA3C7', 'Baia dos Workers', 'haiku', '', true, 600, 360),
  ('vigia', 'Rui', 'Vigia', '#FF7A59', 'Guarita', 'sonnet',
   'erros, falhas, instabilidade e incidentes do app ou do backend', true, 330, 400)
on conflict (id) do nothing;

-- Piloto: métricas de uso registradas à mão por negócio (só contagens, nunca dado de saúde).
create table if not exists negocio_metricas (
  id bigserial primary key,
  negocio_id bigint not null references negocios(id) on delete cascade,
  medido_em date not null,
  profissionais_ativos integer,
  pacientes_cadastrados integer,
  pacientes_registrando integer,
  observacao text,
  autor text not null,
  criado_em timestamptz not null default now()
);
create index if not exists negocio_metricas_idx on negocio_metricas (negocio_id, medido_em desc, id desc);

-- Auditoria: quem fez qual mudança (método, caminho e status; nunca o conteúdo enviado).
create table if not exists auditoria (
  id bigserial primary key,
  usuario text,
  metodo text not null,
  caminho text not null,
  status integer not null,
  criado_em timestamptz not null default now()
);
create index if not exists auditoria_criado_idx on auditoria (criado_em desc);

-- Segundo fator (TOTP): `ativo` só depois de confirmar um código; `ultimo_passo` impede reaproveitar o mesmo código.
create table if not exists totp (
  usuario text primary key,
  segredo text not null,
  ativo boolean not null default false,
  ultimo_passo bigint not null default 0,
  criado_em timestamptz not null default now()
);

-- Notificações das tarefas (sino): menção, atribuição, comentário e atualização em tarefa sua.
create table if not exists notificacoes (
  id bigserial primary key,
  usuario text not null,
  tipo text not null check (tipo in ('mencao', 'atribuicao', 'comentario', 'atualizacao')),
  autor text not null,
  tarefa_id bigint not null references tarefas(id) on delete cascade,
  detalhe text,
  lida boolean not null default false,
  criado_em timestamptz not null default now()
);
create index if not exists notificacoes_usuario_idx on notificacoes (usuario, lida, criado_em desc);

-- Nome de exibição de cada pessoa do HQ (o login continua vindo de ORION_USERS).
create table if not exists perfis (
  usuario text primary key,
  nome text not null,
  atualizado_em timestamptz not null default now()
);

-- GMUD (gestão de mudanças): pedido de mudança com janela, planos, aprovadores e resultado.
create table if not exists gmuds (
  id bigserial primary key,
  titulo text not null,
  descricao text,
  justificativa text,
  tipo text not null default 'normal' check (tipo in ('normal', 'padrao', 'emergencial')),
  ambiente text not null default 'producao' check (ambiente in ('producao', 'homologacao', 'desenvolvimento')),
  sistemas text[] not null default '{}',
  impacto text not null default 'medio' check (impacto in ('baixo', 'medio', 'alto')),
  probabilidade text not null default 'media' check (probabilidade in ('baixa', 'media', 'alta')),
  inicio timestamptz,
  fim timestamptz,
  executor text,
  criado_por text not null,
  status text not null default 'rascunho' check (status in
    ('rascunho', 'em_aprovacao', 'aprovada', 'reprovada', 'em_execucao', 'concluida', 'revertida', 'cancelada')),
  plano_implantacao text,
  plano_rollback text,
  plano_testes text,
  resultado text check (resultado in ('sucesso', 'com_problemas')),
  resultado_obs text,
  tarefa_id bigint references tarefas(id) on delete set null,
  criado_em timestamptz not null default now(),
  atualizado_em timestamptz not null default now()
);
create table if not exists gmud_aprovadores (
  gmud_id bigint not null references gmuds(id) on delete cascade,
  usuario text not null,
  decisao text check (decisao in ('aprovada', 'reprovada')),
  comentario text,
  decidido_em timestamptz,
  primary key (gmud_id, usuario)
);
create table if not exists gmud_eventos (
  id bigserial primary key,
  gmud_id bigint not null references gmuds(id) on delete cascade,
  autor text not null,
  tipo text not null,          -- comentario | status | edicao | decisao
  texto text,
  criado_em timestamptz not null default now()
);
create index if not exists gmud_eventos_idx on gmud_eventos (gmud_id, id);
