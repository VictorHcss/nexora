import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from app.modules.whatsapp.models import Provider

Secret = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=512)]


def _digits(value: str) -> str:
    digits = "".join(ch for ch in value if ch.isdigit())
    if not 10 <= len(digits) <= 15:
        raise ValueError("must be a phone number with country and area code, e.g. 5511999999999")
    return digits


class IntegrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: Provider
    phone_number_id: str
    display_phone_number: str | None
    access_token_hint: str
    is_active: bool
    webhook_path: str
    # Only for Meta: the value to paste in the app's webhook configuration.
    verify_token: str | None
    updated_at: datetime


class IntegrationUpsert(BaseModel):
    """Secrets are write-only: omit them on update to keep the stored values.

    `webhook_secret` is the Meta *app secret* or the Datafy `whsec_` secret.
    """

    provider: Provider = Provider.META
    phone_number_id: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{5,64}$")]
    display_phone_number: str | None = None
    access_token: Secret | None = None
    webhook_secret: Secret | None = None
    is_active: bool = True

    @field_validator("display_phone_number")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        return _digits(v) if v else None
