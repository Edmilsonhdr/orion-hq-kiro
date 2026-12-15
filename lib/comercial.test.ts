import { test } from "node:test";
import assert from "node:assert/strict";
import type { Negocio } from "./comercial";
import {
  ETAPAS,
  ETAPAS_ABERTAS,
  formatarDia,
  formatarReais,
  hojeISO,
  modelosDeMensagem,
  numeroOuNulo,
  resumoPorEtapa,
  porcentagem,
  situacaoPasso,
  somarDias,
  resumoRapido,
  sugerirProximosPassos,
  formatarTamanho,
  filtrarLeads,
  linkWhatsApp,
  linkInstagram,
  taxaLeads,
  mascaraTelefone,
  validarLead,
  completarEmail,
  sugerirEmail,
} from "./comercial.ts";

test("etapas na ordem do funil, com cinco abertas", () => {
  assert.deepEqual([...ETAPAS_ABERTAS], ["lead", "contato", "demonstracao", "piloto", "proposta"]);
  assert.equal(ETAPAS.at(-1), "perdido");
});

test("formata reais e dias sem depender do fuso", () => {
  assert.match(formatarReais(1490.5).replace(/\s/g, " "), /^R\$ 1\.490,50$/);
  assert.equal(formatarReais(null), "—");
  assert.equal(formatarDia("2026-11-05"), "05/11/2026");
  assert.equal(formatarDia("2026-11-05T02:00:00+00:00"), "05/11/2026");
  assert.equal(formatarDia(null), "—");
});

test("hojeISO usa o fuso de São Paulo", () => {
  // 02:00 UTC de 06/11 ainda é 05/11 em São Paulo (UTC-3).
  assert.equal(hojeISO(new Date("2026-11-06T02:00:00Z")), "2026-11-05");
});

test("situação do próximo passo", () => {
  assert.equal(situacaoPasso("2026-11-04", "2026-11-05"), "vencido");
  assert.equal(situacaoPasso("2026-11-05", "2026-11-05"), "hoje");
  assert.equal(situacaoPasso("2026-11-06", "2026-11-05"), "ok");
  assert.equal(situacaoPasso(null, "2026-11-05"), "sem");
});

test("porcentagem e números do formulário", () => {
  assert.equal(porcentagem(0.5), "50%");
  assert.equal(porcentagem(null), "—");
  assert.equal(numeroOuNulo(" 12,5 "), 12.5);
  assert.equal(numeroOuNulo(""), null);
  assert.ok(Number.isNaN(numeroOuNulo("abc")));
});

test("resumoPorEtapa soma só etapas em aberto", () => {
  const base = { valor_mensal: null } as Negocio;
  const linhas = resumoPorEtapa([
    { ...base, etapa: "lead", valor_mensal: 100 },
    { ...base, etapa: "lead", valor_mensal: 50 },
    { ...base, etapa: "ganho", valor_mensal: 999 },
  ]);
  assert.equal(linhas.find((l) => l.etapa === "lead")?.quantidade, 2);
  assert.equal(linhas.find((l) => l.etapa === "lead")?.valor, 150);
  assert.equal(linhas.some((l) => l.etapa === "ganho"), false);
});

test("modelosDeMensagem usa o primeiro nome e não inclui preço", () => {
  const ms = modelosDeMensagem({ organizacao_nome: "Clínica Sol", organizacao_tipo: "clinica", plano_interesse: null }, "Ana Souza", "Jullyana");
  assert.equal(ms.length, 5);
  assert.match(ms[0].texto, /Olá, Ana!/);
  assert.ok(ms.every((m) => !/R\$/.test(m.texto)));
  assert.equal(ms[0].assunto, "Conheça o Orion para Clínica Sol");
  const auto = modelosDeMensagem({ organizacao_nome: "Dr. Leo", organizacao_tipo: "autonomo", plano_interesse: null }, null, "Jullyana");
  assert.match(auto[0].texto, /o seu trabalho/);
});

test("somarDias atravessa mês e ano", () => {
  assert.equal(somarDias("2026-10-29", 3), "2026-11-01");
  assert.equal(somarDias("2026-12-30", 3), "2027-01-02");
  assert.equal(somarDias("2026-03-01", -1), "2026-02-28");
});

