/**
 * Interface languages. English is the source dictionary; every other language must define the same keys
 * (TypeScript fails the build when one is missing). Placeholders use {name} and are filled by ``t``.
 *
 * The choice is kept in localStorage. Without a saved choice the browser language decides
 * (Portuguese browsers get pt-BR, everything else English).
 */
import { useSyncExternalStore } from "react";

const en = {
  "common.loading": "Loading…",
  "common.save": "Save",
  "common.saved": "Saved.",
  "common.edit": "Edit",
  "common.view": "View",
  "common.delete": "Delete",
  "common.close": "Close",
  "common.choose": "Choose…",
  "common.deleted": "(deleted)",
  "common.genericError": "Something went wrong",

  "lang.label": "Language",

  "nav.main": "Main",
  "nav.dashboard": "Dashboard",
  "nav.recipients": "Recipients",
  "nav.segments": "Segments",
  "nav.templates": "Templates",
  "nav.campaigns": "Campaigns",
  "nav.content": "Weekly content",
  "nav.runs": "Runs",
  "nav.settings": "Settings",
  "nav.users": "Users",
  "nav.audit": "Audit log",
  "nav.account": "Account",
  "nav.signOut": "Sign out",

  "role.admin": "admin",
  "role.operator": "operator",
  "type.client": "Client",
  "type.prospect": "Prospect",
  "type.clients": "Clients",
  "type.prospects": "Prospects",

  "day.0": "Monday",
  "day.1": "Tuesday",
  "day.2": "Wednesday",
  "day.3": "Thursday",
  "day.4": "Friday",
  "day.5": "Saturday",
  "day.6": "Sunday",

  "status.active": "active",
  "status.inactive": "inactive",
  "status.paused": "paused",
  "status.unsubscribed": "unsubscribed",
  "status.bounced": "bounced",
  "status.scheduled": "scheduled",
  "status.generating": "generating",
  "status.awaiting_approval": "awaiting approval",
  "status.sending": "sending",
  "status.completed": "completed",
  "status.failed": "failed",
  "status.skipped": "skipped",
  "status.missed": "missed",
  "status.pending": "pending",
  "status.draft": "draft",
  "status.approved": "approved",
  "status.sent": "sent",
  "status.rejected": "rejected",
  "status.frozen": "frozen",

  "col.campaign": "Campaign",
  "col.week": "Week",
  "col.status": "Status",
  "col.sent": "Sent",
  "col.failed": "Failed",
  "col.email": "Email",
  "col.name": "Name",
  "col.type": "Type",
  "col.fields": "Fields",
  "col.reason": "Reason",
  "col.filter": "Filter",
  "col.version": "Version",
  "col.scheduled": "Scheduled",
  "col.note": "Note",

  "filter.type": "Type filter",
  "filter.status": "Status filter",
  "filter.messageStatus": "Message status filter",
  "filter.allTypes": "All types",
  "filter.allStatuses": "All statuses",

  "login.email": "Email",
  "login.password": "Password",
  "login.submit": "Sign in",
  "login.invalid": "Wrong email or password.",
  "login.tooMany": "Too many failed attempts. Try again in 15 minutes.",
  "login.failed": "Sign-in failed",

  "password.forced": "You must choose a new password before continuing.",
  "password.current": "Current password",
  "password.new": "New password",
  "password.newHint": "At least 10 characters",
  "password.changed": "Password changed.",
  "password.submit": "Change password",

  "dashboard.attention": "Needs attention",
  "dashboard.nothing": "Nothing needs attention.",
  "dashboard.recentRuns": "Recent runs",

  "recipients.new": "New recipient",
  "recipients.edit": "Edit recipient",
  "recipients.import": "Import CSV",
  "recipients.search": "Search name or email",
  "recipients.fields": "Custom fields",
  "recipients.fieldsHint": "One per line as name=value, for example products=coffee, trade_lane=Santos-Rotterdam",
  "recipients.confirmDelete": "Delete {email}?",
  "recipients.count": "{count} recipient(s)",

  "import.title": "Import recipients from CSV",
  "import.help":
    "Columns: email (required), name, type (client or prospect). Any other column becomes a custom field. People who unsubscribed or bounced stay excluded.",
  "import.file": "CSV file",
  "import.submit": "Import",
  "import.failed": "Import failed",
  "import.summary": "{created} created, {updated} updated, {rejected} rejected",
  "import.row": "Row",

  "segments.new": "New segment",
  "segments.edit": "Edit segment",
  "segments.recipientType": "Recipient type",
  "segments.both": "Clients and prospects",
  "segments.clientsOnly": "Clients only",
  "segments.prospectsOnly": "Prospects only",
  "segments.fieldFilters": "Custom field filters",
  "segments.fieldFiltersHint": "One per line as name=value. A recipient must match every line.",
  "segments.activeRecipients": "Active recipients",
  "segments.confirmDelete": "Delete segment {name}?",

  "templates.new": "New template",
  "templates.edit": "Edit template",
  "templates.prefix": "Subject prefix",
  "templates.prefixHint": "Optional text placed before the subject the agent writes",
  "templates.frame": "HTML frame",
  "templates.frameHint":
    "Must contain {{ agent.body }} and {{ unsubscribe_url }}. Other placeholders: {{ recipient.name }}, {{ recipient.<field> }}, {{ content.<name> }}.",
  "templates.preview": "Preview",
  "templates.bodyPlaceholder": "The email body written by the AI agent appears here.",
  "templates.check": "Check template",
  "templates.confirmDelete": "Delete template {name}?",

  "campaigns.new": "New campaign",
  "campaigns.edit": "Edit campaign",
  "campaigns.template": "Template",
  "campaigns.segment": "Segment",
  "campaigns.weekday": "Day of the week",
  "campaigns.time": "Time",
  "campaigns.timezone": "Time zone",
  "campaigns.timezoneHint": "IANA name, for example America/Sao_Paulo",
  "campaigns.reuse": "Reuse the last week's content when this week has none",
  "campaigns.agent": "AI agent",
  "campaigns.roleName": "Role name",
  "campaigns.language": "Email language",
  "campaigns.languageHint": "The language the agent writes the emails in, for example Brazilian Portuguese",
  "campaigns.tone": "Tone",
  "campaigns.maxLength": "Maximum body length (characters)",
  "campaigns.instructions": "Role instructions",
  "campaigns.instructionsHint":
    "Leave empty for the default logistics sales expert (container import and export). Safety rules always apply.",
  "campaigns.services": "Services profile",
  "campaigns.servicesHint": "Services, routes and ports, differentiators. The agent only offers what is written here.",
  "campaigns.ctaText": "Call to action text",
  "campaigns.ctaPlaceholder": "Request a quote",
  "campaigns.ctaLink": "Call to action link",
  "campaigns.ctaLinkHint": "https://, mailto: or tel:",
  "campaigns.approval": "Approval mode",
  "campaigns.reviewFirst": "Review drafts before sending",
  "campaigns.autoSend": "Send automatically",
  "campaigns.approvalReadOnly": "Approval mode: {mode} (set by an admin)",
  "campaigns.defaultRole": "Logistics expert",
  "campaigns.defaultTone": "professional and friendly",
  "campaigns.schedule": "Schedule",
  "campaigns.approvalShort": "Approval",
  "campaigns.automatic": "Automatic",
  "campaigns.reviewShort": "Review first",
  "campaigns.preview": "Preview",
  "campaigns.pause": "Pause",
  "campaigns.resume": "Resume",
  "campaigns.confirmDelete": "Delete campaign {name} and its run history?",

  "preview.title": "Preview: {name}",
  "preview.help": "The agent writes the email for the chosen recipient using this week's content. Nothing is saved.",
  "preview.recipient": "Recipient",
  "preview.generate": "Generate preview",
  "preview.generating": "Generating…",
  "preview.emailPreview": "Email preview",
  "preview.sendTest": "Send a test",
  "preview.toPlaceholder": "you@example.com",
  "preview.sendTestButton": "Send test email",
  "preview.sent": "Test sent to {to} only.",

  "content.reuseOn": "When a week has no content, the most recent earlier week is reused.",
  "content.reuseOff": "When a week has no content, its run is skipped and the team is notified.",
  "content.weeks": "Weeks",
  "content.values": "Values",
  "content.isoYear": "ISO year",
  "content.isoWeek": "ISO week",
  "content.content": "Content",
  "content.contentHint":
    "One value per line as name=value, for example headline=Port of Santos congestion. Templates use them as {{ content.headline }} and the agent writes from them.",
  "content.frozen": "This week's run has started, so its content is frozen.",
  "content.past": "Past weeks cannot be edited.",
  "content.save": "Save week",

  "run.title": "Run",
  "run.approveAll": "Approve all drafts",
  "run.retryFailed": "Retry failed",
  "run.scheduledFor": "scheduled for {when} · agent calls: {calls}",
  "run.totals": "Sent {sent} · failed {failed} · bounced {bounced} · skipped {skipped} · rejected {rejected} of {total}",
  "run.draftsWaiting": "{count} draft(s) need a decision before anything is sent.",
  "run.allMessages": "All messages",
  "run.attempts": "Attempts",
  "run.review": "Review",

  "review.title": "Review: {email}",
  "review.subject": "Subject",
  "review.body": "Body written by the agent (HTML: p, br, ul, ol, li, strong, em, h3, a)",
  "review.final": "Final email",
  "review.saveChanges": "Save changes",
  "review.approve": "Approve",
  "review.reject": "Reject",
  "review.notDraft": "This message is {status}; only drafts can be changed.",

  "settings.agentToken": "AI agent access token",
  "settings.configured":
    "Configured: {provider} token ending in {masked}, verified {verified}. The token is stored encrypted and is never shown again.",
  "settings.noToken": "No token yet. Runs fail until an admin enters one.",
  "settings.provider": "Provider",
  "settings.replaceToken": "Replace token",
  "settings.token": "Access token (API key)",
  "settings.tokenSaved": "Token verified and saved.",
  "settings.verifying": "Verifying…",
  "settings.verifySave": "Verify and save",
  "settings.smtp": "Email delivery (SMTP)",
  "settings.host": "Host",
  "settings.port": "Port",
  "settings.username": "Username",
  "settings.security": "Security",
  "settings.tlsImplicit": "TLS (implicit)",
  "settings.noTls": "None (local testing only)",
  "settings.passwordNote":
    "The SMTP password is not entered here. It is read from the SMTP_PASSWORD environment variable on the server",
  "settings.passwordSet": "(currently set).",
  "settings.passwordNotSet": "(currently NOT set).",
  "settings.fromName": "From name",
  "settings.fromAddress": "From address",
  "settings.limits": "Limits",
  "settings.emailsPerMinute": "Emails per minute",
  "settings.agentPerMinute": "Agent calls per minute",
  "settings.maxCalls": "Maximum agent calls per run",
  "settings.maxCallsHint": "Retries count. Protects against unexpected cost.",
  "settings.saved": "Settings saved.",
  "settings.save": "Save settings",

  "users.new": "New user",
  "users.tempPassword": "Temporary password",
  "users.tempPasswordHint": "At least 10 characters. The person must change it at first sign-in.",
  "users.role": "Role",
  "users.create": "Create user",
  "users.tempShown": "Temporary password for {email} (share it securely, it is shown once):",
  "users.created": "Created",
  "users.you": "(you)",
  "users.roleOf": "Role of {email}",
  "users.deactivate": "Deactivate",
  "users.reactivate": "Reactivate",
  "users.resetPassword": "Reset password",

  "audit.newer": "Newer",
  "audit.older": "Older",
  "audit.when": "When",
  "audit.action": "Action",
  "audit.entity": "Entity",
  "audit.details": "Details",
} as const;

