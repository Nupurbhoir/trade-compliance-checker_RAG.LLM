"""Typed data models. Validation here is part of the guardrail layer."""
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

DISCLAIMER = (
    "ADVISORY ONLY. This output is not legal or customs advice. Data is a demo snapshot. "
    "A licensed compliance officer must verify and approve before any clearance."
)


class Shipment(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    description: str = Field(min_length=3)
    shipper: str = Field(min_length=2)
    consignee: str = Field(min_length=2)
    end_user: str = ""
    origin: str = Field(min_length=2)
    destination: str = Field(min_length=2)
    value_usd: float = Field(gt=0, allow_inf_nan=False)


class HSCode(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")
    description: str
    citation: str = Field(min_length=10, description="Schedule section, chapter and heading")
    score: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def citation_must_match_code(self):
        # Citation enforcement: the cited chapter and heading must belong to this code.
        if f"Chapter {self.code[:2]}" not in self.citation or f"Heading {self.code[:4]}" not in self.citation:
            raise ValueError(f"citation does not support HS code {self.code}")
        return self


class SanctionsResult(BaseModel):
    status: Literal["clear", "failed", "not_run"]
    hits: list[str] = []
    list_version: str = ""


class TariffLine(BaseModel):
    hs_code: str
    destination: str
    duty_rate_pct: float
    duty_usd: float
    import_tax_name: str
    import_tax_usd: float
    total_usd: float
    schedule_version: str


class OfficerDecision(BaseModel):
    officer: str = Field(min_length=2)
    decision: Literal["approve", "reject", "hold"]
    hs_code: Optional[str] = None
    notes: str = ""


class ComplianceReport(BaseModel):
    report_id: str
    status: Literal["pending_review", "escalated", "needs_info", "approved", "rejected", "on_hold"]
    shipment: Optional[Shipment] = None
    hs_codes: list[HSCode] = []
    selected_hs_code: Optional[str] = None
    sanctions: SanctionsResult
    tariff: Optional[TariffLine] = None
    summary: str
    action_items: list[str]
    guide_references: list[str] = []
    officer_decision: Optional[OfficerDecision] = None
    disclaimer: str = DISCLAIMER

    @model_validator(mode="after")
    def enforce_guardrails(self):
        if self.disclaimer != DISCLAIMER:
            raise ValueError("the advisory disclaimer cannot be changed")
        if self.sanctions.status != "clear":
            if self.tariff is not None:
                raise ValueError("no tariff may be issued unless sanctions screening is clear")
            if self.status == "approved":
                raise ValueError("cannot approve unless sanctions screening is clear")
        if self.status == "approved" and (self.officer_decision is None or self.tariff is None):
            raise ValueError("approval needs an officer decision and a tariff calculation")
        return self
