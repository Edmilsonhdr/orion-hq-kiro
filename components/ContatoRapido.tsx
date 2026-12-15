"use client";

// "Falei com o contato": registra a interação com um clique (texto padrão ou o que a pessoa digitou)
// e logo sugere o próximo passo conforme a etapa. Escolher a sugestão grava o passo e a data no negócio.

import { useState } from "react";
import { atualizar, enviar } from "../lib/api";
import {
  ROTULO_INTERACAO,
  formatarDia,
  hojeISO,
  resumoRapido,
  somarDias,
  sugerirProximosPassos,
  type Contato,
  type Negocio,
} from "../lib/comercial";

const TIPOS = ["ligacao", "whatsapp", "email", "reuniao", "nota"] as const;
const ROTULO_BOTAO: Record<(typeof TIPOS)[number], string> = {
  ligacao: "Liguei",
  whatsapp: "Falei no WhatsApp",
  email: "Mandei e-mail",
  reuniao: "Tivemos reunião",
  nota: "Só anotar",
};

type Props = {
  negocio: Negocio;
  contatos: Contato[];
  onMudou: () => Promise<void> | void;
};

export default function ContatoRapido({ negocio, contatos, onMudou }: Props) {
  const [contatoId, setContatoId] = useState<number | null>(contatos[0]?.id ?? null);
  const [nota, setNota] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [feito, setFeito] = useState<{ tipo: string } | null>(null);
  const [passoDefinido, setPassoDefinido] = useState<string | null>(null);

  const fechado = negocio.etapa === "ganho" || negocio.etapa === "perdido";
  const contato = contatos.find((c) => c.id === contatoId) ?? null;

  async function registrar(tipo: (typeof TIPOS)[number]) {
    if (ocupado) return;
    if (tipo === "nota" && !nota.trim()) {
      setErro("Escreva a anotação antes de salvar.");
      return;
    }
    setOcupado(true);
    setErro(null);
    setPassoDefinido(null);
    try {
      const resumo = nota.trim() || resumoRapido(tipo, contato?.nome ?? null);
      await enviar(`/comercial/negocios/${negocio.id}/interacoes`, { tipo, resumo });
      setNota("");
      setFeito(tipo === "nota" ? null : { tipo });
      await onMudou();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível registrar.");
    } finally {
      setOcupado(false);
    }
  }

  async function definirPasso(texto: string, dias: number) {
    if (ocupado) return;
    setOcupado(true);
    setErro(null);
    try {
      const data = somarDias(hojeISO(), dias);
      await atualizar(`/comercial/negocios/${negocio.id}`, { proximo_passo: texto, proximo_passo_em: data });
      setPassoDefinido(`${texto} · ${formatarDia(data)}`);
      setFeito(null);
      await onMudou();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível definir o próximo passo.");
    } finally {
      setOcupado(false);
    }
  }

  return (
    <div className="neg-registro" aria-label="Registrar contato">
      {contatos.length > 1 && (
        <select aria-label="Com quem" value={contatoId ?? ""} onChange={(e) => setContatoId(Number(e.target.value))}>
          {contatos.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nome}
            </option>
          ))}
        </select>
      )}
      <textarea
        className="neg-registro-texto"
        aria-label="O que aconteceu"
        placeholder="O que aconteceu? O que foi combinado? (sem dados de saúde de pessoas)"
        rows={2}
        value={nota}
        maxLength={5000}
        onChange={(e) => setNota(e.target.value)}
      />
      <div className="neg-registro-botoes">
        {TIPOS.map((t) => (
          <button
            key={t}
            type="button"
            className={t === "nota" ? "neg-acao-neutra" : t === "whatsapp" ? "neg-acao neg-acao-whats" : "neg-acao"}
            disabled={ocupado}
            onClick={() => registrar(t)}
          >
            {ROTULO_BOTAO[t]}
          </button>
        ))}
      </div>

      {erro && (
        <p role="alert" className="com-erro">
          {erro}
        </p>
      )}

      <div aria-live="polite">
        {feito && !fechado && (
          <div className="neg-sugestoes">
            <p className="texto-secundario" style={{ margin: "8px 0 6px" }}>
              {ROTULO_INTERACAO[feito.tipo]} registrada. Qual o próximo passo?
            </p>
            <div className="neg-registro-botoes">
              {sugerirProximosPassos(negocio.etapa, feito.tipo).map((s) => (
                <button key={s.texto} type="button" className="neg-acao-forte" disabled={ocupado} onClick={() => definirPasso(s.texto, s.dias)}>
                  {s.texto} · {s.dias === 1 ? "amanhã" : `em ${s.dias} dias`}
                </button>
              ))}
              <button type="button" className="neg-acao-neutra" onClick={() => setFeito(null)}>
                Deixar como está
              </button>
            </div>
          </div>
        )}
        {feito && fechado && <p className="texto-secundario">{ROTULO_INTERACAO[feito.tipo]} registrada.</p>}
        {passoDefinido && <p className="texto-secundario">Próximo passo definido: {passoDefinido}.</p>}
      </div>
    </div>
  );
}