export type Key = keyof typeof en;
type Dictionary = Record<Key, string>;

const ptBR: Dictionary = {
  "common.loading": "Carregando…",
  "common.save": "Salvar",
  "common.saved": "Salvo.",
  "common.edit": "Editar",
  "common.view": "Ver",
  "common.delete": "Excluir",
  "common.close": "Fechar",
  "common.choose": "Escolha…",
  "common.deleted": "(excluída)",
  "common.genericError": "Algo deu errado",

  "lang.label": "Idioma",

  "nav.main": "Principal",
  "nav.dashboard": "Painel",
  "nav.recipients": "Destinatários",
  "nav.segments": "Segmentos",
  "nav.templates": "Modelos",
  "nav.campaigns": "Campanhas",
  "nav.content": "Conteúdo semanal",
  "nav.runs": "Envios",
  "nav.settings": "Configurações",
  "nav.users": "Usuários",
  "nav.audit": "Auditoria",
  "nav.account": "Conta",
  "nav.signOut": "Sair",

  "role.admin": "administrador",
  "role.operator": "operador",
  "type.client": "Cliente",
  "type.prospect": "Prospect",
  "type.clients": "Clientes",
  "type.prospects": "Prospects",

  "day.0": "Segunda-feira",
  "day.1": "Terça-feira",
  "day.2": "Quarta-feira",
  "day.3": "Quinta-feira",
  "day.4": "Sexta-feira",
  "day.5": "Sábado",
  "day.6": "Domingo",

  "status.active": "ativo",
  "status.inactive": "inativo",
  "status.paused": "pausada",
  "status.unsubscribed": "descadastrado",
  "status.bounced": "devolvido",
  "status.scheduled": "agendado",
  "status.generating": "gerando",
  "status.awaiting_approval": "aguardando aprovação",
  "status.sending": "enviando",
  "status.completed": "concluído",
  "status.failed": "falhou",
  "status.skipped": "ignorado",
  "status.missed": "perdido",
  "status.pending": "pendente",
  "status.draft": "rascunho",
  "status.approved": "aprovado",
  "status.sent": "enviado",
  "status.rejected": "rejeitado",
  "status.frozen": "congelado",

  "col.campaign": "Campanha",
  "col.week": "Semana",
  "col.status": "Situação",
  "col.sent": "Enviados",
  "col.failed": "Falhas",
  "col.email": "E-mail",
  "col.name": "Nome",
  "col.type": "Tipo",
  "col.fields": "Campos",
  "col.reason": "Motivo",
  "col.filter": "Filtro",
  "col.version": "Versão",
  "col.scheduled": "Agendado para",
  "col.note": "Observação",

  "filter.type": "Filtrar por tipo",
  "filter.status": "Filtrar por situação",
  "filter.messageStatus": "Filtrar mensagens por situação",
  "filter.allTypes": "Todos os tipos",
  "filter.allStatuses": "Todas as situações",

  "login.email": "E-mail",
  "login.password": "Senha",
  "login.submit": "Entrar",
  "login.invalid": "E-mail ou senha incorretos.",
  "login.tooMany": "Muitas tentativas sem sucesso. Tente de novo em 15 minutos.",
  "login.failed": "Não foi possível entrar",

  "password.forced": "Você precisa escolher uma nova senha antes de continuar.",
  "password.current": "Senha atual",
  "password.new": "Nova senha",
  "password.newHint": "No mínimo 10 caracteres",
  "password.changed": "Senha alterada.",
  "password.submit": "Alterar senha",

  "dashboard.attention": "Precisa de atenção",
  "dashboard.nothing": "Nada precisa de atenção.",
  "dashboard.recentRuns": "Envios recentes",

  "recipients.new": "Novo destinatário",
  "recipients.edit": "Editar destinatário",
  "recipients.import": "Importar CSV",
  "recipients.search": "Buscar por nome ou e-mail",
  "recipients.fields": "Campos personalizados",
  "recipients.fieldsHint": "Um por linha no formato nome=valor, por exemplo products=café, trade_lane=Santos-Rotterdam",
  "recipients.confirmDelete": "Excluir {email}?",
  "recipients.count": "{count} destinatário(s)",

  "import.title": "Importar destinatários de um CSV",
  "import.help":
    "Colunas: email (obrigatória), name, type (client ou prospect). Qualquer outra coluna vira um campo personalizado. Quem se descadastrou ou teve e-mail devolvido continua excluído.",
  "import.file": "Arquivo CSV",
  "import.submit": "Importar",
  "import.failed": "A importação falhou",
  "import.summary": "{created} criados, {updated} atualizados, {rejected} rejeitados",
  "import.row": "Linha",

  "segments.new": "Novo segmento",
  "segments.edit": "Editar segmento",
  "segments.recipientType": "Tipo de destinatário",
  "segments.both": "Clientes e prospects",
  "segments.clientsOnly": "Somente clientes",
  "segments.prospectsOnly": "Somente prospects",
  "segments.fieldFilters": "Filtros por campo personalizado",
  "segments.fieldFiltersHint": "Um por linha no formato nome=valor. O destinatário precisa atender a todas as linhas.",
  "segments.activeRecipients": "Destinatários ativos",
  "segments.confirmDelete": "Excluir o segmento {name}?",

  "templates.new": "Novo modelo",
  "templates.edit": "Editar modelo",
  "templates.prefix": "Prefixo do assunto",
  "templates.prefixHint": "Texto opcional colocado antes do assunto escrito pelo agente",
  "templates.frame": "Moldura HTML",
  "templates.frameHint":
    "Precisa conter {{ agent.body }} e {{ unsubscribe_url }}. Outros campos: {{ recipient.name }}, {{ recipient.<campo> }}, {{ content.<nome> }}.",
  "templates.preview": "Pré-visualização",
  "templates.bodyPlaceholder": "Aqui entra o texto do e-mail escrito pelo agente de IA.",
  "templates.check": "Verificar modelo",
  "templates.confirmDelete": "Excluir o modelo {name}?",

  "campaigns.new": "Nova campanha",
  "campaigns.edit": "Editar campanha",
  "campaigns.template": "Modelo",
  "campaigns.segment": "Segmento",
  "campaigns.weekday": "Dia da semana",
  "campaigns.time": "Horário",
  "campaigns.timezone": "Fuso horário",
  "campaigns.timezoneHint": "Nome IANA, por exemplo America/Sao_Paulo",
  "campaigns.reuse": "Reaproveitar o conteúdo da última semana quando esta semana não tiver conteúdo",
  "campaigns.agent": "Agente de IA",
  "campaigns.roleName": "Nome do papel",
  "campaigns.language": "Idioma dos e-mails",
  "campaigns.languageHint": "Idioma em que o agente escreve os e-mails, por exemplo Brazilian Portuguese",
  "campaigns.tone": "Tom",
  "campaigns.maxLength": "Tamanho máximo do texto (caracteres)",
  "campaigns.instructions": "Instruções do papel",
  "campaigns.instructionsHint":
    "Deixe em branco para usar o especialista comercial em logística padrão (importação e exportação por contêiner). As regras de segurança sempre se aplicam.",
  "campaigns.services": "Perfil de serviços",
  "campaigns.servicesHint": "Serviços, rotas e portos, diferenciais. O agente só oferece o que estiver escrito aqui.",
  "campaigns.ctaText": "Texto da chamada para ação",
  "campaigns.ctaPlaceholder": "Solicite uma cotação",
  "campaigns.ctaLink": "Link da chamada para ação",
  "campaigns.ctaLinkHint": "https://, mailto: ou tel:",
  "campaigns.approval": "Modo de aprovação",
  "campaigns.reviewFirst": "Revisar rascunhos antes de enviar",
  "campaigns.autoSend": "Enviar automaticamente",
  "campaigns.approvalReadOnly": "Modo de aprovação: {mode} (definido por um administrador)",
  "campaigns.defaultRole": "Especialista em logística",
  "campaigns.defaultTone": "profissional e cordial",
  "campaigns.schedule": "Programação",
  "campaigns.approvalShort": "Aprovação",
  "campaigns.automatic": "Automático",
  "campaigns.reviewShort": "Revisar antes",
  "campaigns.preview": "Pré-visualizar",
  "campaigns.pause": "Pausar",
  "campaigns.resume": "Retomar",
  "campaigns.confirmDelete": "Excluir a campanha {name} e o histórico de envios?",

  "preview.title": "Pré-visualização: {name}",
  "preview.help":
    "O agente escreve o e-mail do destinatário escolhido com o conteúdo desta semana. Nada é salvo.",
  "preview.recipient": "Destinatário",
  "preview.generate": "Gerar pré-visualização",
  "preview.generating": "Gerando…",
  "preview.emailPreview": "Pré-visualização do e-mail",
  "preview.sendTest": "Enviar um teste",
  "preview.toPlaceholder": "voce@exemplo.com",
  "preview.sendTestButton": "Enviar e-mail de teste",
  "preview.sent": "Teste enviado somente para {to}.",

  "content.reuseOn": "Quando uma semana não tem conteúdo, o da semana anterior mais recente é reaproveitado.",
  "content.reuseOff": "Quando uma semana não tem conteúdo, o envio é ignorado e a equipe é avisada.",
  "content.weeks": "Semanas",
  "content.values": "Valores",
  "content.isoYear": "Ano ISO",
  "content.isoWeek": "Semana ISO",
  "content.content": "Conteúdo",
  "content.contentHint":
    "Um valor por linha no formato nome=valor, por exemplo headline=Congestionamento no porto de Santos. Os modelos usam como {{ content.headline }} e o agente escreve a partir deles.",
  "content.frozen": "O envio desta semana já começou, por isso o conteúdo está congelado.",
  "content.past": "Semanas passadas não podem ser editadas.",
  "content.save": "Salvar semana",

  "run.title": "Envio",
  "run.approveAll": "Aprovar todos os rascunhos",
  "run.retryFailed": "Tentar novamente as falhas",
  "run.scheduledFor": "agendado para {when} · chamadas ao agente: {calls}",
  "run.totals":
    "Enviados {sent} · falhas {failed} · devolvidos {bounced} · ignorados {skipped} · rejeitados {rejected} de {total}",
  "run.draftsWaiting": "{count} rascunho(s) aguardam decisão antes de qualquer envio.",
  "run.allMessages": "Todas as mensagens",
  "run.attempts": "Tentativas",
  "run.review": "Revisar",

  "review.title": "Revisão: {email}",
  "review.subject": "Assunto",
  "review.body": "Texto escrito pelo agente (HTML: p, br, ul, ol, li, strong, em, h3, a)",
  "review.final": "E-mail final",
  "review.saveChanges": "Salvar alterações",
  "review.approve": "Aprovar",
  "review.reject": "Rejeitar",
  "review.notDraft": "Esta mensagem está {status}; só rascunhos podem ser alterados.",

  "settings.agentToken": "Chave de acesso do agente de IA",
  "settings.configured":
    "Configurado: chave {provider} terminada em {masked}, verificada em {verified}. A chave fica criptografada e não é exibida novamente.",
  "settings.noToken": "Ainda não há chave. Os envios falham até um administrador informar uma.",
  "settings.provider": "Provedor",
  "settings.replaceToken": "Substituir chave",
  "settings.token": "Chave de acesso (API key)",
  "settings.tokenSaved": "Chave verificada e salva.",
  "settings.verifying": "Verificando…",
  "settings.verifySave": "Verificar e salvar",
  "settings.smtp": "Envio de e-mails (SMTP)",
  "settings.host": "Servidor",
  "settings.port": "Porta",
  "settings.username": "Usuário",
  "settings.security": "Segurança",
  "settings.tlsImplicit": "TLS (implícito)",
  "settings.noTls": "Nenhuma (somente testes locais)",
  "settings.passwordNote":
    "A senha do SMTP não é digitada aqui. Ela é lida da variável de ambiente SMTP_PASSWORD no servidor",
  "settings.passwordSet": "(definida).",
  "settings.passwordNotSet": "(NÃO definida).",
  "settings.fromName": "Nome do remetente",
  "settings.fromAddress": "E-mail do remetente",
  "settings.limits": "Limites",
  "settings.emailsPerMinute": "E-mails por minuto",
  "settings.agentPerMinute": "Chamadas ao agente por minuto",
  "settings.maxCalls": "Máximo de chamadas ao agente por envio",
  "settings.maxCallsHint": "Novas tentativas contam. Protege contra custos inesperados.",
  "settings.saved": "Configurações salvas.",
  "settings.save": "Salvar configurações",

  "users.new": "Novo usuário",
  "users.tempPassword": "Senha temporária",
  "users.tempPasswordHint": "No mínimo 10 caracteres. A pessoa precisa trocá-la no primeiro acesso.",
  "users.role": "Perfil",
  "users.create": "Criar usuário",
  "users.tempShown": "Senha temporária de {email} (compartilhe com segurança, ela aparece uma única vez):",
  "users.created": "Criado em",
  "users.you": "(você)",
  "users.roleOf": "Perfil de {email}",
  "users.deactivate": "Desativar",
  "users.reactivate": "Reativar",
  "users.resetPassword": "Redefinir senha",

  "audit.newer": "Mais recentes",
  "audit.older": "Mais antigos",
  "audit.when": "Quando",
  "audit.action": "Ação",
  "audit.entity": "Item",
  "audit.details": "Detalhes",
};

