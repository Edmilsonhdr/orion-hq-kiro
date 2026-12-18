"""Comercial: CRM leve para vender o Orion a clínicas, empresas e autônomos (spec `.kiro/specs/comercial`).

Organizações, contatos, negócios (funil) e interações. SÓ dados comerciais: nunca dados de saúde de
pessoas. Validação por `ValueError` (rotas → 422); nome repetido levanta `ConflitoError` (→ 409).
Convenções (tech.md): reuso dos helpers de `db.py`, conexão curta, domínio em português.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

import psycopg

from . import config, db, texto

NOME_MAX = 200
TEXTO_MAX = 500
OBSERVACOES_MAX = 5_000
RESUMO_MAX = 5_000

TIPOS_ORG = ("clinica", "autonomo", "empresa", "outro")
AREAS = ("nutricao", "educacao_fisica", "ambas", "outra")
PLANOS = ("essencial", "completo")
ETAPAS = ("lead", "contato", "demonstracao", "piloto", "proposta", "ganho", "perdido")
ETAPAS_ABERTAS = ETAPAS[:5]
ETAPAS_FECHADAS = ("ganho", "perdido")
ROTULO_ETAPA = {
    "lead": "Lead", "contato": "Contato", "demonstracao": "Demonstração", "piloto": "Piloto",
    "proposta": "Proposta", "ganho": "Ganho", "perdido": "Perdido",
}
TIPOS_INTERACAO = ("ligacao", "reuniao", "email", "whatsapp", "nota")
TIPO_ETAPA = "etapa"  # reservado ao sistema
TIPO_ALTERACAO = "alteracao"  # reservado ao sistema: quem mudou o quê (histórico do negócio)
TIPOS_SISTEMA = (TIPO_ETAPA, TIPO_ALTERACAO)

DIAS_PARADO = 7
DIAS_FECHADOS = 30
DIAS_CONVERSAO = 90

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_COL_NEGOCIO = """
  n.id, n.organizacao_id, o.nome as organizacao_nome, o.tipo as organizacao_tipo, o.cidade as organizacao_cidade,
  n.titulo, n.etapa,
  n.valor_mensal, n.pacientes_ativos, n.plano_interesse, n.usa_hoje, n.origem, n.responsavel,
  n.proximo_passo, n.proximo_passo_em, n.etapa_desde, n.fechado_em, n.motivo_perda,
  n.criado_em, n.atualizado_em
