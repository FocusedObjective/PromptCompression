from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.analytics import DetailedAnalytics
from app.template_shadow import TemplateShadow
from app.experiment_profiles import EXPERIMENT_PROFILE_IDS
from app.token_estimator import REGEX_TOKEN_ESTIMATOR

DEFAULT_AGGRESSIVENESS = 0.15
CompressionMode = Literal["deterministic", "model_auto", "model_force"]
ProtectionMode = Literal["hybrid", "explicit_first"]
ToolResultCompressionMode = Literal["deterministic", "model_auto"]
ToolResultRolloutMode = Literal["shadow", "apply"]
InputFormat = Literal["auto", "html"]
HtmlMode = Literal["visible_text", "verbatim"]
AggressivenessValue = Annotated[float, Field(ge=0.0, le=1.0)]
RoleAggressivenessSettings = dict[str, AggressivenessValue]


class TenantCompressionSettings(BaseModel):
    profile_id: str | None = Field(
        default=None,
        min_length=1,
        description="Request-supplied tenant profile version or label.",
    )
    default_aggressiveness: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description=(
            "Tenant default used when the request does not explicitly set "
            "aggressiveness."
        ),
    )
    min_rate: float | None = Field(
        default=None,
        ge=0.05,
        le=1.0,
        description=(
            "Tenant-specific lower bound for LLMLingua retention rate. "
            "Higher values preserve more tokens."
        ),
    )
    force_keep_tokens: list[str] = Field(
        default_factory=list,
        description="Exact tokens or short terms that should be forced to survive.",
    )
    force_drop_phrases: list[str] = Field(
        default_factory=list,
        description="Exact compressible boilerplate phrases to drop before model compression.",
    )
    json_compression_policy_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_.:-]+$",
        description=(
            "Tenant-approved policy referenced by <compress-json policy=\"...\">."
        ),
    )
    json_value_compression_paths: list[str] = Field(
        default_factory=list,
        description=(
            "Allowlisted JSONPath subset for string leaves, such as "
            "$.description or $.comments[*].body."
        ),
    )
    json_value_min_tokens: int = Field(
        default=200,
        ge=1,
        le=1_000_000,
        description="Minimum estimated tokens for an eligible JSON string.",
    )
    json_value_max_reduction: float = Field(
        default=0.25,
        ge=0.0,
        le=1.0,
        description="Maximum accepted token reduction for each JSON string.",
    )
    json_value_max_values: int = Field(
        default=8,
        ge=1,
        le=100,
        description="Maximum JSON string values compressed in one request.",
    )


class EvaluationConstraints(BaseModel):
    required_substrings: list[str] = Field(default_factory=list)
    required_whitespace_insensitive_substrings: list[str] = Field(default_factory=list)
    forbidden_substrings: list[str] = Field(default_factory=list)
    required_json_keys: list[str] = Field(default_factory=list)


