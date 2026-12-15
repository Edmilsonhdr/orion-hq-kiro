"""Cadastro de lead (nome, especialização, telefone, e-mail) num passo só.

Um lead vira organização autônoma + contato + negócio na etapa Lead, na mesma transação.
"""

import importlib

import pytest
from fastapi.testclient import TestClient

from _orion import comercial, db

_SEGREDO = "segredo-de-teste-bem-longo-para-hmac"


def _lead(**kw):
    campos = {"nome": "Ana Souza", "especialidade": "Nutrição esportiva",
              "telefone": "(31) 99999-0000", "email": "ana@exemplo.com", **kw}
    return comercial.criar_lead(campos, "jullyana")


# --- módulo ---


def test_criar_lead_cria_organizacao_contato_e_negocio_em_lead(banco):
    n = _lead()
    assert n["etapa"] == "lead" and n["titulo"] == "Ana Souza" and n["responsavel"] == "jullyana"
    org = comercial.obter_organizacao(n["organizacao_id"])
    assert org["nome"] == "Ana Souza" and org["tipo"] == "autonomo"
    (c,) = comercial.contatos_da(n["organizacao_id"])
    assert c["nome"] == "Ana Souza" and c["especialidade"] == "Nutrição esportiva"
    assert c["telefone"] == "(31) 99999-0000" and c["email"] == "ana@exemplo.com"


def test_lead_so_com_nome(banco):
    n = _lead(especialidade=None, telefone=None, email=None)
    (c,) = comercial.contatos_da(n["organizacao_id"])
    assert c["especialidade"] is None and c["telefone"] is None and c["email"] is None


@pytest.mark.parametrize("campos", [
    {"nome": "  "}, {"email": "sem-arroba"}, {"especialidade": "x" * 101}, {"telefone": "1" * 41},
])
def test_lead_invalido_nao_grava_nada(banco, campos):
    with pytest.raises(ValueError):
        _lead(**campos)
    assert db.consultar("select id from organizacoes") == []
    assert db.consultar("select id from negocios") == []


def test_lead_com_nome_repetido_da_conflito_e_nao_duplica(banco):
    _lead()
    with pytest.raises(comercial.ConflitoError):
        _lead(nome="ana souza")
    assert len(db.consultar("select id from contatos")) == 1
    assert len(db.consultar("select id from negocios")) == 1


def test_listar_leads_traz_contato_e_so_etapa_lead(banco):
    a = _lead()
    b = _lead(nome="Bia Lima", especialidade="Materno-infantil", telefone=None, email="bia@exemplo.com")
    comercial.mover_etapa(b["id"], "contato", "jullyana")
    leads = comercial.listar_leads()
    assert [l["id"] for l in leads] == [a["id"]]
    l = leads[0]
    assert l["nome"] == "Ana Souza" and l["especialidade"] == "Nutrição esportiva"
    assert l["telefone"] == "(31) 99999-0000" and l["email"] == "ana@exemplo.com"
    assert l["responsavel"] == "jullyana" and l["organizacao_id"] == a["organizacao_id"]


def test_contato_comum_aceita_especialidade(banco):
    org = comercial.criar_organizacao({"nome": "Clínica Vida"})
    c = comercial.criar_contato(org["id"], {"nome": "Carla", "especialidade": "Clínica"})
    assert c["especialidade"] == "Clínica"
    assert comercial.editar_contato(c["id"], {"especialidade": "Esportiva"})["especialidade"] == "Esportiva"


# --- rotas ---


@pytest.fixture()
def logado(monkeypatch, banco):
    monkeypatch.setenv("ORION_SESSION_SECRET", _SEGREDO)
    monkeypatch.setenv("ORION_USERS", "dimi:senha-dimi,jullyana:senha-jully")
    import index

    importlib.reload(index)
    cliente = TestClient(index.app, base_url="http://localhost")
    assert cliente.post("/api/login", json={"usuario": "jullyana", "senha": "senha-jully"}).status_code == 200
    return cliente


def test_rotas_de_lead_exigem_sessao(monkeypatch, banco):
    monkeypatch.setenv("ORION_SESSION_SECRET", _SEGREDO)
    import index

    importlib.reload(index)
    cliente = TestClient(index.app, base_url="http://localhost")
    assert cliente.get("/api/comercial/leads").status_code == 401
    assert cliente.post("/api/comercial/leads", json={"nome": "X"}).status_code == 401


