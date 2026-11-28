from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

NamePart = Literal["first", "last"]


class CustomerCreate(BaseModel):
    """Registration. first_name/last_name are the canonical names, in Latin script.

    If the shopkeeper gave the name in Telugu or Hindi, the client first gets a proposal
    from POST /customers/transliterate, shows it for confirmation, then sends the confirmed
    Latin names here with the original spellings in native_* and transliteration_confirmed.
    The originals are saved as verified aliases.
    """

    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    mobile: str | None = Field(default=None, max_length=20)
    native_first_name: str | None = Field(default=None, max_length=100)
    native_last_name: str | None = Field(default=None, max_length=100)
    transliteration_confirmed: StrictBool = False


class CustomerUpdate(BaseModel):
    """Partial update. Omitted fields are unchanged; "mobile": null removes the mobile.

    The customer id never changes, and historical transactions are never touched.
    """

    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    mobile: str | None = Field(default=None, max_length=20)
    # Save the current names as verified aliases before replacing them (for example when
    # a legacy Telugu/Hindi name gets its confirmed English spelling).
    keep_previous_name_as_alias: StrictBool = False


class AliasCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name_part: NamePart
    alias: str = Field(max_length=100)
    confirmed: StrictBool

    @model_validator(mode="after")
    def _must_be_confirmed(self) -> Self:
        if self.confirmed is not True:
            raise ValueError("confirmed must be true; aliases are only saved after confirmation")
        return self


class AliasOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name_part: NamePart
    alias: str
    normalized: str
    script: str
    language: str | None
    verified_at: datetime


class CustomerBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    full_name: str
    mobile: str | None


class CustomerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    first_name: str
    last_name: str
    full_name: str
    mobile: str | None
    is_active: bool
    created_at: datetime
    aliases: list[AliasOut]
    # True for legacy customers whose canonical name is not yet in Latin script.
    name_needs_review: bool


class CustomerWithBalance(CustomerOut):
    balance_paise: int


class RegisterCustomerResponse(BaseModel):
    customer: CustomerOut
    # SAME_NAME_CUSTOMER_WITHOUT_MOBILE: another customer has this full name but no mobile.
    # The new customer can be found by mobile, but the existing one can only be picked from a list.
    warnings: list[str]


class TransliterateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(max_length=100)
    last_name: str = Field(default="", max_length=100)


class NameProposal(BaseModel):
    input: str
    script: str
    language: str | None
    # The Latin spelling to show for confirmation. Equal to input when already Latin.
    proposal: str
    needs_confirmation: bool


class TransliterateResponse(BaseModel):
    first_name: NameProposal
    last_name: NameProposal
    needs_confirmation: bool


class IdentifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    mobile: str | None = Field(default=None, max_length=20)


IdentifyStatus = Literal["matched", "needs_surname", "needs_mobile", "not_found"]


class IdentifyResponse(BaseModel):
    status: IdentifyStatus
    customer: CustomerOut | None = None
    # "canonical" or "alias": how the match was made, when status is matched.
    matched_via: Literal["canonical", "alias"] | None = None
    # Shown so the shopkeeper can pick one explicitly. The backend never picks.
    candidates: list[CustomerOut] = []
    # True when a mobile number cannot separate the candidates (some have none), so the
    # shopkeeper must pick from the list.
    requires_explicit_selection: bool = False
    # Which piece of information found no match, when status is not_found.
    not_found_at: Literal["first_name", "last_name", "mobile"] | None = None
    # Possible matches by transliteration or similar sound. Never selected automatically.
    suggestions: list[CustomerOut] = []
