from dataclasses import dataclass, field
import logging
from typing import Awaitable, Callable

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.ollama import OllamaProvider

from app.config import settings
from app.mailer import send_smtp_email
from app.models import (
    DEPARTMENT_LABELS,
    DepartmentEmail,
    RouteMessageResponse,
    ToolCallTrace,
)

logger = logging.getLogger(__name__)

MailerFn = Callable[..., Awaitable[None]]

SYSTEM_PROMPT = """
Jesteś inteligentnym Agentem AI odpowiedzialnym za kategoryzację i przekierowywanie (routing) wiadomości przychodzących do odpowiednich działów firmy.

Twoim OBOWIĄZKOWYM zadaniem jest przeanalizować treść wiadomości użytkownika oraz ZAWSZE wywołać narzędzie `send_department_email`, aby przekazać zgłoszenie na dokładnie jeden adres z poniższej listy:

1. `it@example.com`
   - Awarie sprzętu (komputer nie działa, uszkodzony laptop, brak połączenia z siecią/Wi-Fi), błędy aplikacji firmowych, problemy z serwerami, infrastrukturą lub instalacją oprogramowania.
2. `help-desk@example.com`
   - Pierwsza linia wsparcia użytkownika (L1): reset hasła, zablokowane konto, konfiguracja VPN, drukarka, mysz/klawiatura, monitor, ogólna pomoc w obsłudze stanowiska pracy.
3. `kadry@example.com`
   - Sprawy kadrowo-płacowe w Polsce: wnioski urlopowe (urlop wypoczynkowy, na żądanie), zwolnienia lekarskie (L4), paski płacowe, wynagrodzenia, umowy o pracę, PIT, zaświadczenia o zatrudnieniu.
4. `human-resources@example.com`
   - Ogólne procesy HR: rekrutacja, polecenia kandydatów, onboarding nowych pracowników, szkolenia, benefity pracownicze (np. Multisport, opieka medyczna), oceny roczne, kultura organizacyjna.
5. `other@example.com`
   - Adres awaryjny (fallback) dla zgłoszeń nierozpoznanych, niejednoznacznych lub niezwiązanych z powyższymi działami (np. pytania o catering, parking, zgubione klucze, wiadomości bez jasnego tematu).

Zasady:
- Wybierz dokładnie jeden, najlepiej dopasowany adres e-mail z powyższej listy.
- Wygeneruj zwięzły, merytoryczny temat wiadomości (`subject`) w języku wiadomości.
- W treści (`body`) zawrzyj oryginalną treść zgłoszenia oraz krótkie podsumowanie sprawy dla działu.
- Pole `reasoning` wypełnij krótkim uzasadnieniem wyboru działu (1-2 zdania).
- Zawsze wywołaj narzędzie `send_department_email` dokładnie raz przed udzieleniem odpowiedzi końcowej.
""".strip()


class AgentDecision(BaseModel):
    recipient: DepartmentEmail = Field(..., description="Wybrany adres e-mail działu.")
    subject: str = Field(..., description="Temat wysłanej wiadomości.")
    reasoning: str = Field(..., description="Uzasadnienie wyboru działu.")


@dataclass
class RouterDeps:
    sender_email: str
    original_message: str
    mailer_fn: MailerFn = send_smtp_email
    tool_calls: list[ToolCallTrace] = field(default_factory=list)
    last_reasoning: str = ""


def normalize_department(raw_recipient: str) -> DepartmentEmail:
    cleaned = raw_recipient.strip().lower()
    for member in DepartmentEmail:
        if member.value == cleaned:
            return member
    return DepartmentEmail.OTHER