class CompressRequest(BaseModel):
    tenant_id: str | None = Field(
        default=None,
        description="Tenant identity for request-scoped compression settings.",
    )
    tenant_profile: TenantCompressionSettings | None = Field(
        default=None,
        description="Tenant-specific compression rules supplied by the API caller.",
    )
    text: str = Field(..., min_length=1, description="Text to compress.")
    input_format: InputFormat = Field(
        default="auto",
        description=(
            "Input classification. Use html for fetched page source that should "
            "bypass automatic document sniffing."
        ),
    )
    html_mode: HtmlMode = Field(
        default="visible_text",
        description=(
            "For input_format=html, visible_text removes markup and non-visible "
            "page machinery before compression; verbatim protects the HTML source."
        ),
    )
    protection_mode: ProtectionMode = Field(
        default="hybrid",
        description=(
            "hybrid automatically protects safety-sensitive prose and exact values; "
            "explicit_first automatically protects only machine-critical syntax and "
            "expects callers to wrap other exact text in <nocompress>."
        ),
    )
    aggressiveness: float = Field(
        default=DEFAULT_AGGRESSIVENESS,
        ge=0.0,
        le=1.0,
        description="0.0 keeps almost everything; 1.0 is most aggressive.",
    )
    mode: CompressionMode | None = Field(
        default=None,
        description=(
            "Compression path. Omit on /compress for legacy model-force behavior; "
            "use deterministic to skip LLMLingua."
        ),
    )
    latency_budget_ms: float | None = Field(
        default=None,
        ge=0.0,
        description="Optional synchronous latency budget for model_auto gating.",
    )
    cache: bool = Field(
        default=True,
        description=(
            "Allow bounded response caching. Set false, or send "
            "Cache-Control: no-store, to opt out."
        ),
    )
    allow_cpu_model_auto: bool | None = Field(
        default=None,
        description=(
            "Debug override for /compress: allow explicit model_auto requests "
            "to call LLMLingua on CPU when the ROI gate passes."
        ),
    )
    min_model_candidate_tokens: int | None = Field(
        default=None,
        ge=0,
        le=2_000_000,
        description=(
            "Authorized benchmark override for the model_auto candidate-token "
            "floor. Omit to use the deployment's CPU/GPU-aware default."
        ),
    )
    model_chunk_chars: int | None = Field(
        default=None,
        ge=4_000,
        le=96_000,
        description=(
            "Authorized /compress benchmark override for the outer LLMLingua "
            "chunk-size cap in characters. Omit to use the deployment default."
        ),
    )
    include_sections: bool = Field(
        default=False,
        description=(
            "Include per-section UI/debug output and word labels. "
            "Disabled by default to reduce latency and payload size."
        ),
    )
    include_diagnostics: bool = Field(
        default=False,
        description="Include phase-level timing and request-shape diagnostics.",
    )
    include_detailed_analytics: bool = Field(
        default=True,
        description=(
            "When diagnostics are enabled, also build exact stage text, hashes, "
            "transform provenance, and integrity analytics. Disable for "
            "production-path latency benchmarks."
        ),
    )
    apply_deterministic_transforms: bool = Field(
        default=True,
        description=(
            "Apply deterministic preprocessing before the model. Benchmark paired "
            "conditions may disable it; production callers should normally leave it on."
        ),
    )
    evaluate_disabled_transforms: bool = Field(
        default=False,
        description=(
            "Evaluate disabled deterministic transforms without changing output. "
            "Intended for authorized benchmark diagnostics only."
        ),
    )
    allow_inline_json_compression_paths: bool = Field(
        default=False,
        description=(
            "Profiler/debug opt-in allowing <compress-json paths=\"...\"> to "
            "select string leaves without a tenant policy. The v1 production "
            "endpoints do not expose this option."
        ),
    )
    evaluation_constraints: EvaluationConstraints | None = Field(
        default=None,
        description=(
            "Non-influencing benchmark checks evaluated after compression. These do "
            "not add force-keep tokens or otherwise alter compression."
        ),
    )
    experiment_profile: str | None = Field(
        default=None,
        description=(
            "Allowlisted debug/benchmark experiment profile. Not available on "
            "the v1 production API."
        ),
    )

    @field_validator("experiment_profile")
    @classmethod
    def validate_experiment_profile(cls, value: str | None) -> str | None:
        if value is not None and value not in EXPERIMENT_PROFILE_IDS:
            raise ValueError(
                "experiment_profile must be one of: "
                + ", ".join(EXPERIMENT_PROFILE_IDS)
            )
        return value


class LabeledToken(BaseModel):
    text: str
    kept: bool


class OutputSection(BaseModel):
    text: str
    kind: str
    compressed: bool
    protected: bool
    labeled_tokens: list[LabeledToken] = Field(default_factory=list)


class CompressionTimingResponse(BaseModel):
    total_ms: float
    target_rate_ms: float
    preprocessing_ms: float
    force_drop_ms: float
    segment_selection_ms: float
    model_load_ms: float
    model_input_ms: float
    force_tokens_ms: float
    llmlingua_ms: float
    placeholder_validation_ms: float
    model_expand_ms: float
    uncompressed_expand_ms: float
    token_estimate_ms: float
    model_gate_ms: float = 0.0
    diagnostics_ms: float = 0.0
    other_ms: float = 0.0


