import logging
from fastapi import FastAPI, HTTPException, status

from app.agent import route_message_with_agent
from app.config import settings
from app.models import RouteMessageRequest, RouteMessageResponse

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Proof of Concept systemu kategoryzacji i routingu wiadomości opartego na Agencie AI "
        "(Pydantic AI + lokalna Ollama + SMTP MailHog) z obsługą tool/function calling."
    ),
    docs_url="/api/v1/docs",
    openapi_url="/api/v1/openapi.json",
    redoc_url="/api/v1/redoc",
)


@app.get("/health", tags=["System"])
async def healthcheck() -> dict[str, str]:
    """Prosty endpoint sprawdzający gotowość serwisu API."""
    return {
        "status": "ok",
        "model": settings.ollama_model,
        "smtp_host": settings.smtp_host,
    }


@app.post(
    "/api/v1/route",
    response_model=RouteMessageResponse,
    status_code=status.HTTP_200_OK,
    tags=["Message Routing"],
    summary="Skategoryzuj i przekieruj wiadomość przez Agenta AI",
    description=(
        "Przekazuje wiadomość użytkownika oraz jego adres e-mail do Agenta AI (Ollama). "
        "Agent samodzielnie wybiera właściwy dział i wywołuje narzędzie `send_department_email`, "
        "wysyłając e-mail do MailHog z nagłówkiem `Reply-To` ustawionym na adres nadawcy."
    ),
)
async def route_message(payload: RouteMessageRequest) -> RouteMessageResponse:
    try:
        return await route_message_with_agent(
            sender_email=str(payload.email),
            message=payload.message,
        )
    except Exception as exc:
        logger.exception("Błąd podczas routingu wiadomości: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Nie udało się przetworzyć wiadomości przez Agenta AI lub serwer SMTP: {exc}",
        ) from exc
