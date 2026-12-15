// Tipos e utilitários do módulo Comercial (spec comercial). As chamadas usam `obter`/`enviar`/
// `atualizar` de `lib/api.ts`. Só dados comerciais: nunca dados de saúde de pessoas.

export const ETAPAS = ["lead", "contato", "demonstracao", "piloto", "proposta", "ganho", "perdido"] as const;
export type Etapa = (typeof ETAPAS)[number];
export const ETAPAS_ABERTAS: readonly Etapa[] = ETAPAS.slice(0, 5);

export const ROTULO_ETAPA: Record<Etapa, string> = {
  lead: "Lead",
  contato: "Contato",
  demonstracao: "Demonstração",
  piloto: "Piloto",
  proposta: "Proposta",
  ganho: "Ganho",
  perdido: "Perdido",
};

export const TIPOS_ORG = ["clinica", "autonomo", "empresa", "outro"] as const;
export const ROTULO_TIPO_ORG: Record<string, string> = {
  clinica: "Clínica",
  autonomo: "Profissional autônomo",
  empresa: "Empresa",
  outro: "Outro",
};

export const AREAS = ["nutricao", "educacao_fisica", "ambas", "outra"] as const;
export const ROTULO_AREA: Record<string, string> = {
  nutricao: "Nutrição",
  educacao_fisica: "Educação física",
  ambas: "Nutrição e educação física",
  outra: "Outra",
};

export const TIPOS_INTERACAO = ["ligacao", "reuniao", "email", "whatsapp", "nota"] as const;
export const ROTULO_INTERACAO: Record<string, string> = {
  ligacao: "Ligação",
  reuniao: "Reunião",
  email: "E-mail",
  whatsapp: "WhatsApp",
  nota: "Nota",
  etapa: "Etapa",
  alteracao: "Alteração",
};

export const PLANOS = ["essencial", "completo"] as const;

export type Negocio = {
  id: number;
  organizacao_id: number;
  organizacao_nome: string;
  organizacao_tipo: string;
  organizacao_cidade?: string | null;
  titulo: string;
  etapa: Etapa;
  valor_mensal: number | null;
  pacientes_ativos: number | null;
  plano_interesse: string | null;
  usa_hoje: string | null;
  origem: string | null;
  responsavel: string;
  proximo_passo: string | null;
  proximo_passo_em: string | null;
  etapa_desde: string;
  fechado_em: string | null;
  motivo_perda: string | null;
  criado_em: string;
  atualizado_em: string;
};

export type Interacao = {
  id: number;
  negocio_id: number;
  tipo: string;
  resumo: string;
  ocorrida_em: string;
  autor: string;
};

export type Contato = {
  id: number;
  organizacao_id: number;
  nome: string;
  cargo: string | null;
  especialidade?: string | null;
  instagram?: string | null;
  email: string | null;
  telefone: string | null;
};

export type NegocioDetalhe = Negocio & { interacoes: Interacao[]; contatos: Contato[] };

export type Organizacao = {
  id: number;
  nome: string;
  tipo: string;
  area: string | null;
  cidade: string | null;
  site: string | null;
  observacoes: string | null;
  arquivada: boolean;
  negocios_abertos?: number;
  total_contatos?: number;
};

export type OrganizacaoDetalhe = Organizacao & { contatos: Contato[]; negocios: Negocio[] };

export type Hoje = {
  vencidos: Negocio[];
  hoje: Negocio[];
  proximos: Negocio[];
  sem_passo: Negocio[];
};

export type ResumoFunil = {
  por_etapa: Record<string, { quantidade: number; valor_mensal: number }>;
  abertos: number;
  valor_mensal_potencial: number;
  ganhos_30d: number;
  perdidos_30d: number;
  conversao_90d: number | null;
  vencidos: number;
  sem_passo: number;
  parados: number;
};

const REAIS = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

export function formatarReais(valor: number | null | undefined): string {
  return valor === null || valor === undefined ? "—" : REAIS.format(valor);
}

// "2026-11-05" (ou ISO completo) → "05/11/2026", sem passar por fuso (a data é do calendário).
export function formatarDia(dia: string | null | undefined): string {
  if (!dia) return "—";
  const [ano, mes, d] = dia.slice(0, 10).split("-");
  return ano && mes && d ? `${d}/${mes}/${ano}` : "—";
}

export function hojeISO(agora: Date = new Date()): string {
  const f = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Sao_Paulo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
  return f.format(agora);
}

export type SituacaoPasso = "vencido" | "hoje" | "ok" | "sem";