export const LANGUAGES = [
  { code: "pt-BR", label: "Português (Brasil)" },
  { code: "en", label: "English" },
] as const;

export type Lang = (typeof LANGUAGES)[number]["code"];

const DICTIONARIES: Record<Lang, Dictionary> = { en, "pt-BR": ptBR };
const STORAGE_KEY = "tailormail.lang";

function isLang(value: unknown): value is Lang {
  return value === "en" || value === "pt-BR";
}

export function detectLanguage(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (isLang(saved)) return saved;
  } catch {
    // storage unavailable (private mode): fall back to the browser language
  }
  const browser = typeof navigator !== "undefined" ? navigator.language : "en";
  return browser.toLowerCase().startsWith("pt") ? "pt-BR" : "en";
}

let current: Lang = detectLanguage();
const listeners = new Set<() => void>();

function applyDocumentLanguage(lang: Lang) {
  if (typeof document !== "undefined") document.documentElement.lang = lang;
}
applyDocumentLanguage(current);

export function setLanguage(lang: Lang) {
  current = lang;
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // ignore: the choice then lasts for this page only
  }
  applyDocumentLanguage(lang);
  listeners.forEach((fn) => fn());
}

export const currentLanguage = () => current;
export const currentLocale = () => (current === "pt-BR" ? "pt-BR" : "en-US");