class CompressionDiagnosticsResponse(BaseModel):
    timings: CompressionTimingResponse
    input_chars: int
    output_chars: int
    segment_count: int
    compressible_segment_count: int
    model_segment_count: int
    skipped_segment_count: int
    placeholder_count: int
    model_input_chars: int
    segment_kinds: dict[str, int]
    llmlingua_called: bool
    fallback_used: bool
    fallback_reason: str | None = None
    model_chunk_count: int = 0
    llmlingua_call_count: int = 0
    skipped_model_chunk_count: int = 0
    chunk_placeholder_max: int = 0
    chunk_placeholder_avg: float = 0.0
    chunk_chars_max: int = 0
    deterministic_original_tokens: int = 0
    deterministic_output_tokens: int = 0
    deterministic_tokens_saved: int = 0
    deterministic_reduction: float = 0.0
    deterministic_input_chars: int = 0
    deterministic_output_chars: int = 0
    preprocessing_tokens_saved: int = 0
    force_drop_tokens_saved: int = 0
    whitespace_tokens_saved: int = 0
    toon_tokens_saved: int = 0
    json_minify_tokens_saved: int = 0
    html_markdown_tokens_saved: int = 0
    nocompress_wrapper_tokens_saved: int = 0
    skipped_model_candidate_tokens: int = 0
    literal_placeholder_count: int = 0
    literal_placeholder_tokens_saved: int = 0
    model_incremental_tokens_saved: int = 0
    model_incremental_reduction: float = 0.0
    protected_segment_count: int = 0
    toon_segment_count: int = 0
    json_minified_segment_count: int = 0
    duplicate_block_candidate_count: int = 0
    duplicate_block_candidate_tokens: int = 0
    duplicate_wrapper_alias_count: int = 0
    duplicate_wrapper_alias_tokens_saved: int = 0
    compression_mode: str = "model_force"
    compression_path: str = "unchanged"
    model_gate_decision: str = "run"
    model_gate_reason: str | None = None
    model_candidate_tokens: int = 0
    model_candidate_chars: int = 0
    model_expected_incremental_savings_tokens: int = 0
    model_expected_incremental_reduction: float = 0.0
    model_projected_latency_ms: float | None = None
    model_projected_chunk_count: int = 0
    protected_density: float = 0.0
    structured_density: float = 0.0
    identifier_density: float = 0.0
    analytics: DetailedAnalytics | None = None
    experiment_profile: str = "baseline"
    output_rollback_count: int = 0
    output_rollback_reason: str | None = None
    rejected_output_sha256: str | None = None


class TokenSavingsResponse(BaseModel):
    original_tokens: int
    after_deterministic_tokens: int
    final_tokens: int
    deterministic_tokens_saved: int
    model_incremental_tokens_saved: int
    total_tokens_saved: int
    deterministic_reduction: float
    model_incremental_reduction: float
    total_reduction: float
    model_stage: str
    model_ran: bool
    fallback_used: bool
    attribution_residual_tokens: int
    token_estimator: str


class CompressResponse(BaseModel):
    compressed_text: str
    original_tokens: int
    compressed_tokens: int
    reduction: float
    aggressiveness: float
    target_rate: float
    model: str
    tenant_id: str
    compression_profile: str
    compression_profile_source: str
    training_sample_recorded: bool = False
    token_estimator: str = Field(default=REGEX_TOKEN_ESTIMATOR)
    compression_mode: str = "model_force"
    compression_path: str = "unchanged"
    token_savings: TokenSavingsResponse
    warnings: list[str] = Field(default_factory=list)
    elapsed_ms: float
    labeled_tokens: list[LabeledToken] = Field(default_factory=list)
    output_sections: list[OutputSection] = Field(default_factory=list)
    diagnostics: CompressionDiagnosticsResponse | None = None
    experiment_profile: str = "baseline"


