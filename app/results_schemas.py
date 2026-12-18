"""Response of GET /experiments/{id}/results."""

from pydantic import BaseModel, Field


class ResultVariant(BaseModel):
    """Raw counts of one variant, in creation order: the first one is the control (REQ-1)."""

    name: str
    users: int
    conversions: int
    conversion_rate: float


class ConfidenceInterval(BaseModel):
    """95% Wald interval of the difference in shares, variant minus control (REQ-3)."""

    lower: float
    upper: float


class ComparisonResult(BaseModel):
    """One treatment against the control. A field that could not be computed is null,
    and `warnings` says why (spec.md 3.1)."""

    variant: str
    control: str
    status: str
    summary: str
    min_detectable_effect: float | None = None
    method: str | None = None
    p_value: float | None = None
    adjusted_p_value: float | None = None
    significant: bool | None = None
    confidence_interval: ConfidenceInterval | None = None
    required_users_per_group: int | None = None
    additional_users_needed: int | None = None
    estimated_days_needed: float | None = None
    warnings: list[str] = Field(default_factory=list)


class ZeroConversionWarning(BaseModel):
    """A variant with users but without a single conversion (REQ-5)."""

    variant: str
    message: str


class SignificanceOut(BaseModel):
    alpha: float
    comparisons: list[ComparisonResult]
    zero_conversion_warnings: list[ZeroConversionWarning]


class SrmResult(BaseModel):
    """Does the real traffic split differ from the configured weights (REQ-12)."""

    detected: bool
    p_value: float


class ResultsOut(BaseModel):
    variants: list[ResultVariant]
    significance: SignificanceOut
    srm: SrmResult | None = None
    srm_warning: str | None = None