test("resumoRapido e sugestões de próximo passo", () => {
  assert.equal(resumoRapido("ligacao", "Ana"), "Liguei com Ana.");
  assert.equal(resumoRapido("whatsapp", null), "Conversei no WhatsApp.");
  assert.equal(sugerirProximosPassos("piloto", "ligacao")[0].texto, "Acompanhar o uso do piloto");
  assert.equal(sugerirProximosPassos("proposta", "reuniao")[0].texto, "Enviar resumo da reunião");
  assert.equal(sugerirProximosPassos("ganho", "nota")[0].texto, "Retomar o contato");
});

test("formatarTamanho", () => {
  assert.equal(formatarTamanho(512), "512 B");
  assert.equal(formatarTamanho(2048), "2 KB");
  assert.equal(formatarTamanho(3 * 1024 * 1024 + 512 * 1024), "3,5 MB");
});

test("filtrarLeads busca por nome, especialização, telefone e e-mail, sem acento nem caixa", () => {
  const base = { organizacao_id: 1, titulo: "", responsavel: "dimi", criado_em: "2026-12-15T10:00:00Z" };
  const leads = [
    { ...base, id: 1, nome: "Ana Souza", especialidade: "Nutrição esportiva", telefone: "(31) 99999-0000", email: "ana@x.com" },
    { ...base, id: 2, nome: "Bia Lima", especialidade: null, telefone: null, email: "bia@clinica.com" },
  ];
  assert.deepEqual(filtrarLeads(leads, "").map((l) => l.id), [1, 2]);
  assert.deepEqual(filtrarLeads(leads, "  ").map((l) => l.id), [1, 2]);
  assert.deepEqual(filtrarLeads(leads, "NUTRICAO").map((l) => l.id), [1]);
  assert.deepEqual(filtrarLeads(leads, "lima").map((l) => l.id), [2]);
  assert.deepEqual(filtrarLeads(leads, "99999").map((l) => l.id), [1]);
  assert.deepEqual(filtrarLeads(leads, "clinica.com").map((l) => l.id), [2]);
  assert.deepEqual(filtrarLeads(leads, "zzz"), []);
});

test("linkWhatsApp monta o wa.me com 55 e recusa número incompleto", () => {
  assert.equal(linkWhatsApp("(31) 99999-0000"), "https://wa.me/5531999990000");
  assert.equal(linkWhatsApp("+55 31 99999-0000"), "https://wa.me/5531999990000");
  assert.equal(linkWhatsApp("(31) 3333-4444"), "https://wa.me/553133334444");
  assert.equal(linkWhatsApp("9999-0000"), null);
  assert.equal(linkWhatsApp(null), null);
});

test("linkInstagram leva ao perfil", () => {
  assert.equal(linkInstagram("ana.nutri"), "https://instagram.com/ana.nutri");
  assert.equal(linkInstagram(null), null);
  assert.equal(linkInstagram(""), null);
});

test("filtrarLeads também busca por Instagram e cidade", () => {
  const base = { nome: "Ana", especialidade: null, telefone: null, email: null };
  const leads = [
    { ...base, id: 1, instagram: "ana.nutri", cidade: "Belo Horizonte" },
    { ...base, id: 2, instagram: null, cidade: "Contagem" },
  ];
  assert.deepEqual(filtrarLeads(leads, "@ana.nutri").map((l) => l.id), [1]);
  assert.deepEqual(filtrarLeads(leads, "contagem").map((l) => l.id), [2]);
});

test("taxaLeads só mostra percentual com 5 leads ou mais, com vírgula e sem casas quando inteiro", () => {
  assert.equal(taxaLeads(2, 3), null);
  assert.equal(taxaLeads(0, 0), null);
  assert.equal(taxaLeads(1, 5), "20%");
  assert.equal(taxaLeads(1, 6), "16,7%");
  assert.equal(taxaLeads(0, 8), "0%");
});