class V1ToolResultCompressionSettings(BaseModel):
    mode: ToolResultCompressionMode = Field(
        default="deterministic",
        description="Tool results start deterministic-only; model_auto is explicit opt-in.",
    )
    aggressiveness: AggressivenessValue = Field(default=DEFAULT_AGGRESSIVENESS)
    min_tokens: int = Field(
        default=8_000,
        ge=1,
        le=2_000_000,
        description="Minimum tool-result text size eligible for compression.",
    )
    max_reduction: float = Field(
        default=0.15,
        ge=0.0,
        le=1.0,
        description="Rollback the tool result when candidate reduction exceeds this bound.",
    )
    rollout_mode: ToolResultRolloutMode = Field(
        default="shadow",
        description="Shadow measures candidates but returns the original tool result.",
    )
    rollout_percentage: float = Field(
        default=100.0,
        ge=0.0,
        le=100.0,
        description="Stable percentage of rollout keys selected for tool-result evaluation.",
    )
    rollout_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=256,
        description=(
            "Optional stable cohort key. It is hashed for selection and is never logged "
            "or forwarded downstream."
        ),
    )


class V1CompressionSettings(BaseModel):
    record_templates_shadow: bool = Field(
        default=False, strict=True,
        description="Measure templates in user, developer and system text only. Excludes tools and never returns the candidate.",
    )
    mode: CompressionMode | None = Field(
        default=None,
        description=(
            "deterministic skips LLMLingua, model_auto uses the ROI gate, and "
            "model_force runs LLMLingua when safety and segment gates allow."
        ),
    )
    aggressiveness: AggressivenessValue | RoleAggressivenessSettings | None = Field(
        default=None,
        description=(
            "0.0 keeps almost everything; 1.0 is most aggressive. "
            "For /v1/messages/compress, may be a per-role object such as "
            '{"user": 0.5, "system": 0.5, "tool": 0.5}.'
        ),
    )
    latency_budget_ms: float | None = Field(
        default=None,
        ge=0.0,
        description="Optional synchronous latency budget for model_auto gating.",
    )
    protection_mode: ProtectionMode = Field(
        default="hybrid",
        description=(
            "hybrid retains automatic critical-clause and exact-value shielding; "
            "explicit_first limits automatic shielding to machine-critical syntax "
            "and honors explicit <nocompress> sections."
        ),
    )
    cache: bool = Field(
        default=True,
        description=(
            "Allow bounded response and per-content caching. Set false, or send "
            "Cache-Control: no-store, to opt out."
        ),
    )
    fail_open: bool = Field(
        default=True,
        description=(
            "For message compression, preserve the original request if the compressor "
            "is unavailable."
        ),
    )
    tool_result_policy: V1ToolResultCompressionSettings | None = Field(
        default=None,
        description=(
            "Conservative opt-in policy for plain-text tool results. Tool metadata and "
            "structured payloads remain protected."
        ),
    )
    input_format: InputFormat = Field(
        default="auto",
        description=(
            "Input classification. Use html for fetched page source that should "
            "bypass automatic document sniffing."
        ),
    )
    html_mode: HtmlMode = Field(
        default="visible_text",
        description=(
            "For input_format=html, visible_text removes markup and non-visible "
            "page machinery; verbatim protects the HTML source."
        ),
    )
    compact_empty_user_messages: bool = Field(
        default=False,
        description="Drop empty user messages before text compression.",
    )
    compact_duplicate_user_text_parts: bool = Field(
        default=False,
        description="Drop exact duplicate user text parts within the same request.",
    )

    @field_validator("aggressiveness")
    @classmethod
    def validate_role_aggressiveness_keys(
        cls,
        value: AggressivenessValue | RoleAggressivenessSettings | None,
    ) -> AggressivenessValue | RoleAggressivenessSettings | None:
        if not isinstance(value, dict):
            return value
        if any(not role.strip() for role in value):
            raise ValueError("aggressiveness role keys must be non-empty strings")
        return value


class V1CompressRequest(BaseModel):
    tenant_id: str | None = Field(
        default=None,
        description="Tenant identity. X-Tenant-ID may be used instead.",
    )
    tenant_profile: TenantCompressionSettings | None = Field(
        default=None,
        description="Tenant-specific compression rules supplied by the API caller.",
    )
    model: str = Field(default="bear-2", description="Accepted for request compatibility.")
    input: str = Field(..., min_length=1, description="Text to compress.")
    compression_settings: V1CompressionSettings | None = None


