"use client";

// Formulário do lead (Novo lead e Editar lead): telefone com máscara, validação enquanto digita,
// completar e corrigir e-mail, sugestões de especialização. O servidor valida de novo.

import { useEffect, useRef, useState, type ReactNode } from "react";
import { atualizar, enviar } from "../lib/api";
import {
  ESPECIALIDADES_LEAD,
  ORIGENS_LEAD,
  completarEmail,
  mascaraTelefone,
  sugerirEmail,
  validarLead,
  type Lead,
} from "../lib/comercial";

function Campo({
  id,
  rotulo,
  obrigatorio,
  erro,
  dica,
  valido,
  children,
}: {
  id: string;
  rotulo: string;
  obrigatorio?: boolean;
  erro?: string;
  dica?: string;
  valido?: boolean;
  children: ReactNode;
}) {
  return (
    <div className={`lead-campo${erro ? " com-erro-campo" : ""}${valido ? " valido" : ""}`}>
      <label htmlFor={id}>
        {rotulo}
        {obrigatorio && <span className="lead-obrigatorio" aria-hidden="true"> *</span>}
      </label>
      {children}
      {erro ? (
        <span id={`${id}-erro`} className="lead-erro" role="alert">
          {erro}
        </span>
      ) : (
        dica && <span className="lead-dica">{dica}</span>
      )}
    </div>
  );
}