// Compara só datas (AAAA-MM-DD), que ordenam como texto.
export function situacaoPasso(dia: string | null | undefined, hoje: string = hojeISO()): SituacaoPasso {
  if (!dia) return "sem";
  const d = dia.slice(0, 10);
  if (d < hoje) return "vencido";
  return d === hoje ? "hoje" : "ok";
}

export function porcentagem(valor: number | null | undefined): string {
  return valor === null || valor === undefined ? "—" : `${Math.round(valor * 100)}%`;
}

// Campos de texto opcionais vazios viram null; números vazios também.
export function numeroOuNulo(texto: string): number | null {
  const limpo = texto.trim().replace(",", ".");
  if (!limpo) return null;
  const n = Number(limpo);
  return Number.isFinite(n) ? n : NaN;
}

// ---- Resumo por etapa (gráfico do funil)

export type LinhaEtapa = { etapa: Etapa; quantidade: number; valor: number };

// Quantidade e valor mensal por etapa, só das etapas em aberto (ganho/perdido ficam de fora).
export function resumoPorEtapa(negocios: Negocio[]): LinhaEtapa[] {
  return ETAPAS.filter((e) => e !== "ganho" && e !== "perdido").map((etapa) => {
    const doEstagio = negocios.filter((n) => n.etapa === etapa);
    return {
      etapa,
      quantidade: doEstagio.length,
      valor: doEstagio.reduce((s, n) => s + (n.valor_mensal ?? 0), 0),
    };
  });
}

// ---- Modelos de mensagem (WhatsApp/e-mail) para a sócia copiar. Sem preços: ela completa.

export type ModeloMensagem = { id: string; rotulo: string; assunto: string; texto: string };

export function modelosDeMensagem(
  n: Pick<Negocio, "organizacao_nome" | "organizacao_tipo" | "plano_interesse">,
  contato: string | null,
  remetente: string
): ModeloMensagem[] {
  const oi = contato ? `Olá, ${contato.split(" ")[0]}!` : "Olá!";
  const lugar = n.organizacao_nome;
  const quem = n.organizacao_tipo === "autonomo" ? "o seu trabalho" : `a ${lugar}`;
  return [
    {
      id: "primeiro",
      assunto: `Conheça o Orion para ${lugar}`,
      rotulo: "Primeiro contato",
      texto: `${oi} Aqui é ${remetente}, do Orion. Posso te mostrar em 15 minutos como o Orion ajuda ${quem} a organizar o dia a dia? Qual o melhor horário para você?`,
    },
    {
      id: "demonstracao",
      assunto: `Próximos passos do Orion para ${lugar}`,
      rotulo: "Depois da demonstração",
      texto: `${oi} Obrigada pelo tempo na demonstração! Ficou alguma dúvida sobre o Orion? Se fizer sentido, posso montar um piloto para ${quem} e combinar os próximos passos.`,
    },
    {
      id: "piloto",
      assunto: `Seu piloto do Orion para ${lugar}`,
      rotulo: "Convite para o piloto",
      texto: `${oi} Preparei o piloto do Orion para ${quem}${n.plano_interesse ? ` (plano ${n.plano_interesse})` : ""}. Posso te enviar o acesso e agendar uma conversa de acompanhamento para esta semana?`,
    },
    {
      id: "proposta",
      assunto: `Proposta do Orion para ${lugar}`,
      rotulo: "Envio de proposta",
      texto: `${oi} Segue a proposta do Orion para ${quem}. Se preferir, falo com você por ligação para tirar qualquer dúvida. Fico no aguardo!`,
    },
    {
      id: "retorno",
      assunto: `Sobre o Orion para ${lugar}`,
      rotulo: "Retomar contato",
      texto: `${oi} Passando para saber como estão as coisas por aí. Ainda faz sentido conversarmos sobre o Orion para ${quem}?`,
    },
  ];
}

// Soma `dias` a uma data ISO (AAAA-MM-DD), sem depender do fuso do navegador.
export function somarDias(dia: string, dias: number): string {
  const [a, m, d] = dia.split("-").map(Number);
  const data = new Date(Date.UTC(a, m - 1, d + dias));
  return data.toISOString().slice(0, 10);
}

// Texto padrão do registro rápido ("Falei com o contato"), sem exigir que a pessoa escreva.
export function resumoRapido(tipo: string, contato: string | null): string {
  const com = contato ? ` com ${contato}` : "";
  switch (tipo) {
    case "ligacao":
      return `Liguei${com}.`;
    case "whatsapp":
      return `Conversei no WhatsApp${com}.`;
    case "email":
      return `Enviei e-mail${com}.`;
    case "reuniao":
      return `Reunião${com}.`;
    default:
      return `Contato${com}.`;
  }
}

export type SugestaoPasso = { texto: string; dias: number };

