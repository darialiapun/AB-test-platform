from pydantic import BaseModel, Field


class VariantIn(BaseModel):
    name: str
    weight: int = Field(ge=0, le=100)


class ExperimentCreate(BaseModel):
    name: str
    variants: list[VariantIn]


class ExperimentOut(BaseModel):
    id: str
    name: str
    variants: list[VariantIn]
    status: str


class ExperimentListItem(ExperimentOut):
    created_at: str
    users: int


class VariantOut(BaseModel):
    experiment_id: str
    user_id: str
    variant: str


class EventIn(BaseModel):
    experiment_id: str
    user_id: str
    event_type: str


class EventOut(BaseModel):
    status: str


class ResultVariant(BaseModel):
    name: str
    users: int
    conversions: int
    conversion_rate: float


class ConfidenceInterval(BaseModel):
    lower: float
    upper: float


class ComparisonResult(BaseModel):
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
    variant: str
    message: str


class SignificanceOut(BaseModel):
    alpha: float
    comparisons: list[ComparisonResult]
    zero_conversion_warnings: list[ZeroConversionWarning]


class SrmResult(BaseModel):
    detected: bool
    p_value: float


class ResultsOut(BaseModel):
    variants: list[ResultVariant]
    significance: SignificanceOut
    srm: SrmResult | None = None
    srm_warning: str | None = None