export function translate(lang: Lang, key: Key, vars?: Record<string, string | number>): string {
  const text = DICTIONARIES[lang][key] ?? en[key] ?? key;
  if (!vars) return text;
  return text.replace(/\{(\w+)\}/g, (match, name: string) => (name in vars ? String(vars[name]) : match));
}

const subscribe = (fn: () => void) => {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
};

/** Current language and translator. Components re-render when the language changes. */
export function useI18n() {
  const lang = useSyncExternalStore(subscribe, currentLanguage, currentLanguage);
  return {
    lang,
    setLang: setLanguage,
    t: (key: Key, vars?: Record<string, string | number>) => translate(lang, key, vars),
    has: (key: string): key is Key => key in en,
  };
}

export function LanguageSelect({ dark = false }: { dark?: boolean }) {
  const { lang, setLang, t } = useI18n();
  return (
    <select
      aria-label={t("lang.label")}
      value={lang}
      onChange={(e) => setLang(e.target.value as Lang)}
      style={{
        width: "auto",
        padding: "4px 6px",
        marginBottom: dark ? 8 : 0,
        ...(dark ? { background: "#1d2939", color: "#fff", borderColor: "#344054" } : {}),
      }}
    >
      {LANGUAGES.map((l) => (
        <option key={l.code} value={l.code}>
          {l.label}
        </option>
      ))}
    </select>
  );
}
