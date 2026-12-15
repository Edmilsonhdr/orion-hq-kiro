"use client";

// Análise dos leads (aba Leads do Comercial): de onde vêm e quantos avançam, novos por semana e
// quem está sem contato há 3 dias ou mais. Apresentação pura; os números vêm de /comercial/leads/analise.

import Link from "next/link";
import { formatarDia, linkWhatsApp, taxaLeads, type AnaliseLeads as Dados } from "../lib/comercial";
import { nomeUsuario } from "../lib/exibicao";

function Numero({ parte, total }: { parte: number; total: number }) {
  const taxa = taxaLeads(parte, total);
  return (
    <td className="mono">
      {parte}
      {taxa && <span className="texto-secundario"> · {taxa}</span>}
    </td>
  );
}

export default function AnaliseLeads({ dados }: { dados: Dados }) {
  const maiorSemana = Math.max(1, ...dados.por_semana.map((s) => s.total));
  const ultimas4 = dados.por_semana.slice(-4).reduce((soma, s) => soma + s.total, 0);
  const anteriores4 = dados.por_semana.slice(-8, -4).reduce((soma, s) => soma + s.total, 0);
  const totalLeads = dados.por_origem.reduce((soma, o) => soma + o.total, 0);

  return (
    <section className="leads-analise" aria-label="Análise dos leads">
      <div className="painel com-bloco leads-cartao leads-cartao-largo">
        <h3 className="com-grupo-titulo">De onde vêm os leads</h3>
        {totalLeads === 0 ? (
          <p className="texto-secundario">Ainda não há leads para analisar.</p>
        ) : (
          <>
            <table className="leads-tabela">
              <thead>
                <tr>
                  <th>Origem</th>
                  <th>Leads</th>
                  <th>Avançaram</th>
                  <th>Piloto</th>
                  <th>Fecharam</th>
                </tr>
              </thead>
              <tbody>
                {dados.por_origem.map((o) => (
                  <tr key={o.origem}>
                    <td>{o.origem}</td>
                    <td className="mono">{o.total}</td>
                    <Numero parte={o.avancaram} total={o.total} />
                    <Numero parte={o.pilotos} total={o.total} />
                    <Numero parte={o.ganhos} total={o.total} />
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="texto-secundario leads-nota">
              Avançaram = saíram de Lead. O percentual só aparece a partir de 5 leads na mesma origem.
            </p>
          </>
        )}
      </div>

      <div className="painel com-bloco leads-cartao">
        <h3 className="com-grupo-titulo">Novos por semana</h3>
        <p className="leads-destaque">
          <strong className="mono">{ultimas4}</strong>{" "}
          <span className="texto-secundario">
            nas últimas 4 semanas
            {anteriores4 > 0 || ultimas4 > 0 ? ` (antes: ${anteriores4})` : ""}
          </span>
        </p>
        <div className="leads-barras" role="img" aria-label="Leads novos por semana nas últimas 12 semanas">
          {dados.por_semana.map((s) => (
            <div key={s.semana} className="leads-barra" title={`Semana de ${formatarDia(s.semana)}: ${s.total}`}>
              <span className="leads-barra-valor mono">{s.total > 0 ? s.total : ""}</span>
              <span className="leads-barra-coluna" style={{ height: `${(s.total / maiorSemana) * 100}%` }} />
            </div>
          ))}
        </div>
        <div className="leads-barras-legenda texto-secundario mono">
          <span>{dados.por_semana[0] ? formatarDia(dados.por_semana[0].semana) : ""}</span>
          <span>esta semana</span>
        </div>
      </div>

      <div className="painel com-bloco leads-cartao">
        <h3 className="com-grupo-titulo">
          Sem contato há 3 dias ou mais <span className="mono texto-secundario">{dados.sem_contato.length}</span>
        </h3>
        {dados.sem_contato.length === 0 ? (
          <p className="texto-secundario">Ninguém esfriando. Todo lead com mais de 3 dias já teve contato.</p>
        ) : (
          <ul className="leads-frios">
            {dados.sem_contato.map((l) => {
              const wa = linkWhatsApp(l.telefone);
              return (
                <li key={l.id}>
                  <div>
                    <Link href={`/comercial/negocios/${l.id}`} className="com-item-titulo">
                      {l.nome}
                    </Link>
                    <div className="texto-secundario">
                      {l.dias} dias · {nomeUsuario(l.responsavel)}
                    </div>
                  </div>
                  {wa && (
                    <a className="botao" href={wa} target="_blank" rel="noopener noreferrer">
                      WhatsApp
                    </a>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </section>
  );
}