"""


class ConflitoError(Exception):
    """Operação que conflita com o estado atual (ex.: nome de organização repetido)."""


class ContatoRepetidoError(ConflitoError):
    """Já existe um contato com o mesmo telefone ou e-mail."""


# --- validação ---


def _texto(valor: Any, rotulo: str, maximo: int, obrigatorio: bool = False) -> Optional[str]:
    valor = (valor or "").strip() if isinstance(valor, str) or valor is None else str(valor).strip()
    if not valor:
        if obrigatorio:
            raise ValueError(f"{rotulo} é obrigatório.")
        return None
    if len(valor) > maximo:
        raise ValueError(f"{rotulo} passa de {maximo} caracteres.")
    return valor


def _opcao(valor: Any, rotulo: str, opcoes: tuple[str, ...], obrigatorio: bool = False) -> Optional[str]:
    if valor in (None, ""):
        if obrigatorio:
            raise ValueError(f"{rotulo} é obrigatório.")
        return None
    if valor not in opcoes:
        raise ValueError(f"{rotulo} inválido. Use: {', '.join(opcoes)}.")
    return valor


def _numero(valor: Any, rotulo: str, inteiro: bool = False) -> Optional[Any]:
    if valor in (None, ""):
        return None
    try:
        numero = int(valor) if inteiro else Decimal(str(valor))
        if inteiro and (isinstance(valor, float) and valor != numero):
            raise ValueError
    except (ValueError, ArithmeticError):
        raise ValueError(f"{rotulo} precisa ser um número.") from None
    if numero < 0 or (not inteiro and not numero.is_finite()):
        raise ValueError(f"{rotulo} não pode ser negativo.")
    return numero


def _data(valor: Any, rotulo: str) -> Optional[date]:
    if valor in (None, ""):
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        raise ValueError(f"{rotulo} inválida. Use o formato AAAA-MM-DD.") from None


def _email(valor: Any) -> Optional[str]:
    valor = _texto(valor, "E-mail", NOME_MAX)
    if valor and not _EMAIL.match(valor):
        raise ValueError("E-mail inválido.")
    return valor


def _numerico_para_float(linha: Optional[dict]) -> Optional[dict]:
    if linha is None:
        return None
    if isinstance(linha.get("valor_mensal"), Decimal):
        linha["valor_mensal"] = float(linha["valor_mensal"])
    return linha


# --- organizações ---


def validar_organizacao(campos: dict[str, Any]) -> dict[str, Any]:
    """Valida só as chaves presentes em `campos`; o nome é sempre obrigatório quando informado."""
    saida: dict[str, Any] = {}
    if "nome" in campos:
        saida["nome"] = _texto(campos["nome"], "Nome", NOME_MAX, obrigatorio=True)
    if "tipo" in campos:
        saida["tipo"] = _opcao(campos["tipo"], "Tipo", TIPOS_ORG, obrigatorio=True)
    if "area" in campos:
        saida["area"] = _opcao(campos["area"], "Área", AREAS)
    for chave, rotulo, maximo in (
        ("cidade", "Cidade", 100),
        ("site", "Site", TEXTO_MAX),
        ("observacoes", "Observações", OBSERVACOES_MAX),
    ):
        if chave in campos:
            saida[chave] = _texto(campos[chave], rotulo, maximo)
    return saida


def _gravar_organizacao(sql: str, params: tuple) -> dict:
    try:
        linha = db.um(sql, params)
    except psycopg.errors.UniqueViolation:
        raise ConflitoError("Já existe uma organização com esse nome.") from None
    assert linha is not None
    return linha


def criar_organizacao(campos: dict[str, Any]) -> dict:
    dados = validar_organizacao({"tipo": "clinica", **campos})
    if "nome" not in dados:
        raise ValueError("Nome é obrigatório.")
    return _gravar_organizacao(
        """
        insert into organizacoes (nome, tipo, area, cidade, site, observacoes)
        values (%s, %s, %s, %s, %s, %s) returning *
        """,
        (
            dados["nome"], dados["tipo"], dados.get("area"), dados.get("cidade"),
            dados.get("site"), dados.get("observacoes"),
        ),
    )


def editar_organizacao(organizacao_id: int, campos: dict[str, Any]) -> Optional[dict]:
    dados = validar_organizacao(campos)
    if not dados:
        return obter_organizacao(organizacao_id)
    sets = ", ".join(f"{c} = %s" for c in dados)
    linha = None
    try:
        linha = db.um(
            f"update organizacoes set {sets}, atualizado_em = now() where id = %s returning *",
            (*dados.values(), organizacao_id),
        )
    except psycopg.errors.UniqueViolation:
        raise ConflitoError("Já existe uma organização com esse nome.") from None
    return linha


def obter_organizacao(organizacao_id: int) -> Optional[dict]:
    org = db.um("select * from organizacoes where id = %s", (organizacao_id,))
    if org is None:
        return None
    org["contatos"] = contatos_da(organizacao_id)
    org["negocios"] = listar_negocios(organizacao_id=organizacao_id, todos=True)
    return org


def listar_organizacoes(arquivadas: bool = False, busca: Optional[str] = None) -> list[dict]:
    linhas = db.consultar(
        """
        select o.*,
          (select count(*) from negocios n
            where n.organizacao_id = o.id and n.etapa = any(%s)) as negocios_abertos,
          (select count(*) from contatos c where c.organizacao_id = o.id) as total_contatos
        from organizacoes o
        where o.arquivada = %s
        order by lower(o.nome)
        """,
        (list(ETAPAS_ABERTAS), arquivadas),
    )
    if busca and busca.strip():
        termos = [t for t in texto.radicais(busca) if len(t) > 1]
        linhas = [
            l for l in linhas
            if all(
                texto.casa(t, set(texto.radicais(f"{l['nome']} {l['cidade'] or ''}")))
                for t in termos
            )
        ]
    return linhas


def arquivar_organizacao(organizacao_id: int, arquivada: bool = True) -> Optional[dict]:
    try:
        return db.um(
            "update organizacoes set arquivada = %s, atualizado_em = now() where id = %s returning *",
            (arquivada, organizacao_id),
        )
    except psycopg.errors.UniqueViolation:
        raise ConflitoError(
            "Já existe uma organização ativa com esse nome; renomeie uma delas antes."
        ) from None


def obter_ou_criar_organizacao(nome: str, tipo: str = "clinica") -> dict:
    """Organização ativa com esse nome (sem diferenciar caixa) ou uma nova."""
    nome_ok = _texto(nome, "Nome da organização", NOME_MAX, obrigatorio=True)
    existente = db.um(
        "select * from organizacoes where lower(nome) = lower(%s) and not arquivada", (nome_ok,)
    )
    return existente or criar_organizacao({"nome": nome_ok, "tipo": tipo})


# --- contatos ---


def _validar_contato(campos: dict[str, Any], completo: bool) -> dict[str, Any]:
    saida: dict[str, Any] = {}
    if completo or "nome" in campos:
        saida["nome"] = _texto(campos.get("nome"), "Nome", NOME_MAX, obrigatorio=True)
    if "cargo" in campos:
        saida["cargo"] = _texto(campos["cargo"], "Cargo", 100)
    if "especialidade" in campos:
        saida["especialidade"] = _texto(campos["especialidade"], "Especialização", 100)
    if "email" in campos:
        saida["email"] = _email(campos["email"])
    if "telefone" in campos:
        saida["telefone"] = _texto(campos["telefone"], "Telefone", 40)
    return saida


def contatos_da(organizacao_id: int) -> list[dict]:
    return db.consultar(
        "select * from contatos where organizacao_id = %s order by id", (organizacao_id,)
    )


def criar_contato(organizacao_id: int, campos: dict[str, Any]) -> Optional[dict]:
    """Cria o contato; `None` se a organização não existe."""
    dados = _validar_contato(campos, completo=True)
    if db.um("select 1 as ok from organizacoes where id = %s", (organizacao_id,)) is None:
        return None
    return db.um(
        """
        insert into contatos (organizacao_id, nome, cargo, especialidade, email, telefone)
        values (%s, %s, %s, %s, %s, %s) returning *
        """,
        (organizacao_id, dados["nome"], dados.get("cargo"), dados.get("especialidade"),
         dados.get("email"), dados.get("telefone")),
    )


def editar_contato(contato_id: int, campos: dict[str, Any]) -> Optional[dict]:
    dados = _validar_contato(campos, completo=False)
    if not dados:
        return db.um("select * from contatos where id = %s", (contato_id,))
    sets = ", ".join(f"{c} = %s" for c in dados)
    return db.um(
        f"update contatos set {sets} where id = %s returning *", (*dados.values(), contato_id)
    )


def excluir_contato(contato_id: int) -> bool:
    return db.executar("delete from contatos where id = %s", (contato_id,)) > 0


# --- leads ---

_INSTAGRAM = re.compile(r"^(?:https?://)?(?:www\.)?instagram\.com/", re.IGNORECASE)


def _instagram(valor: Any) -> Optional[str]:
    """Guarda só o usuário: tira @, link do instagram.com, barra e parâmetros."""
    texto_ok = _texto(valor, "Instagram", 100)
    if not texto_ok:
        return None
    usuario = _INSTAGRAM.sub("", texto_ok).split("?")[0].strip("/").lstrip("@").strip()
    return usuario or None


def _final_telefone(telefone: Optional[str]) -> Optional[str]:
    """Últimos 10 dígitos (DDD + número), para achar o mesmo telefone com ou sem +55 e máscara."""
    digitos = re.sub(r"\D", "", telefone or "")
    return digitos[-10:] if len(digitos) >= 10 else None


_DDDS = frozenset((
    11, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 24, 27, 28, 31, 32, 33, 34, 35, 37, 38, 41, 42, 43, 44, 45, 46,
    47, 48, 49, 51, 53, 54, 55, 61, 62, 63, 64, 65, 66, 67, 68, 69, 71, 73, 74, 75, 77, 79, 81, 82, 83, 84, 85,
    86, 87, 88, 89, 91, 92, 93, 94, 95, 96, 97, 98, 99,
))
_EMAIL_LEAD = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)


def _com_letras(valor: Optional[str], rotulo: str) -> Optional[str]:
    if valor and not re.search(r"[^\W\d_]", valor):
        raise ValueError(f"{rotulo}: use letras.")
    return valor


def _telefone_lead(valor: Any) -> Optional[str]:
    """Telefone brasileiro com DDD, guardado como (31) 99999-0000; aceita +55 e qualquer máscara."""
    texto_ok = _texto(valor, "Telefone", 40)
    if not texto_ok:
        return None
    if re.search(r"[^\d\s()+\-.]", texto_ok):
        raise ValueError("Telefone inválido: use só números, com DDD. Ex.: (31) 99999-9999.")
    d = re.sub(r"\D", "", texto_ok)
    if len(d) > 11 and d.startswith("55"):
        d = d[2:]
    if len(d) not in (10, 11):
        raise ValueError("Telefone inválido: use só números, com DDD. Ex.: (31) 99999-9999.")
    if int(d[:2]) not in _DDDS:
        raise ValueError("DDD inválido.")
    if len(d) == 11:
        if d[2] != "9":
            raise ValueError("Celular começa com 9 depois do DDD.")
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    if d[2] not in "2345":
        raise ValueError("Telefone fixo começa com 2, 3, 4 ou 5 depois do DDD.")
    return f"({d[:2]}) {d[2:6]}-{d[6:]}"


def _validar_lead(campos: dict[str, Any], parcial: bool = False) -> dict[str, Any]:
    """Valida os campos do lead. Com `parcial`, só as chaves enviadas (as outras ficam como estão)."""
    def tem(chave: str) -> bool:
        return not parcial or chave in campos

    dados: dict[str, Any] = {}
    if tem("nome"):
        dados["nome"] = _texto(campos.get("nome"), "Nome", NOME_MAX, obrigatorio=True)
    if tem("especialidade"):
        dados["especialidade"] = _com_letras(
            _texto(campos.get("especialidade"), "Especialização", 100), "Especialização"
        )
    if tem("telefone"):
        dados["telefone"] = _telefone_lead(campos.get("telefone"))
    if tem("email"):
        email = _email(campos.get("email"))
        if email and not _EMAIL_LEAD.match(email):
            raise ValueError("E-mail inválido.")
        dados["email"] = email
    if tem("instagram"):
        dados["instagram"] = _instagram(campos.get("instagram"))
    if tem("cidade"):
        dados["cidade"] = _com_letras(_texto(campos.get("cidade"), "Cidade", 100), "Cidade")
    if tem("origem"):
        dados["origem"] = _texto(campos.get("origem"), "Origem", TEXTO_MAX)
    return dados


def _lead_repetido(cur: Any, dados: dict[str, Any], fora_org: Optional[int] = None) -> None:
    """Conflito se outro contato já tem o mesmo telefone ou e-mail (de outra organização)."""
    final = _final_telefone(dados.get("telefone"))
    email = (dados.get("email") or "").lower() or None
    if not final and not email:
        return
    cur.execute(
        """
        select c.nome from contatos c
        where c.organizacao_id <> coalesce(%s, -1)
          and ((%s::text is not null and right(regexp_replace(coalesce(c.telefone, ''), '\\D', '', 'g'), 10) = %s)
               or (%s::text is not null and lower(c.email) = %s))
        order by c.id limit 1
        """,
        (fora_org, final, final, email, email),
    )
    existente = cur.fetchone()
    if existente:
        raise ContatoRepetidoError(
            f"Já existe um lead com esse telefone ou e-mail: {existente['nome']}."
        )


def criar_lead(campos: dict[str, Any], autor: str) -> Optional[dict]:
    """Cadastra um lead num passo só: organização autônoma + contato + negócio em Lead.

    Tudo na mesma transação: se algo falha (dado inválido, nome, telefone ou e-mail repetido),
    nada fica gravado.
    """
    dados = _validar_lead(campos)
    with db.conexao() as conn:
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    _lead_repetido(cur, dados)
                    cur.execute(
                        "insert into organizacoes (nome, tipo, cidade) values (%s, 'autonomo', %s) returning id",
                        (dados["nome"], dados["cidade"]),
                    )
                    org_id = cur.fetchone()["id"]
                    cur.execute(
                        """
                        insert into contatos (organizacao_id, nome, especialidade, email, telefone, instagram)
                        values (%s, %s, %s, %s, %s, %s)
                        """,
                        (org_id, dados["nome"], dados.get("especialidade"), dados.get("email"),
                         dados.get("telefone"), dados["instagram"]),
                    )
                    cur.execute(
                        """
                        insert into negocios (organizacao_id, titulo, etapa, responsavel, origem)
                        values (%s, %s, 'lead', %s, %s) returning id
                        """,
                        (org_id, dados["nome"], autor, dados["origem"]),
                    )
                    negocio_id = cur.fetchone()["id"]
                    cur.execute(
                        "insert into interacoes (negocio_id, tipo, resumo, autor) values (%s, %s, %s, %s)",
                        (negocio_id, TIPO_ALTERACAO, "Lead cadastrado", autor),
                    )
        except psycopg.errors.UniqueViolation:
            raise ConflitoError("Já existe um lead ou organização com esse nome.") from None
    return obter_negocio(negocio_id)


# --- lead do formulário da landing ---

PROFISSOES_SITE = ("Nutricionista", "Educador físico", "Clínica", "Outro")
ORIGEM_SITE = "Landing"
RESPONSAVEL_SITE = "site"


def criar_lead_site(campos: dict[str, Any]) -> str:
    """Lead deixado no formulário da landing: nome, e-mail, profissão e WhatsApp opcional.

    Devolve "criado" ou "repetido". E-mail ou telefone já cadastrado não duplica o lead;
    nome igual com outro e-mail vira lead novo, com o e-mail no nome para diferenciar.
    """
    if not (campos.get("email") or "").strip():
        raise ValueError("Informe o e-mail.")
    profissao = (campos.get("profissao") or "").strip()
    if profissao not in PROFISSOES_SITE:
        raise ValueError("Escolha a profissão.")
    dados = _validar_lead({
        "nome": campos.get("nome"), "email": campos.get("email"), "telefone": campos.get("telefone"),
        "especialidade": profissao, "origem": ORIGEM_SITE,
    })
    try:
        criar_lead(dados, RESPONSAVEL_SITE)
    except ContatoRepetidoError:
        return "repetido"
    except ConflitoError:
        try:
            criar_lead({**dados, "nome": f"{dados['nome']} ({dados['email']})"}, RESPONSAVEL_SITE)
        except ConflitoError:
            return "repetido"
    return "criado"


def editar_lead(negocio_id: int, campos: dict[str, Any], por: str) -> Optional[dict]:
    """Edita os dados do lead depois do cadastro. `None` se o negócio não existe.

    Só muda o que veio em `campos` (chave com None apaga o valor). O nome muda o primeiro contato;
    a organização e o título do negócio só acompanham quando tinham o mesmo nome da pessoa
    (lead cadastrado pelo "Novo lead"), para não renomear uma clínica.
    """
    dados = _validar_lead(campos, parcial=True)
    with db.conexao() as conn:
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        select n.organizacao_id, n.titulo, o.nome as org_nome
                        from negocios n join organizacoes o on o.id = n.organizacao_id
                        where n.id = %s for update of n
                        """,
                        (negocio_id,),
                    )
                    atual = cur.fetchone()
                    if atual is None:
                        return None
                    org_id = atual["organizacao_id"]
                    cur.execute(
                        "select id, nome from contatos where organizacao_id = %s order by id limit 1", (org_id,)
                    )
                    contato = cur.fetchone()
                    nome_antigo = (contato["nome"] if contato else atual["org_nome"]).strip().lower()
                    _lead_repetido(
                        cur, {"telefone": dados.get("telefone"), "email": dados.get("email")}, fora_org=org_id
                    )

                    campos_contato = {
                        k: dados[k] for k in ("nome", "especialidade", "email", "telefone", "instagram") if k in dados
                    }
                    if contato and campos_contato:
                        sets = ", ".join(f"{k} = %s" for k in campos_contato)
                        cur.execute(
                            f"update contatos set {sets} where id = %s", (*campos_contato.values(), contato["id"])
                        )
                    elif not contato:
                        campos_contato.setdefault("nome", atual["org_nome"])
                        colunas = ", ".join(campos_contato)
                        marcas = ", ".join(["%s"] * len(campos_contato))
                        cur.execute(
                            f"insert into contatos (organizacao_id, {colunas}) values (%s, {marcas})",
                            (org_id, *campos_contato.values()),
                        )

                    org_sets: dict[str, Any] = {}
                    if "cidade" in dados:
                        org_sets["cidade"] = dados["cidade"]
                    if "nome" in dados and atual["org_nome"].strip().lower() == nome_antigo:
                        org_sets["nome"] = dados["nome"]
                    if org_sets:
                        sets = ", ".join(f"{k} = %s" for k in org_sets)
                        cur.execute(
                            f"update organizacoes set {sets}, atualizado_em = now() where id = %s",
                            (*org_sets.values(), org_id),
                        )

                    neg_sets: dict[str, Any] = {}
                    if "origem" in dados:
                        neg_sets["origem"] = dados["origem"]
                    if "nome" in dados and atual["titulo"].strip().lower() == nome_antigo:
                        neg_sets["titulo"] = dados["nome"]
                    if neg_sets:
                        sets = ", ".join(f"{k} = %s" for k in neg_sets)
                        cur.execute(
                            f"update negocios set {sets}, atualizado_em = now() where id = %s",
                            (*neg_sets.values(), negocio_id),
                        )
                    cur.execute(
                        "insert into interacoes (negocio_id, tipo, resumo, autor) values (%s, %s, %s, %s)",
                        (negocio_id, TIPO_ALTERACAO, "Lead editado", por),
                    )
        except psycopg.errors.UniqueViolation:
            raise ConflitoError("Já existe um lead ou organização com esse nome.") from None
    return obter_negocio(negocio_id)