test("mascaraTelefone aceita só números e formata enquanto digita", () => {
  assert.equal(mascaraTelefone(""), "");
  assert.equal(mascaraTelefone("abc"), "");
  assert.equal(mascaraTelefone("3"), "(3");
  assert.equal(mascaraTelefone("31"), "(31");
  assert.equal(mascaraTelefone("319"), "(31) 9");
  assert.equal(mascaraTelefone("319999"), "(31) 9999");
  assert.equal(mascaraTelefone("3133334444"), "(31) 3333-4444");
  assert.equal(mascaraTelefone("31999990000"), "(31) 99999-0000");
  assert.equal(mascaraTelefone("31a9b9999c0000"), "(31) 99999-0000");
  assert.equal(mascaraTelefone("319999900001234"), "(31) 99999-0000");
  assert.equal(mascaraTelefone("+55 (31) 99999-0000"), "(31) 99999-0000");
});

test("validarLead aponta o erro de cada campo", () => {
  assert.deepEqual(validarLead({ nome: "Ana", telefone: "(31) 99999-0000", email: "ana@x.com" }), {});
  assert.deepEqual(validarLead({ nome: "Ana", telefone: "", email: "" }), {});
  assert.equal(validarLead({ nome: "  ", telefone: "", email: "" }).nome, "Informe o nome.");
  assert.equal(validarLead({ nome: "Ana", telefone: "(31) 9999", email: "" }).telefone, "Telefone com DDD: (31) 99999-9999.");
  assert.equal(validarLead({ nome: "Ana", telefone: "", email: "ana@" }).email, "E-mail inválido.");
});

test("completarEmail oferece os provedores comuns depois do @", () => {
  assert.deepEqual(completarEmail("ana"), []);
  assert.deepEqual(completarEmail("ana@").slice(0, 3), ["ana@gmail.com", "ana@hotmail.com", "ana@outlook.com"]);
  assert.deepEqual(completarEmail("ana@h"), ["ana@hotmail.com"]);
  assert.deepEqual(completarEmail("ana@yahoo"), ["ana@yahoo.com.br", "ana@yahoo.com"]);
  assert.deepEqual(completarEmail("ana@gmail.com"), []);
  assert.deepEqual(completarEmail("ana@clinicavida"), []);
});

test("sugerirEmail corrige erros de digitação nos provedores comuns", () => {
  assert.equal(sugerirEmail("ana@gmail.con"), "ana@gmail.com");
  assert.equal(sugerirEmail("ana@gmial.com"), "ana@gmail.com");
  assert.equal(sugerirEmail("ana@hotmal.com"), "ana@hotmail.com");
  assert.equal(sugerirEmail("ana@outlok.com"), "ana@outlook.com");
  assert.equal(sugerirEmail("ana@gmail.com"), null);
  assert.equal(sugerirEmail("ana@clinicavida.com.br"), null);
  assert.equal(sugerirEmail("ana"), null);
});

test("validarLead confere DDD, celular com 9 e texto com letras", () => {
  const base = { nome: "Ana", telefone: "", email: "" };
  assert.equal(validarLead({ ...base, telefone: "(20) 99999-0000" }).telefone, "DDD inválido.");
  assert.equal(validarLead({ ...base, telefone: "(31) 89999-0000" }).telefone, "Celular começa com 9 depois do DDD.");
  assert.equal(validarLead({ ...base, telefone: "(31) 9999-0000" }).telefone, "Telefone fixo começa com 2, 3, 4 ou 5 depois do DDD.");
  assert.deepEqual(validarLead({ ...base, telefone: "(55) 5555-5555" }), {});
  assert.deepEqual(validarLead({ ...base, telefone: "(11) 98765-4321" }), {});
  assert.equal(validarLead({ ...base, email: "554545454545454" }).email, "E-mail inválido.");
  assert.equal(validarLead({ ...base, especialidade: "111" }).especialidade, "Use letras.");
  assert.equal(validarLead({ ...base, cidade: "5544" }).cidade, "Use letras.");
  assert.deepEqual(validarLead({ ...base, especialidade: "Nutrição esportiva", cidade: "Belo Horizonte" }), {});
});