// Próximos passos sugeridos depois de falar com o contato, conforme a etapa do negócio.
export function sugerirProximosPassos(etapa: string, tipo: string): SugestaoPasso[] {
  const porEtapa: Record<string, SugestaoPasso[]> = {
    lead: [
      { texto: "Retomar o contato", dias: 2 },
      { texto: "Agendar uma demonstração", dias: 5 },
      { texto: "Enviar material do Orion", dias: 1 },
    ],
    contato: [
      { texto: "Agendar uma demonstração", dias: 3 },
      { texto: "Retomar o contato", dias: 2 },
      { texto: "Enviar material do Orion", dias: 1 },
    ],
    demonstracao: [
      { texto: "Enviar resumo da demonstração", dias: 1 },
      { texto: "Propor o piloto", dias: 3 },
      { texto: "Retomar o contato", dias: 7 },
    ],
    piloto: [
      { texto: "Acompanhar o uso do piloto", dias: 3 },
      { texto: "Coletar feedback do piloto", dias: 7 },
      { texto: "Propor a continuidade", dias: 14 },
    ],
    proposta: [
      { texto: "Cobrar retorno da proposta", dias: 3 },
      { texto: "Ligar para fechar", dias: 7 },
      { texto: "Revisar a proposta", dias: 2 },
    ],
  };
  const lista = porEtapa[etapa] ?? [{ texto: "Retomar o contato", dias: 7 }];
  return tipo === "reuniao" ? [{ texto: "Enviar resumo da reunião", dias: 1 }, ...lista] : lista;
}

export type ItemPiloto = {
  id: number;
  negocio_id: number;
  texto: string;
  feito: boolean;
  feito_por: string | null;
  feito_em: string | null;
};

export type PilotoResumo = Negocio & { dias_no_piloto: number; itens_total: number; itens_feitos: number };

export type Anexo = { id: number; nome: string; tipo: string; tamanho: number; autor: string; criado_em: string };

export function formatarTamanho(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
}

// Lead = negócio na etapa Lead, com os dados do contato (GET /comercial/leads).
export type Lead = {
  id: number;
  organizacao_id: number;
  titulo: string;
  responsavel: string;
  criado_em: string;
  nome: string;
  especialidade: string | null;
  telefone: string | null;
  email: string | null;
  instagram: string | null;
  cidade: string | null;
  origem: string | null;
  contato_id: number | null;
};

// Origens sugeridas no cadastro do lead (o campo aceita outro texto).
export const ORIGENS_LEAD = ["Instagram", "Indicação", "Evento", "Site", "Outro"] as const;

// Especializações comuns, para tocar em vez de digitar.
export const ESPECIALIDADES_LEAD = [
  "Nutrição esportiva", "Nutrição clínica", "Materno-infantil", "Emagrecimento", "Comportamental", "Funcional",
] as const;

const semAcento = (t: string) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

// Busca na lista de leads por nome, especialização, telefone ou e-mail (sem acento nem caixa).
export function filtrarLeads<T extends Pick<Lead, "nome" | "especialidade" | "telefone" | "email"> & Partial<Pick<Lead, "instagram" | "cidade">>>(
  leads: T[],
  busca: string,
): T[] {
  const q = semAcento(busca.trim()).replace(/^@/, "");
  if (!q) return leads;
  return leads.filter((l) =>
    [l.nome, l.especialidade, l.telefone, l.email, l.instagram, l.cidade].some((t) => t && semAcento(t).includes(q)),
  );
}

// Link do WhatsApp (wa.me) a partir do telefone digitado; null se faltar DDD.
export function linkWhatsApp(telefone: string | null | undefined): string | null {
  const d = (telefone ?? "").replace(/\D/g, "");
  if (d.length < 10) return null;
  return `https://wa.me/${d.length <= 11 ? `55${d}` : d}`;
}

// Link do perfil do Instagram a partir do usuário guardado (sem @).
export function linkInstagram(usuario: string | null | undefined): string | null {
  return usuario ? `https://instagram.com/${usuario}` : null;
}

// Percentual da análise de leads; null com menos de 5 leads (poucos casos enganam).
export function taxaLeads(parte: number, total: number): string | null {
  if (total < 5) return null;
  const valor = Math.round((parte / total) * 1000) / 10;
  return `${String(valor).replace(".", ",")}%`;
}

export type AnaliseLeads = {
  por_origem: { origem: string; total: number; avancaram: number; pilotos: number; ganhos: number }[];
  por_semana: { semana: string; total: number }[];
  sem_contato: { id: number; nome: string; telefone: string | null; responsavel: string; dias: number }[];
};