def listar_leads() -> list[dict]:
    """Negócios na etapa Lead com os dados do primeiro contato, do mais novo ao mais antigo."""
    return db.consultar(
        """
        select n.id, n.organizacao_id, n.titulo, n.responsavel, n.criado_em, n.origem, o.cidade,
               c.id as contato_id, coalesce(c.nome, n.titulo) as nome,
               c.especialidade, c.telefone, c.email, c.instagram
        from negocios n
        join organizacoes o on o.id = n.organizacao_id
        left join lateral (
          select id, nome, especialidade, telefone, email, instagram from contatos
          where organizacao_id = n.organizacao_id order by id limit 1
        ) c on true
        where n.etapa = 'lead'
        order by n.criado_em desc, n.id desc
        """
    )


DIAS_SEM_CONTATO = 3
SEMANAS_ANALISE = 12
_FUSO = "America/Sao_Paulo"


def analise_leads() -> dict:
    """Números dos leads: por origem (quantos avançaram, chegaram a piloto, fecharam),
    leads novos por semana (últimas 12) e leads sem contato há 3 dias ou mais (nota não é contato).

    Todo negócio nasce como lead, então a conta usa todos os negócios. "Avançou" é ter saído de
    Lead para uma etapa que não seja Perdido (um perdido que chegou a andar conta).
    """
    por_origem = db.consultar(
        """
        select coalesce(nullif(trim(n.origem), ''), 'Sem origem') as origem,
               count(*)::int as total,
               count(*) filter (where n.etapa in ('contato','demonstracao','piloto','proposta','ganho')
                 or (n.etapa = 'perdido' and exists (
                   select 1 from interacoes i where i.negocio_id = n.id and i.tipo = 'etapa'
                     and i.resumo not like '%%→ Perdido%%')))::int as avancaram,
               count(*) filter (where n.etapa in ('piloto','proposta','ganho')
                 or exists (select 1 from interacoes i where i.negocio_id = n.id and i.tipo = 'etapa'
                              and i.resumo like '%%→ Piloto%%'))::int as pilotos,
               count(*) filter (where n.etapa = 'ganho')::int as ganhos
        from negocios n
        group by 1
        order by total desc, origem
        """
    )
    por_semana = db.consultar(
        f"""
        with semanas as (
          select generate_series(
            date_trunc('week', (now() at time zone '{_FUSO}'))::date - (%s - 1) * 7,
            date_trunc('week', (now() at time zone '{_FUSO}'))::date,
            interval '7 days')::date as semana
        )
        select s.semana, count(n.id)::int as total
        from semanas s
        left join negocios n
          on date_trunc('week', n.criado_em at time zone '{_FUSO}')::date = s.semana
        group by s.semana
        order by s.semana
        """,
        (SEMANAS_ANALISE,),
    )
    sem_contato = db.consultar(
        f"""
        select n.id, coalesce(c.nome, n.titulo) as nome, c.telefone, n.responsavel,
               ((now() at time zone '{_FUSO}')::date - (n.criado_em at time zone '{_FUSO}')::date) as dias
        from negocios n
        left join lateral (
          select nome, telefone from contatos where organizacao_id = n.organizacao_id order by id limit 1
        ) c on true
        where n.etapa = 'lead'
          and (now() at time zone '{_FUSO}')::date - (n.criado_em at time zone '{_FUSO}')::date >= %s
          and not exists (
            select 1 from interacoes i where i.negocio_id = n.id and i.tipo = any(%s)
          )
        order by dias desc, n.id
        """,
        (DIAS_SEM_CONTATO, [t for t in TIPOS_INTERACAO if t != "nota"]),
    )
    for linha in por_semana:
        linha["semana"] = linha["semana"].isoformat()
    return {"por_origem": por_origem, "por_semana": por_semana, "sem_contato": sem_contato}