def test_rota_cria_e_lista_lead(logado):
    r = logado.post("/api/comercial/leads", json={
        "nome": "Ana Souza", "especialidade": "Nutrição esportiva",
        "telefone": "(31) 99999-0000", "email": "ana@exemplo.com",
    })
    assert r.status_code == 201
    assert r.json()["etapa"] == "lead" and r.json()["responsavel"] == "jullyana"
    leads = logado.get("/api/comercial/leads").json()
    assert [l["nome"] for l in leads] == ["Ana Souza"]
    assert leads[0]["especialidade"] == "Nutrição esportiva"


def test_rota_lead_invalido_e_repetido(logado):
    assert logado.post("/api/comercial/leads", json={"nome": " "}).status_code == 422
    assert logado.post("/api/comercial/leads", json={"nome": "Ana", "email": "x"}).status_code == 422
    assert logado.post("/api/comercial/leads", json={"nome": "Ana"}).status_code == 201
    r = logado.post("/api/comercial/leads", json={"nome": "ana"})
    assert r.status_code == 409 and "Já existe" in r.json()["detail"]


# --- Instagram, cidade e origem ---


@pytest.mark.parametrize("digitado", ["@ana.nutri", "ana.nutri", "https://www.instagram.com/ana.nutri/", "instagram.com/ana.nutri?igsh=x"])
def test_instagram_guarda_so_o_usuario(banco, digitado):
    n = _lead(instagram=digitado)
    (c,) = comercial.contatos_da(n["organizacao_id"])
    assert c["instagram"] == "ana.nutri"


def test_lead_guarda_cidade_na_organizacao_e_origem_no_negocio(banco):
    n = _lead(cidade=" Belo Horizonte ", origem="Instagram")
    assert comercial.obter_organizacao(n["organizacao_id"])["cidade"] == "Belo Horizonte"
    assert n["origem"] == "Instagram"
    (l,) = comercial.listar_leads()
    assert l["cidade"] == "Belo Horizonte" and l["origem"] == "Instagram" and l["instagram"] is None
    assert l["contato_id"] == comercial.contatos_da(n["organizacao_id"])[0]["id"]


# --- lead repetido por telefone ou e-mail ---


@pytest.mark.parametrize("telefone", ["31999990000", "+55 (31) 99999-0000", "(31) 99999-0000"])
def test_lead_com_telefone_repetido_da_conflito_com_o_nome(banco, telefone):
    _lead()
    with pytest.raises(comercial.ConflitoError, match="Ana Souza"):
        _lead(nome="Ana S.", telefone=telefone, email=None)
    assert len(db.consultar("select id from negocios")) == 1


def test_lead_com_email_repetido_da_conflito(banco):
    _lead()
    with pytest.raises(comercial.ConflitoError, match="Ana Souza"):
        _lead(nome="Outra Ana", telefone=None, email="ANA@exemplo.com")


@pytest.mark.parametrize("telefone", ["abc", "1234", "(31) 9999", "31 99999-0000 ramal 2", "319999900001"])
def test_lead_recusa_telefone_invalido(banco, telefone):
    with pytest.raises(ValueError, match="Telefone"):
        _lead(telefone=telefone)
    assert db.consultar("select id from negocios") == []


@pytest.mark.parametrize("telefone,guardado", [
    ("31999990000", "(31) 99999-0000"), ("+55 (31) 99999-0000", "(31) 99999-0000"), ("3133334444", "(31) 3333-4444"),
])
def test_lead_guarda_telefone_formatado(banco, telefone, guardado):
    n = _lead(telefone=telefone)
    (c,) = comercial.contatos_da(n["organizacao_id"])
    assert c["telefone"] == guardado


# --- editar depois do cadastro ---


def test_editar_lead_muda_os_tres_lados_e_registra(banco):
    n = _lead(cidade="BH", origem="Instagram")
    e = comercial.editar_lead(n["id"], {
        "nome": "Ana Souza Lima", "especialidade": "Clínica", "telefone": "(31) 98888-1111",
        "email": "ana.lima@exemplo.com", "instagram": "@analima", "cidade": "Contagem", "origem": "Indicação",
    }, "dimi")
    assert e["titulo"] == "Ana Souza Lima" and e["origem"] == "Indicação"
    org = comercial.obter_organizacao(n["organizacao_id"])
    assert org["nome"] == "Ana Souza Lima" and org["cidade"] == "Contagem"
    (c,) = comercial.contatos_da(n["organizacao_id"])
    assert (c["nome"], c["especialidade"], c["telefone"], c["email"], c["instagram"]) == (
        "Ana Souza Lima", "Clínica", "(31) 98888-1111", "ana.lima@exemplo.com", "analima")
    historico = [i["resumo"] for i in comercial.listar_interacoes(n["id"])]
    assert any("Lead editado" in r for r in historico)