class V1CompressResponse(BaseModel):
    output: str
    output_tokens: int
    input_tokens: int
    original_input_tokens: int
    tokens_saved: int
    compression_ratio: float
    token_estimator: str = Field(default=REGEX_TOKEN_ESTIMATOR)
    downstream_estimated_input_tokens: int | None = None
    downstream_estimated_output_tokens: int | None = None
    downstream_token_estimator: str | None = None
    compression_time: float
    tenant_id: str
    compression_profile: str
    compression_profile_source: str
    training_sample_recorded: bool = False
    warnings: list[str] = Field(default_factory=list)


class V1Message(BaseModel):
    role: str = Field(..., description="Vendor-style chat message role.")
    content: Any = Field(default=None, description="String content or content parts.")

    model_config = ConfigDict(extra="allow")


class V1MessagesCompressRequest(BaseModel):
    tenant_id: str | None = Field(
        default=None,
        description="Tenant identity. X-Tenant-ID may be used instead.",
    )
    tenant_profile: TenantCompressionSettings | None = Field(
        default=None,
        description="Tenant-specific compression rules supplied by the API caller.",
    )
    model: str = Field(
        default="bear-2",
        description="Accepted for request compatibility and preserved in output.",
    )
    messages: list[dict[str, Any]] = Field(..., min_length=1)
    compression_settings: V1CompressionSettings | None = None

    model_config = ConfigDict(extra="allow")

    @field_validator("messages", mode="before")
    @classmethod
    def validate_mixed_messages(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return value
        normalized: list[dict[str, Any]] = []
        for item in value:
            if isinstance(item, V1Message):
                item = item.model_dump(exclude_unset=True)
            if not isinstance(item, dict):
                raise ValueError("each message item must be an object")
            item_type = item.get("type")
            is_typed_non_message = (
                isinstance(item_type, str) and item_type != "message"
            )
            if not is_typed_non_message and not isinstance(item.get("role"), str):
                raise ValueError("message.role must be a string")
            normalized.append(item)
        return normalized


class V1MessageCompressionStats(BaseModel):
    index: int
    role: str
    item_type: str = "message"
    original_tokens: int
    compressed_tokens: int
    tokens_saved: int
    compression_applied: bool
    compressed: bool
    text_parts: int
    compressed_text_parts: int
    skipped_reason: str | None = None
    content_cache_hits: int = 0
    content_cache_misses: int = 0
    content_cache_stores: int = 0
    candidate_tokens_saved: int = 0
    candidate_reduction: float = 0.0
    tool_result_action: str | None = None


class V1MessagesCompressResponse(BaseModel):
    template_shadow: TemplateShadow | None = Field(default=None, exclude_if=lambda value: value is None)
    compressed_request: dict[str, Any]
    messages: list[dict[str, Any]]
    input_tokens: int
    output_tokens: int
    original_input_tokens: int
    tokens_saved: int
    compression_ratio: float
    compression_time: float
    user_input_tokens: int
    user_output_tokens: int
    user_tokens_saved: int
    non_user_tokens_preserved: int
    token_estimator: str = Field(default=REGEX_TOKEN_ESTIMATOR)
    downstream_estimated_input_tokens: int | None = None
    downstream_estimated_output_tokens: int | None = None
    downstream_token_estimator: str | None = None
    tenant_id: str
    compression_profile: str
    compression_profile_source: str
    training_sample_recorded: bool = False
    message_stats: list[V1MessageCompressionStats]
    warnings: list[str] = Field(default_factory=list)
    fail_open_used: bool = False


class V1ResponsesCompressRequest(BaseModel):
    tenant_id: str | None = Field(
        default=None,
        description="Tenant identity. X-Tenant-ID may be used instead.",
    )
    tenant_profile: TenantCompressionSettings | None = Field(
        default=None,
        description="Tenant-specific compression rules supplied by the API caller.",
    )
    model: str = Field(
        default="bear-2",
        description="OpenAI Responses model value, preserved in compressed_request.",
    )
    input: str | list[Any] = Field(
        ...,
        description="Native OpenAI Responses string or heterogeneous input array.",
    )
    compression_settings: V1CompressionSettings | None = None

    model_config = ConfigDict(extra="allow")


class V1ResponseContentPartCompressionStats(BaseModel):
    index: int
    type: str
    original_tokens: int
    compressed_tokens: int
    tokens_saved: int
    compressed: bool
    preserved: bool
    skipped_reason: str | None = None


class V1ResponseItemCompressionStats(BaseModel):
    index: int
    type: str
    role: str | None = None
    original_tokens: int
    compressed_tokens: int
    tokens_saved: int
    compression_applied: bool
    compressed: bool
    preserved: bool
    skipped_reason: str | None = None
    text_parts: int = 0
    compressed_text_parts: int = 0
    content_parts: list[V1ResponseContentPartCompressionStats] = Field(
        default_factory=list
    )
    content_cache_hits: int = 0
    content_cache_misses: int = 0
    content_cache_stores: int = 0


class V1ResponsesCompressResponse(BaseModel):
    template_shadow: TemplateShadow | None = Field(default=None, exclude_if=lambda value: value is None)
    compressed_request: dict[str, Any]
    input: str | list[Any]
    input_tokens: int
    output_tokens: int
    original_input_tokens: int
    tokens_saved: int
    compression_ratio: float
    compression_time: float
    token_estimator: str = Field(default=REGEX_TOKEN_ESTIMATOR)
    downstream_estimated_input_tokens: int | None = None
    downstream_estimated_output_tokens: int | None = None
    downstream_token_estimator: str | None = None
    tenant_id: str
    compression_profile: str
    compression_profile_source: str
    training_sample_recorded: bool = False
    item_stats: list[V1ResponseItemCompressionStats]
    warnings: list[str] = Field(default_factory=list)
    fail_open_used: bool = False


class HealthResponse(BaseModel):
    status: str
    deployment_version: str
    deployment_timestamp: str
    model: str
    model_loaded: bool
    runtime: dict[str, Any] = Field(default_factory=dict)


class TokenEstimateRequest(BaseModel):
    text: str = Field(default="", description="Text to estimate.")
    model: str | None = Field(
        default=None,
        description=(
            "Optional downstream model name. Omit to use the compression model "
            "tokenizer/fallback."
        ),
    )


class TokenEstimateResponse(BaseModel):
    tokens: int
    token_estimator: str
    tokenizer_backed: bool


class EvalCaseResponse(BaseModel):
    id: str
    title: str
    category: str
    description: str
    text: str
    default_aggressiveness: float
    required_substrings: list[str] = Field(default_factory=list)
    required_whitespace_insensitive_substrings: list[str] = Field(default_factory=list)
    forbidden_substrings: list[str] = Field(default_factory=list)
    expected_section_kinds: list[str] = Field(default_factory=list)
    target_min_reduction: float | None = None
    max_elapsed_ms: float | None = None


class EvalRunRequest(BaseModel):
    case_ids: list[str] | None = Field(
        default=None,
        description="Case ids to run. Runs every case when omitted or empty.",
    )
    aggressiveness: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Optional aggressiveness override for every selected case.",
    )


class EvalQualityCheckResponse(BaseModel):
    id: str
    label: str
    passed: bool
    severity: str
    detail: str


class EvalRunCaseResponse(BaseModel):
    case_id: str
    title: str
    category: str
    passed: bool
    compressed_text: str
    original_tokens: int
    compressed_tokens: int
    reduction: float
    aggressiveness: float
    target_rate: float
    model: str
    elapsed_ms: float
    checks: list[EvalQualityCheckResponse]
    output_sections: list[OutputSection] = Field(default_factory=list)


class EvalRunResponse(BaseModel):
    passed: bool
    total_cases: int
    passed_cases: int
    failed_cases: int
    results: list[EvalRunCaseResponse]