# --- negócios ---


def validar_negocio(campos: dict[str, Any]) -> dict[str, Any]:
    """Valida só as chaves presentes (não inclui etapa, que passa por `mover_etapa`)."""
    saida: dict[str, Any] = {}
    if "titulo" in campos:
        saida["titulo"] = _texto(campos["titulo"], "Título", NOME_MAX, obrigatorio=True)
    if "valor_mensal" in campos:
        saida["valor_mensal"] = _numero(campos["valor_mensal"], "Valor mensal")
    if "pacientes_ativos" in campos:
        saida["pacientes_ativos"] = _numero(
            campos["pacientes_ativos"], "Número de pacientes/alunos", inteiro=True
        )
    if "plano_interesse" in campos:
        saida["plano_interesse"] = _opcao(campos["plano_interesse"], "Pacote", PLANOS)
    for chave, rotulo in (("usa_hoje", "O que usa hoje"), ("origem", "Origem"),
                          ("proximo_passo", "Próximo passo")):
        if chave in campos:
            saida[chave] = _texto(campos[chave], rotulo, TEXTO_MAX)
    if "responsavel" in campos:
        saida["responsavel"] = _texto(campos["responsavel"], "Responsável", 100, obrigatorio=True)
    if "proximo_passo_em" in campos:
        saida["proximo_passo_em"] = _data(campos["proximo_passo_em"], "Data do próximo passo")
    return saida