export default function LeadForm({
  lead,
  onSalvo,
  onCancelar,
}: {
  lead?: Lead;
  onSalvo: () => Promise<void>;
  onCancelar: () => void;
}) {
  const [nome, setNome] = useState(lead?.nome ?? "");
  const [especialidade, setEspecialidade] = useState(lead?.especialidade ?? "");
  const [telefone, setTelefone] = useState(mascaraTelefone(lead?.telefone ?? ""));
  const [email, setEmail] = useState(lead?.email ?? "");
  const [instagram, setInstagram] = useState(lead?.instagram ?? "");
  const [cidade, setCidade] = useState(lead?.cidade ?? "");
  const [origem, setOrigem] = useState(lead?.origem ?? "");
  const [tentou, setTentou] = useState(false);
  const [tocados, setTocados] = useState<Record<string, boolean>>({});
  const [erro, setErro] = useState<string | null>(null);
  const [salvando, setSalvando] = useState(false);

  const pausas = useRef<Record<string, ReturnType<typeof setTimeout>>>({});
  useEffect(() => () => Object.values(pausas.current).forEach(clearTimeout), []);

  const erros = validarLead({ nome, telefone, email, especialidade, cidade });
  type CampoLead = keyof typeof erros;
  const mostrar = (campo: CampoLead) => {
    // Enquanto há provedores para completar o e-mail, a pessoa ainda está digitando: não acusa erro.
    if (campo === "email" && !tentou && completarEmail(email.trim()).length > 0) return undefined;
    return tentou || tocados[campo] ? erros[campo] : undefined;
  };
  const tocar = (campo: string) => setTocados((t) => ({ ...t, [campo]: true }));
  // Valida enquanto digita: depois de uma pausa curta, sem esperar sair do campo.
  const digitando = (campo: string) => {
    clearTimeout(pausas.current[campo]);
    pausas.current[campo] = setTimeout(() => tocar(campo), 700);
  };
  const completar = completarEmail(email.trim());
  const correcao = sugerirEmail(email.trim());
  const telefoneOk = !!telefone && !erros.telefone && telefone.replace(/\D/g, "").length >= 10;
  const emailOk = !!email.trim() && !erros.email && !correcao;

  return (
    <form
      className="lead-form"
      noValidate
      onSubmit={async (e) => {
        e.preventDefault();
        setTentou(true);
        const primeiro = (["nome", "especialidade", "cidade", "telefone", "email"] as const).find((c) => erros[c]);
        if (primeiro) {
          const ids = { nome: "ln-nome", especialidade: "ln-esp", cidade: "ln-cidade", telefone: "ln-tel", email: "ln-email" };
          document.getElementById(ids[primeiro])?.focus();
          return;
        }
        setSalvando(true);
        setErro(null);
        const dados = {
          nome: nome.trim(),
          especialidade: especialidade.trim() || null,
          telefone: telefone.trim() || null,
          email: email.trim() || null,
          instagram: instagram.trim() || null,
          cidade: cidade.trim() || null,
          origem: origem.trim() || null,
        };
        try {
          if (lead) await atualizar(`/comercial/leads/${lead.id}`, dados);
          else await enviar("/comercial/leads", dados);
          await onSalvo();
        } catch (e2) {
          setErro(e2 instanceof Error ? e2.message : "Não foi possível salvar o lead.");
        } finally {
          setSalvando(false);
        }
      }}
    >
      <Campo id="ln-nome" rotulo="Nome" obrigatorio erro={mostrar("nome")}>
        <input
          id="ln-nome"
          value={nome}
          onChange={(e) => setNome(e.target.value)}
          onBlur={() => tocar("nome")}
          maxLength={200}
          autoComplete="name"
          placeholder="Nome da nutricionista"
          aria-invalid={!!mostrar("nome")}
          aria-describedby={mostrar("nome") ? "ln-nome-erro" : undefined}
          autoFocus
        />
      </Campo>

      <div className="lead-linha">
        <Campo id="ln-esp" rotulo="Especialização" erro={mostrar("especialidade")}>
          <input
            id="ln-esp"
            value={especialidade}
            onChange={(e) => {
              setEspecialidade(e.target.value);
              digitando("especialidade");
            }}
            onBlur={() => tocar("especialidade")}
            maxLength={100}
            placeholder="Ex.: nutrição esportiva"
            aria-invalid={!!mostrar("especialidade")}
          />
        </Campo>
        <Campo id="ln-cidade" rotulo="Cidade" erro={mostrar("cidade")}>
          <input
            id="ln-cidade"
            value={cidade}
            onChange={(e) => {
              setCidade(e.target.value);
              digitando("cidade");
            }}
            onBlur={() => tocar("cidade")}
            maxLength={100}
            autoComplete="address-level2"
            placeholder="Ex.: Belo Horizonte"
            aria-invalid={!!mostrar("cidade")}
          />
        </Campo>
      </div>
      {!especialidade.trim() && (
        <div className="lead-sugestoes" aria-label="Especializações comuns">
          {ESPECIALIDADES_LEAD.map((e) => (
            <button key={e} type="button" className="lead-chip" onClick={() => setEspecialidade(e)}>
              {e}
            </button>
          ))}
        </div>
      )}

      <div className="lead-linha">
        <Campo id="ln-tel" rotulo="WhatsApp" erro={mostrar("telefone")} dica="Com DDD. Só números." valido={telefoneOk}>
          <input
            id="ln-tel"
            type="tel"
            inputMode="numeric"
            autoComplete="tel-national"
            value={telefone}
            onChange={(e) => {
              setTelefone(mascaraTelefone(e.target.value));
              digitando("telefone");
            }}
            onBlur={() => tocar("telefone")}
            placeholder="(31) 99999-9999"
            aria-invalid={!!mostrar("telefone")}
            aria-describedby={mostrar("telefone") ? "ln-tel-erro" : undefined}
          />
        </Campo>
        <Campo id="ln-email" rotulo="E-mail" erro={mostrar("email")} valido={emailOk}>
          <input
            id="ln-email"
            type="email"
            inputMode="email"
            autoComplete="email"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value.replace(/\s/g, "").toLowerCase());
              digitando("email");
            }}
            onBlur={() => tocar("email")}
            maxLength={200}
            placeholder="nome@exemplo.com"
            aria-invalid={!!mostrar("email")}
            aria-describedby={mostrar("email") ? "ln-email-erro" : undefined}
          />
          {completar.length > 0 && (
            <div className="lead-sugestoes" aria-label="Completar e-mail">
              {completar.slice(0, 4).map((c) => (
                <button key={c} type="button" className="lead-chip" onClick={() => { setEmail(c); tocar("email"); }}>
                  @{c.split("@")[1]}
                </button>
              ))}
            </div>
          )}
          {correcao && (
            <p className="lead-correcao">
              Você quis dizer <strong>{correcao}</strong>?{" "}
              <button type="button" className="lead-link" onClick={() => setEmail(correcao)}>
                Usar
              </button>
            </p>
          )}
        </Campo>
      </div>

      <Campo id="ln-insta" rotulo="Instagram" dica="Pode colar o link do perfil.">
        <div className="lead-prefixo">
          <span aria-hidden="true">@</span>
          <input
            id="ln-insta"
            value={instagram}
            onChange={(e) => setInstagram(e.target.value.replace(/\s/g, "").replace(/^@+/, ""))}
            maxLength={100}
            autoCapitalize="none"
            placeholder="usuario"
          />
        </div>
      </Campo>

      <fieldset className="lead-origem">
        <legend>Como chegou</legend>
        <div className="lead-origem-opcoes">
          {ORIGENS_LEAD.map((o) => (
            <button
              key={o}
              type="button"
              className={origem === o ? "lead-chip ativo" : "lead-chip"}
              aria-pressed={origem === o}
              onClick={() => setOrigem(origem === o ? "" : o)}
            >
              {o}
            </button>
          ))}
        </div>
      </fieldset>

      {erro && (
        <p role="alert" className="lead-erro-geral">
          {erro}
        </p>
      )}

      <div className="lead-rodape">
        <span className="lead-dica">{lead ? "" : "Entra na etapa Lead, com você como responsável."}</span>
        <div className="lead-botoes">
          <button type="button" className="lead-botao-neutro" onClick={onCancelar}>
            Cancelar
          </button>
          <button type="submit" className="lead-botao-forte" disabled={salvando}>
            {salvando ? "Salvando…" : lead ? "Salvar alterações" : "Cadastrar lead"}
          </button>
        </div>
      </div>
    </form>
  );
}
