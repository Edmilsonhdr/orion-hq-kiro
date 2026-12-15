"use client";

// Negócio: dados, mudança de etapa, histórico e registro de interações (spec comercial, Requirement 5.5).

import MetricasPiloto from "../../../../../components/MetricasPiloto";
import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import Modal from "../../../../../components/Modal";
import MensagensModelo from "../../../../../components/MensagensModelo";
import ContatoRapido from "../../../../../components/ContatoRapido";
import ChecklistPiloto from "../../../../../components/ChecklistPiloto";
import Anexos from "../../../../../components/Anexos";
import TarefasRelacionadas from "../../../../../components/TarefasRelacionadas";
import NegocioForm, { type DadosNegocio } from "../../../../../components/NegocioForm";
import LeadForm from "../../../../../components/LeadForm";
import { ErroApi, atualizar, enviar, excluir as excluirApi, obter } from "../../../../../lib/api";
import {
  ETAPAS,
  ROTULO_ETAPA,
  ROTULO_INTERACAO,
  formatarDia,
  formatarReais,
  hojeISO,
  linkInstagram,
  linkWhatsApp,
  situacaoPasso,
  type Etapa,
  type NegocioDetalhe,
} from "../../../../../lib/comercial";
import { formatarData } from "../../../../../lib/docs";
import { nomeUsuario } from "../../../../../lib/exibicao";

// Trilha de etapas no topo (Perdido fica fora, num link próprio).
const ETAPAS_TRILHA = ["lead", "contato", "demonstracao", "piloto", "proposta", "ganho"] as const;

function iniciais(nome: string): string {
  const partes = nome.trim().split(/\s+/).filter(Boolean);
  return ((partes[0]?.[0] ?? "") + (partes.length > 1 ? partes[partes.length - 1][0] : "")).toUpperCase() || "?";
}

// "Uso do piloto" só faz sentido do piloto em diante.
const ETAPAS_COM_PILOTO: string[] = ["piloto", "proposta", "ganho"];