def criar_negocio(organizacao_id: int, campos: dict[str, Any], autor: str) -> Optional[dict]:
    """Cria um negócio em `lead` (ou outra etapa aberta); `None` se a organização não existe."""
    etapa = _opcao(campos.get("etapa") or "lead", "Etapa", ETAPAS_ABERTAS)
    dados = validar_negocio({"responsavel": autor, **campos})
    if "titulo" not in dados:
        raise ValueError("Título é obrigatório.")
    org = db.um("select 1 as ok from organizacoes where id = %s and not arquivada", (organizacao_id,))
    if org is None:
        return None
    novo = db.um(
        """
        insert into negocios (organizacao_id, titulo, etapa, valor_mensal, pacientes_ativos,
          plano_interesse, usa_hoje, origem, responsavel, proximo_passo, proximo_passo_em)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) returning id
        """,
        (
            organizacao_id, dados["titulo"], etapa, dados.get("valor_mensal"),
            dados.get("pacientes_ativos"), dados.get("plano_interesse"), dados.get("usa_hoje"),
            dados.get("origem"), dados["responsavel"], dados.get("proximo_passo"),
            dados.get("proximo_passo_em"),
        ),
    )
    assert novo is not None
    _registrar_alteracao(novo["id"], autor, f"Negócio criado em {ROTULO_ETAPA[etapa]}")
    return obter_negocio(novo["id"])


def obter_negocio(negocio_id: int) -> Optional[dict]:
    linha = db.um(
        f"select {_COL_NEGOCIO} from negocios n join organizacoes o on o.id = n.organizacao_id "
        "where n.id = %s",
        (negocio_id,),
    )
    return _numerico_para_float(linha)


_ROTULO_CAMPO = {
    "titulo": "Título", "valor_mensal": "Valor mensal", "pacientes_ativos": "Pacientes/alunos",
    "plano_interesse": "Pacote", "usa_hoje": "Usa hoje", "origem": "Origem",
    "responsavel": "Responsável", "proximo_passo": "Próximo passo",
    "proximo_passo_em": "Data do próximo passo",
}


def _mostrar(campo: str, valor: Any) -> str:
    if valor in (None, ""):
        return "vazio"
    if campo == "valor_mensal":
        return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def _registrar_alteracao(negocio_id: int, por: str, resumo: str) -> None:
    db.executar(
        "insert into interacoes (negocio_id, tipo, resumo, autor) values (%s, %s, %s, %s)",
        (negocio_id, TIPO_ALTERACAO, resumo, por),
    )


def editar_negocio(negocio_id: int, campos: dict[str, Any], por: str = "sistema") -> Optional[dict]:
    """Edita os campos presentes e registra no histórico quem mudou o quê (só o que realmente mudou)."""
    dados = validar_negocio(campos)
    antes = obter_negocio(negocio_id)
    if dados and antes is not None:
        sets = ", ".join(f"{c} = %s" for c in dados)
        db.executar(
            f"update negocios set {sets}, atualizado_em = now() where id = %s",
            (*dados.values(), negocio_id),
        )
        mudancas = [
            f"{_ROTULO_CAMPO[c]}: {_mostrar(c, antes.get(c))} → {_mostrar(c, v)}"
            for c, v in dados.items()
            if _mostrar(c, antes.get(c)) != _mostrar(c, v)
        ]
        if mudancas:
            _registrar_alteracao(negocio_id, por, "; ".join(mudancas))
    return obter_negocio(negocio_id)


