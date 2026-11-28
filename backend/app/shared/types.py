import re
import unicodedata
from typing import Annotated

from pydantic import AfterValidator, EmailStr, StringConstraints

_SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$")


def slugify(value: str) -> str:
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value.lower()).strip("-")
    return slug[:63].rstrip("-")


def _validate_slug(value: str) -> str:
    if not _SLUG_RE.fullmatch(value):
        raise ValueError("must be 3-63 chars of lowercase letters, digits and hyphens")
    return value


def _normalize_email(value: str) -> str:
    return value.strip().lower()


Slug = Annotated[str, AfterValidator(_validate_slug)]
NormalizedEmail = Annotated[EmailStr, AfterValidator(_normalize_email)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
