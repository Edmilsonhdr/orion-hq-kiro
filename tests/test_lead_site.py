"""Lead vindo do formulário da landing (rota pública, sem login).

O visitante deixa nome, e-mail, profissão e, se quiser, WhatsApp. O lead entra na
aba Leads com origem "Landing". E-mail repetido não duplica nem revela nada.
"""

import importlib
import json

import pytest
from fastapi.testclient import TestClient

from _orion import comercial, db

ROTA = "/api/publico/lead"


def _site(**kw):
    campos = {"nome": "Ana Souza", "email": "ana@exemplo.com", "profissao": "Nutricionista", **kw}
    return comercial.criar_lead_site(campos)


# --- módulo ---


def test_lead_do_site_entra_em_lead_com_origem_landing(banco):
    assert _site(telefone="(31) 99999-0000") == "criado"
    (lead,) = comercial.listar_leads()
    assert lead["nome"] == "Ana Souza" and lead["origem"] == "Landing"
    assert lead["responsavel"] == "site"
    (c,) = comercial.contatos_da(lead["organizacao_id"])
    assert c["email"] == "ana@exemplo.com" and c["especialidade"] == "Nutricionista"
    assert c["telefone"] == "(31) 99999-0000"


def test_whatsapp_e_opcional(banco):
    assert _site() == "criado"
    (lead,) = comercial.listar_leads()
    (c,) = comercial.contatos_da(lead["organizacao_id"])
    assert c["telefone"] is None


@pytest.mark.parametrize("campos", [
    {"nome": "  "}, {"email": ""}, {"email": "sem-arroba"}, {"profissao": ""},
    {"profissao": "Astronauta"}, {"telefone": "123"},
])
def test_lead_do_site_invalido_nao_grava(banco, campos):
    with pytest.raises(ValueError):
        _site(**campos)
    assert db.consultar("select id from negocios") == []


def test_email_repetido_nao_duplica(banco):
    assert _site() == "criado"
    assert _site(nome="Outra Pessoa", email="ANA@exemplo.com") == "repetido"
    assert len(db.consultar("select id from negocios")) == 1


def test_mesmo_nome_com_outro_email_vira_lead_novo(banco):
    assert _site() == "criado"
    assert _site(email="ana.outra@exemplo.com") == "criado"
    nomes = sorted(l["nome"] for l in comercial.listar_leads())
    assert nomes == ["Ana Souza", "Ana Souza (ana.outra@exemplo.com)"]


# --- rota ---


@pytest.fixture()
def cliente(monkeypatch, banco):
    monkeypatch.setenv("ORION_SESSION_SECRET", "segredo-de-teste-bem-longo-para-hmac")
    import index

    importlib.reload(index)
    return TestClient(index.app, base_url="http://localhost")


def _enviar(cliente, ip="200.1.1.1", origem="https://orion-copiloto.com.br", **kw):
    corpo = {"nome": "Ana Souza", "email": "ana@exemplo.com", "profissao": "Nutricionista", **kw}
    # A landing manda texto puro (pedido "simples", sem preflight de CORS).
    return cliente.post(ROTA, content=json.dumps(corpo), headers={
        "Content-Type": "text/plain;charset=utf-8", "X-Forwarded-For": ip, "Origin": origem,
    })


def test_rota_publica_cria_lead_sem_login(cliente):
    r = _enviar(cliente)
    assert r.status_code == 201 and r.json() == {"ok": True}
    assert len(comercial.listar_leads()) == 1


def test_rota_libera_a_landing_ler_a_resposta(cliente):
    r = _enviar(cliente)
    assert r.headers["access-control-allow-origin"] == "https://orion-copiloto.com.br"
    r = _enviar(cliente, origem="https://www.orion-copiloto.com.br", email="b@exemplo.com", nome="B")
    assert r.headers["access-control-allow-origin"] == "https://www.orion-copiloto.com.br"


def test_rota_nao_libera_outro_site(cliente):
    r = _enviar(cliente, origem="https://site-estranho.com")
    assert "access-control-allow-origin" not in r.headers


def test_rota_repetido_responde_igual_ao_novo(cliente):
    assert _enviar(cliente).json() == {"ok": True}
    r = _enviar(cliente, nome="Outra")
    assert r.status_code == 201 and r.json() == {"ok": True}
    assert len(comercial.listar_leads()) == 1


def test_rota_invalido_responde_422_em_portugues(cliente):
    r = _enviar(cliente, email="sem-arroba")
    assert r.status_code == 422 and "e-mail" in r.json()["detail"].lower()


def test_rota_corpo_que_nao_e_json(cliente):
    r = cliente.post(ROTA, content="isso não é json", headers={"Content-Type": "text/plain"})
    assert r.status_code == 422


def test_campo_escondido_preenchido_finge_sucesso_e_nao_grava(cliente):
    r = _enviar(cliente, site="http://spam.example")
    assert r.status_code == 201 and r.json() == {"ok": True}
    assert comercial.listar_leads() == []


def test_limite_de_envios_por_ip(cliente):
    for i in range(10):
        assert _enviar(cliente, email=f"p{i}@exemplo.com", nome=f"Pessoa {i}").status_code == 201
    r = _enviar(cliente, email="p10@exemplo.com", nome="Pessoa 10")
    assert r.status_code == 429
    assert _enviar(cliente, ip="200.9.9.9", email="outro@exemplo.com", nome="Outro").status_code == 201