def mover_etapa(
    negocio_id: int, etapa: str, por: str, motivo_perda: Optional[str] = None
) -> Optional[dict]:
    """Muda a etapa e registra a mudança no histórico, na mesma transação.

    `perdido` exige o motivo; `ganho`/`perdido` gravam o fechamento; reabrir limpa fechamento e
    motivo. Mover para a etapa em que já está não faz nada.
    """
    etapa = _opcao(etapa, "Etapa", ETAPAS, obrigatorio=True)
    motivo = _texto(motivo_perda, "Motivo da perda", TEXTO_MAX)
    if etapa == "perdido" and not motivo:
        raise ValueError("Informe o motivo da perda.")
    with db.conexao() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("select etapa from negocios where id = %s for update", (negocio_id,))
                atual = cur.fetchone()
                if atual is None:
                    return None
                if atual["etapa"] == etapa:
                    return obter_negocio(negocio_id)
                fechando = etapa in ETAPAS_FECHADAS
                cur.execute(
                    """
                    update negocios set etapa = %s, etapa_desde = now(), atualizado_em = now(),
                      fechado_em = case when %s then now() else null end,
                      motivo_perda = %s
                    where id = %s
                    """,
                    (etapa, fechando, motivo if etapa == "perdido" else None, negocio_id),
                )
                resumo = f"Etapa: {ROTULO_ETAPA[atual['etapa']]} → {ROTULO_ETAPA[etapa]}"
                if etapa == "perdido":
                    resumo += f" ({motivo})"
                cur.execute(
                    "insert into interacoes (negocio_id, tipo, resumo, autor) values (%s, %s, %s, %s)",
                    (negocio_id, TIPO_ETAPA, resumo, por),
                )
    return obter_negocio(negocio_id)


def listar_negocios(
    etapa: Optional[str] = None,
    responsavel: Optional[str] = None,
    busca: Optional[str] = None,
    todos: bool = False,
    organizacao_id: Optional[int] = None,
) -> list[dict]:
    """Negócios com filtros. Fechados só aparecem se fecharam há até 30 dias (ou `todos`)."""
    if etapa:
        _opcao(etapa, "Etapa", ETAPAS)
    onde, params = [], []
    if etapa:
        onde.append("n.etapa = %s")
        params.append(etapa)
    if responsavel:
        onde.append("n.responsavel = %s")
        params.append(responsavel)
    if organizacao_id is not None:
        onde.append("n.organizacao_id = %s")
        params.append(organizacao_id)
    if not todos:
        onde.append(
            "(n.etapa = any(%s) or n.fechado_em > now() - make_interval(days => %s))"
        )
        params += [list(ETAPAS_ABERTAS), DIAS_FECHADOS]
    clausula = f"where {' and '.join(onde)}" if onde else ""
    linhas = db.consultar(
        f"select {_COL_NEGOCIO} from negocios n join organizacoes o on o.id = n.organizacao_id "
        f"{clausula} order by n.atualizado_em desc, n.id desc",
        params,
    )
    linhas = [_numerico_para_float(l) for l in linhas]
    if busca and busca.strip():
        termos = [t for t in texto.radicais(busca) if len(t) > 1]

        def casa(l: dict) -> bool:
            base = set(texto.radicais(
                f"{l['titulo']} {l['organizacao_nome']} {l['proximo_passo'] or ''}"
            ))
            return all(texto.casa(t, base) for t in termos)

        linhas = [l for l in linhas if casa(l)]
    return linhas


# --- interações ---


def registrar_interacao(
    negocio_id: int,
    tipo: str,
    resumo: str,
    autor: str,
    ocorrida_em: Optional[datetime] = None,
) -> Optional[dict]:
    """Registra uma interação feita à mão; `None` se o negócio não existe."""
    tipo = _opcao(tipo, "Tipo", TIPOS_INTERACAO, obrigatorio=True)
    resumo = _texto(resumo, "Resumo", RESUMO_MAX, obrigatorio=True)
    if db.um("select 1 as ok from negocios where id = %s", (negocio_id,)) is None:
        return None
    linha = db.um(
        """
        insert into interacoes (negocio_id, tipo, resumo, ocorrida_em, autor)
        values (%s, %s, %s, coalesce(%s, now()), %s) returning *
        """,
        (negocio_id, tipo, resumo, ocorrida_em, autor),
    )
    db.executar("update negocios set atualizado_em = now() where id = %s", (negocio_id,))
    return linha


def listar_interacoes(negocio_id: int) -> list[dict]:
    return db.consultar(
        "select * from interacoes where negocio_id = %s order by ocorrida_em desc, id desc",
        (negocio_id,),
    )


def excluir_negocio(negocio_id: int) -> bool:
    """Apaga o negócio (interações, checklist e métricas vão junto; tarefas ficam sem vínculo)."""
    return db.executar("delete from negocios where id = %s", (negocio_id,)) > 0


def excluir_interacao(interacao_id: int) -> str:
    """`ok`, `nao_encontrada` ou `do_sistema` (entradas de etapa não se excluem)."""
    linha = db.um("select tipo from interacoes where id = %s", (interacao_id,))
    if linha is None:
        return "nao_encontrada"
    if linha["tipo"] in TIPOS_SISTEMA:
        return "do_sistema"
    db.executar("delete from interacoes where id = %s", (interacao_id,))
    return "ok"


# --- piloto: checklist e visão dos pilotos em andamento ---

ITENS_PILOTO = (
    "Termo de participação assinado",
    "Acesso criado para a equipe",
    "Treinamento / demonstração de uso",
    "Primeira semana de uso acompanhada",
    "Coleta de feedback",
    "Decisão: continuar ou encerrar o piloto",
)


def itens_piloto(negocio_id: int) -> Optional[list[dict]]:
    """Checklist do piloto. Cria os itens padrão na primeira consulta de um negócio em piloto."""
    negocio = db.um("select etapa from negocios where id = %s", (negocio_id,))
    if negocio is None:
        return None
    itens = db.consultar(
        "select * from piloto_itens where negocio_id = %s order by ordem, id", (negocio_id,)
    )
    if not itens and negocio["etapa"] == "piloto":
        for ordem, texto_item in enumerate(ITENS_PILOTO):
            db.executar(
                "insert into piloto_itens (negocio_id, texto, ordem) values (%s, %s, %s)",
                (negocio_id, texto_item, ordem),
            )
        itens = db.consultar(
            "select * from piloto_itens where negocio_id = %s order by ordem, id", (negocio_id,)
        )
    return itens


def adicionar_item_piloto(negocio_id: int, texto_item: str) -> Optional[dict]:
    texto_item = _texto(texto_item, "Item", 200, obrigatorio=True)
    if db.um("select 1 as ok from negocios where id = %s", (negocio_id,)) is None:
        return None
    return db.um(
        """
        insert into piloto_itens (negocio_id, texto, ordem)
        values (%s, %s, (select coalesce(max(ordem), -1) + 1 from piloto_itens where negocio_id = %s))
        returning *
        """,
        (negocio_id, texto_item, negocio_id),
    )