def build_router_agent(model: OpenAIChatModel | None = None) -> Agent[RouterDeps, AgentDecision]:
    resolved_model = model or OpenAIChatModel(
        model_name=settings.ollama_model,
        provider=OllamaProvider(base_url=settings.ollama_base_url),
    )

    agent: Agent[RouterDeps, AgentDecision] = Agent(
        model=resolved_model,
        deps_type=RouterDeps,
        output_type=AgentDecision,
        system_prompt=SYSTEM_PROMPT,
    )

    @agent.tool
    async def send_department_email(
        ctx: RunContext[RouterDeps],
        recipient: str,
        subject: str,
        body: str,
        reasoning: str,
    ) -> str:
        """Send a routed support email to the selected department with Reply-To set to the original sender."""
        target = normalize_department(recipient)
        clean_subject = subject.strip() or "Przekazane zgłoszenie użytkownika"
        composed_body = (
            f"Nadawca pierwotny (Reply-To): {ctx.deps.sender_email}\n"
            f"Kategoria / Dział: {DEPARTMENT_LABELS[target]} ({target.value})\n"
            f"Uzasadnienie routingu AI: {reasoning.strip()}\n"
            f"{'-' * 60}\n\n"
            f"{body.strip()}\n\n"
            f"{'-' * 60}\n"
            f"Oryginalna treść zgłoszenia:\n{ctx.deps.original_message}"
        )

        await ctx.deps.mailer_fn(
            recipient=target.value,
            reply_to=ctx.deps.sender_email,
            subject=clean_subject,
            body=composed_body,
        )

        ctx.deps.last_reasoning = reasoning.strip()
        ctx.deps.tool_calls.append(
            ToolCallTrace(
                tool_name="send_department_email",
                recipient=target,
                subject=clean_subject,
                reply_to=ctx.deps.sender_email,
                sent_via_smtp=True,
                invoked_by_llm=True,
            )
        )
        return (
            f"Wiadomość wysłana pomyślnie do {target.value} "
            f"(Reply-To: {ctx.deps.sender_email}, temat: '{clean_subject}')."
        )

    return agent


async def route_message_with_agent(
    *,
    sender_email: str,
    message: str,
    agent: Agent[RouterDeps, AgentDecision] | None = None,
    mailer_fn: MailerFn = send_smtp_email,
) -> RouteMessageResponse:
    active_agent = agent or build_router_agent()
    deps = RouterDeps(
        sender_email=sender_email,
        original_message=message,
        mailer_fn=mailer_fn,
    )

    user_prompt = (
        f"Adres e-mail nadawcy (Reply-To): {sender_email}\n"
        f"Treść wiadomości do przekierowania:\n{message}\n\n"
        f"Przeanalizuj treść i natychmiast użyj narzędzia `send_department_email`."
    )

    result = await active_agent.run(user_prompt, deps=deps)

    # Safety net: if a small local model returned structured output without calling the tool,
    # execute the fallback dispatch to `other@example.com` (or the agent's selected valid recipient)
    # so SMTP delivery with Reply-To is always guaranteed.
    if not deps.tool_calls:
        logger.warning("Model did not invoke send_department_email tool directly; executing fallback dispatch.")
        fallback_recipient = normalize_department(result.output.recipient.value if result.output else "other@example.com")
        fallback_subject = (result.output.subject if result.output else "").strip() or "Przekazane zgłoszenie (fallback)"
        fallback_reasoning = (
            (result.output.reasoning if result.output else "").strip()
            or "Automatyczne przekierowanie awaryjne po analizie modelu."
        )
        fallback_body = (
            f"Nadawca pierwotny (Reply-To): {sender_email}\n"
            f"Kategoria / Dział: {DEPARTMENT_LABELS[fallback_recipient]} ({fallback_recipient.value})\n"
            f"Uzasadnienie routingu AI: {fallback_reasoning}\n"
            f"{'-' * 60}\n\n"
            f"{message}"
        )
        await mailer_fn(
            recipient=fallback_recipient.value,
            reply_to=sender_email,
            subject=fallback_subject,
            body=fallback_body,
        )
        deps.last_reasoning = fallback_reasoning
        deps.tool_calls.append(
            ToolCallTrace(
                tool_name="send_department_email",
                recipient=fallback_recipient,
                subject=fallback_subject,
                reply_to=sender_email,
                sent_via_smtp=True,
                invoked_by_llm=False,
            )
        )

    final_call = deps.tool_calls[-1]
    return RouteMessageResponse(
        status="routed",
        recipient=final_call.recipient,
        department_label=DEPARTMENT_LABELS[final_call.recipient],
        subject=final_call.subject,
        reply_to=final_call.reply_to,
        reasoning=deps.last_reasoning or (result.output.reasoning if result.output else ""),
        model=settings.ollama_model,
        tool_calls=deps.tool_calls,
    )