export default function NegocioPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [n, setN] = useState<NegocioDetalhe | null>(null);
  const [naoEncontrado, setNaoEncontrado] = useState(false);
  const [usuario, setUsuario] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [editando, setEditando] = useState(false);
  const [editandoContato, setEditandoContato] = useState(false);
  const [perdendo, setPerdendo] = useState(false);
  const [motivo, setMotivo] = useState("");


  const carregar = useCallback(async () => {
    try {
      setN(await obter<NegocioDetalhe>(`/comercial/negocios/${id}`));
      setErro(null);
    } catch (e) {
      if (e instanceof ErroApi && e.status === 404) setNaoEncontrado(true);
      else setErro(e instanceof Error ? e.message : "Erro ao carregar o negócio.");
    }
  }, [id]);

  useEffect(() => {
    obter<{ usuario: string }>("/me").then((m) => setUsuario(m.usuario)).catch(() => {});
  }, []);

  useEffect(() => {
    carregar();
  }, [carregar]);

  async function mover(etapa: Etapa, motivoPerda?: string) {
    if (etapa === "perdido" && !motivoPerda) {
      setMotivo("");
      setPerdendo(true);
      return;
    }
    try {
      await enviar(`/comercial/negocios/${id}/etapa`, { etapa, motivo_perda: motivoPerda ?? null });
      setPerdendo(false);
      await carregar();
    } catch (e) {
      setErro(e instanceof Error ? e.message : "Não foi possível mudar a etapa.");
    }
  }

  async function salvarEdicao(dados: DadosNegocio) {
    await atualizar(`/comercial/negocios/${id}`, dados);
    setEditando(false);
    await carregar();
  }



  async function excluir(interacaoId: number) {
    if (!window.confirm("Excluir esta anotação?")) return;
    try {
      await fetch(`/api/comercial/interacoes/${interacaoId}`, { method: "DELETE" });
      await carregar();
    } catch {
      setErro("Não foi possível excluir.");
    }
  }

  if (naoEncontrado)
    return (
      <div className="docs-pagina">
        <p>Negócio não encontrado.</p>
        <Link href="/comercial">← Voltar ao Comercial</Link>
      </div>
    );
  if (!n)
    return (
      <div className="docs-pagina">
        {erro ? <p role="alert" className="com-erro">{erro}</p> : <p className="texto-secundario">Carregando…</p>}
      </div>
    );

  async function excluirNegocio() {
    if (!window.confirm("Excluir este negócio? Anotações, checklist e métricas dele também serão apagados.")) return;
    try {
      await excluirApi(`/comercial/negocios/${id}`);
      router.push("/comercial");
    } catch {
      setErro("Não foi possível excluir o negócio.");
    }
  }

  const principal = n.contatos[0] ?? null;
  const wa = linkWhatsApp(principal?.telefone);
  const ig = linkInstagram(principal?.instagram);
  const situacao = situacaoPasso(n.proximo_passo_em, hojeISO());
  const posicao = ETAPAS_TRILHA.indexOf(n.etapa as (typeof ETAPAS_TRILHA)[number]);
  const fechado = n.etapa === "ganho" || n.etapa === "perdido";

  return (
    <div className="docs-pagina neg-pagina">
      <nav className="doc-migalhas" aria-label="Você está em">
        <Link href="/comercial">Comercial</Link> <span aria-hidden="true">/</span>{" "}
        <Link href={`/comercial/organizacoes/${n.organizacao_id}`}>{n.organizacao_nome}</Link>
      </nav>

      {erro && <p role="alert" className="com-erro">{erro}</p>}

      <section className="painel neg-hero" aria-label="Resumo do negócio">
        <div className="neg-hero-topo">
          <span className="neg-avatar" aria-hidden="true">{iniciais(n.titulo)}</span>
          <div className="neg-hero-nome">
            <h1>{n.titulo}</h1>
            <p>
              {[principal?.especialidade, n.organizacao_cidade].filter(Boolean).join(" · ") || "Sem especialização"}
              <span className={`neg-etiqueta etapa-${n.etapa}`}>{ROTULO_ETAPA[n.etapa]}</span>
            </p>
          </div>
          <div className="neg-hero-acoes">
            {wa && (
              <a className="neg-acao neg-acao-whats" href={wa} target="_blank" rel="noopener noreferrer">
                WhatsApp
              </a>
            )}
            {ig && (
              <a className="neg-acao" href={ig} target="_blank" rel="noopener noreferrer">
                Instagram
              </a>
            )}
            {principal?.email && (
              <a className="neg-acao" href={`mailto:${principal.email}`}>
                E-mail
              </a>
            )}
            <button type="button" className="neg-acao" onClick={() => setEditando(true)}>
              Editar
            </button>
            <button type="button" className="neg-acao-perigo" onClick={excluirNegocio}>
              Excluir
            </button>
          </div>
        </div>

        <ol className="neg-etapas" aria-label="Etapa do negócio">
          {ETAPAS_TRILHA.map((e, i) => {
            const estado = posicao < 0 ? "futura" : i < posicao ? "feita" : i === posicao ? "atual" : "futura";
            return (
              <li key={e} className={`neg-etapa ${estado}`}>
                <button
                  type="button"
                  onClick={() => e !== n.etapa && mover(e)}
                  aria-current={estado === "atual" ? "step" : undefined}
                  title={e === n.etapa ? "Etapa atual" : `Mover para ${ROTULO_ETAPA[e]}`}
                >
                  <span className="neg-etapa-num">{i + 1}</span>
                  {ROTULO_ETAPA[e]}
                </button>
              </li>
            );
          })}
        </ol>
        <div className="neg-etapas-rodape">
          {n.etapa === "perdido" ? (
            <span className="neg-perdido">
              Perdido{n.fechado_em ? ` em ${formatarDia(n.fechado_em)}` : ""}
              {n.motivo_perda ? `: ${n.motivo_perda}` : ""}
            </span>
          ) : (
            <span className="texto-secundario">Clique numa etapa para mover o negócio.</span>
          )}
          {n.etapa !== "perdido" && (
            <button type="button" className="neg-link-perigo" onClick={() => mover("perdido")}>
              Marcar como perdido
            </button>
          )}
        </div>

        <div className="neg-fatos">
          <div className={`neg-fato passo-${fechado ? "ok" : situacao}`}>
            <span>Próximo passo</span>
            <strong>
              {fechado ? "—" : n.proximo_passo ?? "Não definido"}
              {!fechado && n.proximo_passo_em && <em className="mono"> · {formatarDia(n.proximo_passo_em)}</em>}
            </strong>
          </div>
          <div className="neg-fato">
            <span>Responsável</span>
            <strong>{nomeUsuario(n.responsavel)}</strong>
          </div>
          <div className="neg-fato">
            <span>Origem</span>
            <strong>{n.origem ?? "—"}</strong>
          </div>
          <div className="neg-fato">
            <span>Valor mensal</span>
            <strong className="mono">{n.valor_mensal ? formatarReais(n.valor_mensal) : "—"}</strong>
          </div>
        </div>
      </section>

      <div className="neg-colunas">
        <div className="neg-coluna">
          <section className="painel com-bloco neg-atividade" aria-label="Atividade">
            <h2 className="neg-titulo">Atividade</h2>
            <ContatoRapido negocio={n} contatos={n.contatos} onMudou={carregar} />
            <ol className="neg-linha-tempo">
              {n.interacoes.length === 0 && <li className="texto-secundario">Nada registrado ainda.</li>}
              {n.interacoes.map((i) => {
                const sistema = i.tipo === "etapa" || i.tipo === "alteracao";
                return (
                  <li key={i.id} className={`neg-evento tipo-${i.tipo}${sistema ? " sistema" : ""}`}>
                    <span className="neg-evento-ponto" aria-hidden="true" />
                    <div className="neg-evento-corpo">
                      <div className="neg-evento-topo">
                        <strong>{ROTULO_INTERACAO[i.tipo] ?? i.tipo}</strong>
                        <span className="texto-secundario">
                          {formatarData(i.ocorrida_em)} · {nomeUsuario(i.autor)}
                        </span>
                        {!sistema && (
                          <button type="button" className="neg-link-perigo" onClick={() => excluir(i.id)} aria-label="Excluir anotação">
                            Excluir
                          </button>
                        )}
                      </div>
                      <p>{i.resumo}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          </section>

          {n.etapa === "piloto" && (
            <ChecklistPiloto
              key={n.etapa_desde}
              negocioId={n.id}
              diasNoPiloto={Math.max(0, Math.floor((Date.now() - new Date(n.etapa_desde).getTime()) / 86400000))}
            />
          )}

          <MensagensModelo negocio={n} contatos={n.contatos} usuario={usuario} />
        </div>

        <div className="neg-coluna">
          <section className="painel com-bloco">
            <div className="neg-titulo-linha">
              <h2 className="neg-titulo">Sobre</h2>
              <button type="button" className="neg-link" onClick={() => setEditandoContato(true)}>
                Editar contato
              </button>
            </div>
            {n.contatos.length === 0 ? (
              <p className="texto-secundario">
                Nenhum contato. Adicione na <Link href={`/comercial/organizacoes/${n.organizacao_id}`}>organização</Link>.
              </p>
            ) : (
              n.contatos.map((c) => (
                <dl key={c.id} className="neg-sobre">
                  {n.contatos.length > 1 && (
                    <>
                      <dt>Contato</dt>
                      <dd>{c.nome}</dd>
                    </>
                  )}
                  <dt>Telefone</dt>
                  <dd className="mono">
                    {c.telefone ?? <span className="neg-vazio">—</span>}
                    {c.telefone && !linkWhatsApp(c.telefone) && <small className="neg-dica">sem DDD, WhatsApp indisponível</small>}
                  </dd>
                  <dt>E-mail</dt>
                  <dd>{c.email ?? <span className="neg-vazio">—</span>}</dd>
                  <dt>Instagram</dt>
                  <dd>{c.instagram ? `@${c.instagram}` : <span className="neg-vazio">—</span>}</dd>
                  <dt>Especialização</dt>
                  <dd>{c.especialidade ?? <span className="neg-vazio">—</span>}</dd>
                  {c.cargo && (
                    <>
                      <dt>Cargo</dt>
                      <dd>{c.cargo}</dd>
                    </>
                  )}
                </dl>
              ))
            )}
            <dl className="neg-sobre">
              <dt>Cidade</dt>
              <dd>{n.organizacao_cidade ?? <span className="neg-vazio">—</span>}</dd>
            </dl>
            <h3 className="neg-subtitulo-secao">Negócio</h3>
            <dl className="neg-sobre">
              <dt>Pacientes/alunos</dt>
              <dd>{n.pacientes_ativos ?? <span className="neg-vazio">—</span>}</dd>
              <dt>Pacote</dt>
              <dd>
                {n.plano_interesse ? (n.plano_interesse === "essencial" ? "Essencial" : "Completo") : <span className="neg-vazio">—</span>}
              </dd>
              <dt>Usa hoje</dt>
              <dd>{n.usa_hoje ?? <span className="neg-vazio">—</span>}</dd>
            </dl>
          </section>

          <TarefasRelacionadas entidade="negocio" id={n.id} />

          {ETAPAS_COM_PILOTO.includes(n.etapa) && <MetricasPiloto negocioId={n.id} />}

          <Anexos entidade="negocio" id={n.id} />
        </div>
      </div>

      <Modal titulo="Editar contato" aberto={editandoContato} onFechar={() => setEditandoContato(false)}>
        {editandoContato && (
          <LeadForm
            lead={{
              id: n.id,
              organizacao_id: n.organizacao_id,
              titulo: n.titulo,
              responsavel: n.responsavel,
              criado_em: n.criado_em,
              nome: principal?.nome ?? n.titulo,
              especialidade: principal?.especialidade ?? null,
              telefone: principal?.telefone ?? null,
              email: principal?.email ?? null,
              instagram: principal?.instagram ?? null,
              cidade: n.organizacao_cidade ?? null,
              origem: n.origem,
              contato_id: principal?.id ?? null,
            }}
            onSalvo={async () => {
              setEditandoContato(false);
              await carregar();
            }}
            onCancelar={() => setEditandoContato(false)}
          />
        )}
      </Modal>

      <Modal titulo="Editar negócio" aberto={editando} onFechar={() => setEditando(false)}>
        <NegocioForm inicial={n} onSalvar={salvarEdicao} onCancelar={() => setEditando(false)} />
      </Modal>

      <Modal titulo="Marcar como perdido" aberto={perdendo} onFechar={() => setPerdendo(false)}>
        <form
          className="com-form"
          onSubmit={(e) => {
            e.preventDefault();
            mover("perdido", motivo.trim());
          }}
        >
          <div className="com-campo">
            <label htmlFor="motivo">Motivo da perda</label>
            <input id="motivo" value={motivo} onChange={(e) => setMotivo(e.target.value)} required maxLength={500} autoFocus />
          </div>
          <div className="com-acoes">
            <button type="button" className="botao" onClick={() => setPerdendo(false)}>Cancelar</button>
            <button type="submit" className="botao botao-destaque">Confirmar</button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