def marcar_item_piloto(item_id: int, feito: bool, por: str) -> Optional[dict]:
    return db.um(
        """
        update piloto_itens set feito = %s,
          feito_por = case when %s then %s else null end,
          feito_em = case when %s then now() else null end
        where id = %s returning *
        """,
        (feito, feito, por, feito, item_id),
    )


def remover_item_piloto(item_id: int) -> bool:
    return db.executar("delete from piloto_itens where id = %s", (item_id,)) > 0


def pilotos() -> list[dict]:
    """Negócios em piloto: dias desde que entraram na etapa e andamento do checklist (mais antigos primeiro)."""
    linhas = db.consultar(
        f"select {_COL_NEGOCIO}, "
        "  floor(extract(epoch from (now() - n.etapa_desde)) / 86400)::int as dias_no_piloto, "
        "  (select count(*) from piloto_itens p where p.negocio_id = n.id)::int as itens_total, "
        "  (select count(*) from piloto_itens p where p.negocio_id = n.id and p.feito)::int as itens_feitos "
        "from negocios n join organizacoes o on o.id = n.organizacao_id "
        "where n.etapa = 'piloto' order by n.etapa_desde"
    )
    return [_numerico_para_float(l) for l in linhas]


# --- visões ---


def hoje_data() -> date:
    return config.agora().date()


def parados(dias: int = DIAS_PARADO) -> list[dict]:
    """Negócios abertos sem interação nem alteração há mais de `dias` dias (mais antigos primeiro)."""
    linhas = db.consultar(
        f"select {_COL_NEGOCIO}, "
        "  floor(extract(epoch from (now() - n.atualizado_em)) / 86400)::int as dias_parado "
        "from negocios n join organizacoes o on o.id = n.organizacao_id "
        "where n.etapa = any(%s) and n.atualizado_em < now() - make_interval(days => %s) "
        "order by n.atualizado_em",
        (list(ETAPAS_ABERTAS), dias),
    )
    return [_numerico_para_float(l) for l in linhas]


def hoje() -> dict:
    """Negócios abertos agrupados por data do próximo passo (fuso São Paulo)."""
    dia = hoje_data()
    grupos: dict[str, list[dict]] = {"vencidos": [], "hoje": [], "proximos": [], "sem_passo": []}
    for n in listar_negocios():
        if n["etapa"] not in ETAPAS_ABERTAS:
            continue
        quando = n["proximo_passo_em"]
        if quando is None:
            grupos["sem_passo"].append(n)
        elif quando < dia:
            grupos["vencidos"].append(n)
        elif quando == dia:
            grupos["hoje"].append(n)
        elif (quando - dia).days <= 7:
            grupos["proximos"].append(n)
    for chave in ("vencidos", "hoje", "proximos"):
        grupos[chave].sort(key=lambda n: n["proximo_passo_em"])
    return grupos


def resumo_funil() -> dict:
    """Números do funil: por etapa, totais, ganhos/perdidos em 30 dias, conversão em 90, vencidos."""
    abertos = [n for n in listar_negocios() if n["etapa"] in ETAPAS_ABERTAS]
    por_etapa = {
        e: {
            "quantidade": sum(1 for n in abertos if n["etapa"] == e),
            "valor_mensal": round(sum(n["valor_mensal"] or 0 for n in abertos if n["etapa"] == e), 2),
        }
        for e in ETAPAS_ABERTAS
    }
    fechados = db.um(
        """
        select
          count(*) filter (where etapa = 'ganho' and fechado_em > now() - make_interval(days => %s))
            as ganhos_30d,
          count(*) filter (where etapa = 'perdido' and fechado_em > now() - make_interval(days => %s))
            as perdidos_30d,
          count(*) filter (where etapa = 'ganho' and fechado_em > now() - make_interval(days => %s))
            as ganhos_90d,
          count(*) filter (where etapa in ('ganho', 'perdido')
            and fechado_em > now() - make_interval(days => %s)) as fechados_90d
        from negocios
        """,
        (DIAS_FECHADOS, DIAS_FECHADOS, DIAS_CONVERSAO, DIAS_CONVERSAO),
    ) or {}
    dia = hoje_data()
    fech90 = int(fechados.get("fechados_90d") or 0)
    return {
        "por_etapa": por_etapa,
        "abertos": len(abertos),
        "valor_mensal_potencial": round(sum(n["valor_mensal"] or 0 for n in abertos), 2),
        "ganhos_30d": int(fechados.get("ganhos_30d") or 0),
        "perdidos_30d": int(fechados.get("perdidos_30d") or 0),
        "conversao_90d": (int(fechados.get("ganhos_90d") or 0) / fech90) if fech90 else None,
        "vencidos": sum(
            1 for n in abertos if n["proximo_passo_em"] and n["proximo_passo_em"] < dia
        ),
        "sem_passo": sum(1 for n in abertos if not n["proximo_passo_em"]),
        "parados": len(parados()),
    }


def _reais(valor: float) -> str:
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def texto_resumo_semanal() -> Optional[str]:
    """Resumo comercial determinístico para o chat; `None` se não há nenhum negócio cadastrado."""
    if db.um("select 1 as ok from negocios limit 1") is None:
        return None
    r = resumo_funil()
    semana = db.um(
        """
        select
          count(*) filter (where etapa = 'ganho' and fechado_em > now() - interval '7 days') as ganhos,
          count(*) filter (where etapa = 'perdido' and fechado_em > now() - interval '7 days') as perdidos
        from negocios
        """
    ) or {}
    linhas = [
        "Resumo comercial da semana:",
        f"- Negócios abertos: {r['abertos']} (potencial de {_reais(r['valor_mensal_potencial'])}/mês).",
        f"- Fechados nos últimos 7 dias: {semana.get('ganhos', 0)} ganho(s) e "
        f"{semana.get('perdidos', 0)} perdido(s).",
        f"- Com próximo passo vencido: {r['vencidos']}. Sem próximo passo: {r['sem_passo']}. "
        f"Parados há mais de {DIAS_PARADO} dias: {r['parados']}.",
    ]
    etapas = ", ".join(
        f"{e}: {d['quantidade']}" for e, d in r["por_etapa"].items() if d["quantidade"]
    )
    if etapas:
        linhas.append(f"- Por etapa — {etapas}.")
    return "\n".join(linhas)