// Telefone brasileiro: só números, no máximo 11 dígitos (DDD + número), formatado enquanto digita.
// "+55" colado é descartado. Ex.: "31999990000" -> "(31) 99999-0000".
export function mascaraTelefone(texto: string): string {
  let d = texto.replace(/\D/g, "");
  if (d.length > 11 && d.startsWith("55")) d = d.slice(2);
  d = d.slice(0, 11);
  if (!d) return "";
  if (d.length <= 2) return `(${d}`;
  if (d.length <= 6) return `(${d.slice(0, 2)}) ${d.slice(2)}`;
  if (d.length <= 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
}

export type ErrosLead = Partial<Record<"nome" | "telefone" | "email" | "especialidade" | "cidade", string>>;

// DDDs que existem no Brasil.
export const DDDS = new Set([
  11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 24, 27, 28, 31, 32, 33, 34, 35, 37, 38, 41, 42, 43, 44, 45, 46,
  47, 48, 49, 51, 53, 54, 55, 61, 62, 63, 64, 65, 66, 67, 68, 69, 71, 73, 74, 75, 77, 79, 81, 82, 83, 84, 85,
  86, 87, 88, 89, 91, 92, 93, 94, 95, 96, 97, 98, 99,
]);

// Erro do telefone brasileiro (já sem máscara) ou undefined se estiver certo ou vazio.
export function erroTelefone(telefone: string): string | undefined {
  const d = telefone.replace(/\D/g, "");
  if (!d) return undefined;
  if (d.length !== 10 && d.length !== 11) return "Telefone com DDD: (31) 99999-9999.";
  if (!DDDS.has(Number(d.slice(0, 2)))) return "DDD inválido.";
  if (d.length === 11 && d[2] !== "9") return "Celular começa com 9 depois do DDD.";
  if (d.length === 10 && !"2345".includes(d[2])) return "Telefone fixo começa com 2, 3, 4 ou 5 depois do DDD.";
  return undefined;
}

const EMAIL_VALIDO = /^[^@\s]+@[^@\s]+\.[a-z]{2,}$/i;

// Erros do formulário de lead, por campo (o servidor valida de novo).
export function validarLead(campos: {
  nome: string;
  telefone: string;
  email: string;
  especialidade?: string;
  cidade?: string;
}): ErrosLead {
  const erros: ErrosLead = {};
  if (!campos.nome.trim()) erros.nome = "Informe o nome.";
  const tel = erroTelefone(campos.telefone);
  if (tel) erros.telefone = tel;
  const email = campos.email.trim();
  if (email && !EMAIL_VALIDO.test(email)) erros.email = "E-mail inválido.";
  for (const campo of ["especialidade", "cidade"] as const) {
    const valor = (campos[campo] ?? "").trim();
    if (valor && !/\p{L}/u.test(valor)) erros[campo] = "Use letras.";
  }
  return erros;
}

// Provedores de e-mail mais usados no Brasil, na ordem em que aparecem para completar.
export const PROVEDORES_EMAIL = ["gmail.com", "hotmail.com", "outlook.com", "yahoo.com.br", "yahoo.com", "icloud.com", "live.com", "bol.com.br", "uol.com.br"];

// Depois do @, oferece os provedores que começam com o que já foi digitado.
export function completarEmail(email: string): string[] {
  const arroba = email.indexOf("@");
  if (arroba < 1) return [];
  const usuario = email.slice(0, arroba);
  const dominio = email.slice(arroba + 1).toLowerCase();
  if (PROVEDORES_EMAIL.includes(dominio)) return [];
  return PROVEDORES_EMAIL.filter((p) => p.startsWith(dominio)).map((p) => `${usuario}@${p}`);
}

function distancia(a: string, b: string): number {
  const linha = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) {
    let anterior = linha[0];
    linha[0] = i;
    for (let j = 1; j <= b.length; j++) {
      const guardado = linha[j];
      linha[j] = Math.min(linha[j] + 1, linha[j - 1] + 1, anterior + (a[i - 1] === b[j - 1] ? 0 : 1));
      anterior = guardado;
    }
  }
  return linha[b.length];
}

// "ana@gmail.con" -> "ana@gmail.com": corrige domínio parecido (até 2 letras de diferença) com um provedor comum.
export function sugerirEmail(email: string): string | null {
  const arroba = email.indexOf("@");
  if (arroba < 1) return null;
  const dominio = email.slice(arroba + 1).toLowerCase();
  if (!dominio.includes(".") || PROVEDORES_EMAIL.includes(dominio)) return null;
  let melhor: { p: string; d: number } | null = null;
  for (const p of PROVEDORES_EMAIL) {
    const d = distancia(dominio, p);
    if (d <= 2 && (!melhor || d < melhor.d)) melhor = { p, d };
  }
  return melhor ? `${email.slice(0, arroba)}@${melhor.p}` : null;
}