def test_editar_lead_pode_manter_o_proprio_telefone(banco):
    n = _lead()
    assert comercial.editar_lead(n["id"], {"nome": "Ana Souza", "telefone": "(31) 99999-0000",
                                           "email": "ana@exemplo.com"}, "dimi") is not None


def test_editar_lead_para_telefone_de_outro_da_conflito(banco):
    _lead()
    b = _lead(nome="Bia Lima", telefone="(31) 97777-0000", email=None)
    with pytest.raises(comercial.ConflitoError, match="Ana Souza"):
        comercial.editar_lead(b["id"], {"nome": "Bia Lima", "telefone": "31999990000"}, "dimi")


def test_editar_lead_inexistente(banco):
    assert comercial.editar_lead(999, {"nome": "X"}, "dimi") is None


def test_rota_editar_lead(logado):
    nid = logado.post("/api/comercial/leads", json={"nome": "Ana", "telefone": "(31) 99999-0000"}).json()["id"]
    r = logado.put(f"/api/comercial/leads/{nid}", json={"nome": "Ana Lima", "instagram": "@analima"})
    assert r.status_code == 200 and r.json()["titulo"] == "Ana Lima"
    assert logado.get("/api/comercial/leads").json()[0]["instagram"] == "analima"
    assert logado.put("/api/comercial/leads/999", json={"nome": "X"}).status_code == 404
    logado.post("/api/comercial/leads", json={"nome": "Bia", "email": "bia@x.com"})
    assert logado.post("/api/comercial/leads", json={"nome": "Outra", "email": "BIA@x.com"}).status_code == 409


# --- análise dos leads ---


def _idade(negocio_id, dias):
    db.executar("update negocios set criado_em = now() - make_interval(days => %s) where id = %s", (dias, negocio_id))


def test_analise_por_origem_conta_quem_avancou_piloto_e_ganho(banco):
    a = _lead(nome="A", telefone=None, email=None, origem="Instagram")
    b = _lead(nome="B", telefone=None, email=None, origem="Instagram")
    c = _lead(nome="C", telefone=None, email=None, origem="Instagram")
    _lead(nome="D", telefone=None, email=None, origem="Indicação")
    _lead(nome="E", telefone=None, email=None)
    comercial.mover_etapa(a["id"], "contato", "dimi")
    comercial.mover_etapa(b["id"], "piloto", "dimi")
    comercial.mover_etapa(c["id"], "ganho", "dimi")
    origens = {o["origem"]: o for o in comercial.analise_leads()["por_origem"]}
    assert origens["Instagram"] == {"origem": "Instagram", "total": 3, "avancaram": 3, "pilotos": 2, "ganhos": 1}
    assert origens["Indicação"]["total"] == 1 and origens["Indicação"]["avancaram"] == 0
    assert origens["Sem origem"]["total"] == 1
    assert [o["origem"] for o in comercial.analise_leads()["por_origem"]][0] == "Instagram"


def test_perdido_sem_sair_de_lead_nao_conta_como_avancou(banco):
    a = _lead(nome="A", telefone=None, email=None, origem="Evento")
    comercial.mover_etapa(a["id"], "perdido", "dimi", "sem interesse")
    (o,) = comercial.analise_leads()["por_origem"]
    assert o["total"] == 1 and o["avancaram"] == 0


def test_analise_por_semana_traz_12_semanas_com_zeros(banco):
    a = _lead(nome="A", telefone=None, email=None)
    _lead(nome="B", telefone=None, email=None)
    velho = _lead(nome="Velho", telefone=None, email=None)
    _idade(a["id"], 7)
    _idade(velho["id"], 200)
    semanas = comercial.analise_leads()["por_semana"]
    assert len(semanas) == 12
    assert semanas[-1]["total"] >= 1 and sum(s["total"] for s in semanas) == 2
    assert semanas == sorted(semanas, key=lambda s: s["semana"])


def test_analise_sem_contato_lista_leads_parados_ha_3_dias_ou_mais(banco):
    novo = _lead(nome="Novo", telefone=None, email=None)
    parado = _lead(nome="Parado", telefone="(31) 91111-2222", email=None)
    falei = _lead(nome="Falei", telefone=None, email=None)
    andou = _lead(nome="Andou", telefone=None, email=None)
    for n in (parado, falei, andou):
        _idade(n["id"], 5)
    comercial.registrar_interacao(falei["id"], "whatsapp", "Mandei mensagem", "dimi")
    comercial.mover_etapa(andou["id"], "contato", "dimi")
    sem = comercial.analise_leads()["sem_contato"]
    assert [s["nome"] for s in sem] == ["Parado"]
    assert sem[0]["dias"] == 5 and sem[0]["telefone"] == "(31) 91111-2222" and sem[0]["id"] == parado["id"]
    assert novo["id"] not in [s["id"] for s in sem]