# --- importação de planilha (CSV) ---

IMPORTAR_MAX_LINHAS = 500
IMPORTAR_MAX_CARACTERES = 300_000

_ALIAS_COLUNAS = {
    "organizacao": "organizacao", "nome da organizacao": "organizacao", "empresa": "organizacao",
    "clinica": "organizacao", "nome": "organizacao",
    "tipo": "tipo", "cidade": "cidade", "origem": "origem", "area": "area",
    "contato": "contato", "nome do contato": "contato", "responsavel": "contato",
    "cargo": "cargo", "email": "email", "e-mail": "email",
    "telefone": "telefone", "celular": "telefone", "whatsapp": "telefone",
    "titulo": "titulo", "negocio": "titulo",
}


def importar_csv(texto: str, autor: str) -> dict:
    """Importa organizações, contatos e um negócio em `lead` por linha de uma planilha CSV.

    Colunas reconhecidas (com ou sem acento, vírgula ou ponto e vírgula): organização, tipo, cidade,
    origem, contato, cargo, e-mail, telefone, título. Linhas com erro não impedem as demais.
    """
    import csv
    import io

    from .texto import sem_acento

    if len(texto) > IMPORTAR_MAX_CARACTERES:
        raise ValueError("Arquivo grande demais (limite de 300 mil caracteres).")
    amostra = texto[:2000]
    delimitador = ";" if amostra.count(";") > amostra.count(",") else ","
    leitor = csv.reader(io.StringIO(texto.lstrip("\ufeff")), delimiter=delimitador)
    linhas = [l for l in leitor if any(c.strip() for c in l)]
    if len(linhas) < 2:
        raise ValueError("A planilha precisa de um cabeçalho e ao menos uma linha.")
    if len(linhas) - 1 > IMPORTAR_MAX_LINHAS:
        raise ValueError(f"Máximo de {IMPORTAR_MAX_LINHAS} linhas por importação.")
    colunas = [_ALIAS_COLUNAS.get(sem_acento(c).strip().lower()) for c in linhas[0]]
    if "organizacao" not in colunas:
        raise ValueError("Falta a coluna da organização (use o cabeçalho \"organização\" ou \"empresa\").")

    resultado = {"organizacoes": 0, "contatos": 0, "negocios": 0, "erros": []}
    for numero, linha in enumerate(linhas[1:], start=2):
        campos = {c: v.strip() for c, v in zip(colunas, linha) if c and v.strip()}
        try:
            existia = db.um(
                "select 1 as ok from organizacoes where lower(nome) = lower(%s) and not arquivada",
                (campos.get("organizacao", ""),),
            )
            tipo = sem_acento(campos.get("tipo", "")).lower()
            org = obter_ou_criar_organizacao(
                campos.get("organizacao", ""), tipo if tipo in TIPOS_ORG else "clinica"
            )
            if not existia:
                resultado["organizacoes"] += 1
                extras = {k: campos[k] for k in ("cidade",) if k in campos}
                if extras:
                    editar_organizacao(org["id"], extras)
            if campos.get("contato"):
                repetido = db.um(
                    "select 1 as ok from contatos where organizacao_id = %s and lower(nome) = lower(%s)",
                    (org["id"], campos["contato"]),
                )
                if not repetido:
                    criar_contato(
                        org["id"],
                        {k: campos[k] for k in ("cargo", "email", "telefone") if k in campos}
                        | {"nome": campos["contato"]},
                    )
                    resultado["contatos"] += 1
            aberto = db.um(
                "select 1 as ok from negocios where organizacao_id = %s and etapa = any(%s)",
                (org["id"], list(ETAPAS_ABERTAS)),
            )
            if not aberto:
                criar_negocio(
                    org["id"],
                    {"titulo": campos.get("titulo") or f"Primeiro contato — {org['nome']}"}
                    | ({"origem": campos["origem"]} if "origem" in campos else {}),
                    autor,
                )
                resultado["negocios"] += 1
        except (ValueError, ConflitoError) as erro:
            resultado["erros"].append({"linha": numero, "erro": str(erro)})
    return resultado


# --- piloto: métricas de uso registradas à mão (só contagens, nunca dado de saúde) ---

OBS_METRICA_MAX = 300


def registrar_metrica(negocio_id: int, campos: dict[str, Any], autor: str) -> Optional[dict]:
    """Registra uma medição do piloto; `None` se o negócio não existe. Exige ao menos um número."""
    medido_em = _data(campos.get("medido_em"), "Data") or date.today()
    profissionais = _numero(campos.get("profissionais_ativos"), "Profissionais ativos", inteiro=True)
    cadastrados = _numero(campos.get("pacientes_cadastrados"), "Pacientes cadastrados", inteiro=True)
    registrando = _numero(campos.get("pacientes_registrando"), "Pacientes registrando", inteiro=True)
    if profissionais is None and cadastrados is None and registrando is None:
        raise ValueError("Informe ao menos um número.")
    if cadastrados is not None and registrando is not None and registrando > cadastrados:
        raise ValueError("Pacientes registrando não pode passar dos cadastrados.")
    observacao = _texto(campos.get("observacao"), "Observação", OBS_METRICA_MAX)
    if db.um("select 1 as ok from negocios where id = %s", (negocio_id,)) is None:
        return None
    return db.um(
        """
        insert into negocio_metricas (negocio_id, medido_em, profissionais_ativos, pacientes_cadastrados,
                                      pacientes_registrando, observacao, autor)
        values (%s, %s, %s, %s, %s, %s, %s) returning *
        """,
        (negocio_id, medido_em, profissionais, cadastrados, registrando, observacao, autor),
    )


def listar_metricas(negocio_id: int) -> list[dict]:
    """Medições da mais recente para a mais antiga, com a taxa de ativação (registrando ÷ cadastrados)."""
    linhas = db.consultar(
        "select * from negocio_metricas where negocio_id = %s order by medido_em desc, id desc", (negocio_id,)
    )
    for m in linhas:
        c, r = m["pacientes_cadastrados"], m["pacientes_registrando"]
        m["taxa_ativacao"] = round(r / c * 100) if c and r is not None else None
    return linhas


def excluir_metrica(metrica_id: int) -> bool:
    return db.um("delete from negocio_metricas where id = %s returning id", (metrica_id,)) is not None
