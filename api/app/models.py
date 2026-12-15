from enum import Enum
from pydantic import BaseModel, EmailStr, Field


class DepartmentEmail(str, Enum):
    HUMAN_RESOURCES = "human-resources@example.com"
    HELP_DESK = "help-desk@example.com"
    IT = "it@example.com"
    KADRY = "kadry@example.com"
    OTHER = "other@example.com"


DEPARTMENT_LABELS: dict[DepartmentEmail, str] = {
    DepartmentEmail.HUMAN_RESOURCES: "Human Resources",
    DepartmentEmail.HELP_DESK: "Help Desk",
    DepartmentEmail.IT: "Dział IT",
    DepartmentEmail.KADRY: "Kadry i Płace",
    DepartmentEmail.OTHER: "Inne / Ogólne (Fallback)",
}


class RouteMessageRequest(BaseModel):
    email: EmailStr = Field(
        ...,
        description="Adres e-mail nadawcy wiadomości (ustawiany jako nagłówek Reply-To).",
        examples=["jan.nowak@example.com"],
    )
    message: str = Field(
        ...,
        min_length=1,
        max_length=10000,
        description="Niestandaryzowana treść zgłoszenia przesłana przez użytkownika.",
        examples=["Nie działa mi komputer i nie mogę połączyć się z siecią firmową."],
    )


class ToolCallTrace(BaseModel):
    tool_name: str = Field(..., description="Nazwa narzędzia wywołanego przez Agenta AI.")
    recipient: DepartmentEmail = Field(..., description="Wybrany adres docelowy działu.")
    subject: str = Field(..., description="Temat wygenerowanej wiadomości e-mail.")
    reply_to: EmailStr = Field(..., description="Nagłówek Reply-To ustawiony na nadawcę.")
    sent_via_smtp: bool = Field(..., description="Czy wiadomość została pomyślnie wysłana przez SMTP.")
    invoked_by_llm: bool = Field(
        default=True,
        description="Czy narzędzie zostało wywołane bezpośrednio przez model LLM w ramach function calling.",
    )


class RouteMessageResponse(BaseModel):
    status: str = Field(default="routed", description="Status przetworzenia zgłoszenia.")
    recipient: DepartmentEmail = Field(..., description="Adres docelowy działu, do którego trafiła sprawa.")
    department_label: str = Field(..., description="Czytelna nazwa działu docelowego.")
    subject: str = Field(..., description="Temat wysłanej wiadomości e-mail.")
    reply_to: EmailStr = Field(..., description="Nagłówek Reply-To ustawiony w wysłanym e-mailu.")
    reasoning: str = Field(..., description="Uzasadnienie decyzji podjętej przez Agenta AI.")
    model: str = Field(..., description="Nazwa lokalnego modelu LLM użytego do analizy.")
    tool_calls: list[ToolCallTrace] = Field(
        default_factory=list,
        description="Ślad wywołań narzędzi (tool/function calling) wykonanych podczas obsługi żądania.",
    )