def test_rota_analise_leads(logado):
    logado.post("/api/comercial/leads", json={"nome": "Ana", "origem": "Instagram"})
    r = logado.get("/api/comercial/leads/analise")
    assert r.status_code == 200
    assert set(r.json()) == {"por_origem", "por_semana", "sem_contato"}


def test_negocio_traz_a_cidade_da_organizacao(banco):
    n = _lead(cidade="Belo Horizonte")
    assert comercial.obter_negocio(n["id"])["organizacao_cidade"] == "Belo Horizonte"


@pytest.mark.parametrize("telefone,trecho", [
    ("(20) 99999-0000", "DDD"), ("(31) 89999-0000", "Celular"), ("(31) 9999-0000", "fixo"),
])
def test_lead_recusa_ddd_inexistente_e_numero_fora_do_padrao(banco, telefone, trecho):
    with pytest.raises(ValueError, match=trecho):
        _lead(telefone=telefone)


@pytest.mark.parametrize("campo", ["especialidade", "cidade"])
def test_lead_recusa_especialidade_e_cidade_so_com_numeros(banco, campo):
    with pytest.raises(ValueError, match="letras"):
        _lead(**{campo: "5544"})


def test_lead_recusa_email_sem_dominio_de_letras(banco):
    with pytest.raises(ValueError):
        _lead(email="ana@exemplo.123")


# --- correções do code review ---


def test_editar_lead_so_com_alguns_campos_mantem_os_outros(banco):
    n = _lead(cidade="BH", origem="Instagram", instagram="@ana")
    comercial.editar_lead(n["id"], {"nome": "Ana Souza Lima"}, "dimi")
    (c,) = comercial.contatos_da(n["organizacao_id"])
    assert (c["telefone"], c["email"], c["instagram"], c["especialidade"]) == (
        "(31) 99999-0000", "ana@exemplo.com", "ana", "Nutrição esportiva")
    assert comercial.obter_organizacao(n["organizacao_id"])["cidade"] == "BH"
    assert comercial.obter_negocio(n["id"])["origem"] == "Instagram"


def test_editar_lead_com_campo_nulo_apaga_so_ele(banco):
    n = _lead()
    comercial.editar_lead(n["id"], {"email": None}, "dimi")
    (c,) = comercial.contatos_da(n["organizacao_id"])
    assert c["email"] is None and c["telefone"] == "(31) 99999-0000" and c["nome"] == "Ana Souza"


def test_editar_lead_de_clinica_nao_renomeia_a_clinica_nem_o_negocio(banco):
    org = comercial.criar_organizacao({"nome": "Clínica Vida"})
    comercial.criar_contato(org["id"], {"nome": "Carla"})
    neg = comercial.criar_negocio(org["id"], {"titulo": "Piloto Vida"}, "dimi")
    comercial.editar_lead(neg["id"], {"nome": "Carla Souza", "telefone": "(31) 98888-0000"}, "dimi")
    assert comercial.obter_organizacao(org["id"])["nome"] == "Clínica Vida"
    assert comercial.obter_negocio(neg["id"])["titulo"] == "Piloto Vida"
    (c,) = comercial.contatos_da(org["id"])
    assert c["nome"] == "Carla Souza" and c["telefone"] == "(31) 98888-0000"


def test_nota_nao_conta_como_contato_na_analise(banco):
    n = _lead(nome="So Nota", telefone=None, email=None)
    _idade(n["id"], 5)
    comercial.registrar_interacao(n["id"], "nota", "Achei no Instagram", "dimi")
    assert [s["nome"] for s in comercial.analise_leads()["sem_contato"]] == ["So Nota"]


def test_rota_editar_lead_parcial_mantem_telefone(logado):
    nid = logado.post("/api/comercial/leads", json={"nome": "Ana", "telefone": "(31) 99999-0000"}).json()["id"]
    assert logado.put(f"/api/comercial/leads/{nid}", json={"cidade": "Contagem"}).status_code == 200
    (l,) = logado.get("/api/comercial/leads").json()
    assert l["telefone"] == "(31) 99999-0000" and l["cidade"] == "Contagem" and l["nome"] == "Ana"
