from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

LanguageCode = Literal["en-IN", "hi-IN", "te-IN", "ta-IN", "mr-IN"]
StateCode = Literal["TN", "AP", "MH", "MP", "UP"]
OrderStatus = Literal[
    "DRAFT",
    "NEEDS_CLARIFICATION",
    "VALIDATING",
    "PENDING_APPROVAL",
    "APPROVED",
    "CONFIRMED",
    "PARTIALLY_FULFILLED",
    "FULFILLED",
    "CANCELLED",
    "REJECTED",
]


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2)
    password: str = Field(..., min_length=4)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3)
    full_name: str = Field(..., min_length=2)
    email: str = Field(..., min_length=5)
    phone: str = Field(..., min_length=6)
    password: str = Field(..., min_length=8)
    role_code: Literal[
        "PLATFORM_ADMIN",
        "DISTRIBUTOR_ADMIN",
        "DISTRIBUTOR_MANAGER",
        "ORDER_STAFF",
        "SALES_REP",
        "RETAILER",
    ]
    distributor_id: str
    dealer_code: Optional[str] = None
    preferred_language: LanguageCode = "en-IN"
    preferred_state: StateCode = "MH"


class UserPreferencesUpdate(BaseModel):
    preferred_language: Optional[LanguageCode] = None
    preferred_state: Optional[StateCode] = None


class DealerCreateRequest(BaseModel):
    dealer_code: Optional[str] = None
    business_name: str = Field(..., min_length=2)
    owner_name: str = Field(..., min_length=2)
    phone: str = Field(..., min_length=6)
    email: str = ""
    district: str = Field(..., min_length=2)
    state_code: StateCode
    preferred_language: LanguageCode = "en-IN"
    delivery_hub: str = Field(..., min_length=3)
    tier: Literal["Gold", "Silver", "Standard"] = "Standard"
    payment_terms: Literal["ADVANCE", "NET_15", "NET_30", "NET_45"] = "NET_30"
    credit_limit_inr: float = Field(..., ge=0)
    gstin: str = Field(..., min_length=10)
    status: Literal["ACTIVE", "INACTIVE", "HOLD"] = "ACTIVE"


class DealerUpdateRequest(BaseModel):
    business_name: Optional[str] = None
    owner_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    district: Optional[str] = None
    state_code: Optional[StateCode] = None
    preferred_language: Optional[LanguageCode] = None
    delivery_hub: Optional[str] = None
    tier: Optional[Literal["Gold", "Silver", "Standard"]] = None
    payment_terms: Optional[Literal["ADVANCE", "NET_15", "NET_30", "NET_45"]] = None
    credit_limit_inr: Optional[float] = Field(default=None, ge=0)
    status: Optional[Literal["ACTIVE", "INACTIVE", "HOLD"]] = None


class ProductCreateRequest(BaseModel):
    sku: str = Field(..., min_length=3)
    name: str = Field(..., min_length=2)
    category: Literal["Fertilizer", "Seed", "Crop Protection", "Micronutrient", "Other"]
    manufacturer: str = Field(..., min_length=2)
    brand: str = Field(..., min_length=2)
    active_ingredient: str = Field(..., min_length=2)
    pack_size: float = Field(..., gt=0)
    unit: str = Field(..., min_length=1)
    allowed_units: list[str] = Field(default_factory=lambda: ["bags"])
    gst_percent: float = Field(5.0, ge=0, le=28)
    min_order_qty: float = Field(1.0, gt=0)
    max_order_qty: float = Field(1000.0, gt=0)
    requires_whole_units: bool = True


class ProductAliasCreateRequest(BaseModel):
    language_code: LanguageCode
    alias_text: str = Field(..., min_length=1)
    is_ambiguous_group: Optional[str] = None


class InventoryMovementRequest(BaseModel):
    sku: str = Field(..., min_length=2)
    warehouse_code: str = Field(..., min_length=2)
    movement_type: Literal["GOODS_RECEIVED", "ADJUSTMENT", "DAMAGED"]
    quantity: float = Field(..., gt=0)
    batch_no: str = "BATCH-STD-01"
    notes: str = ""


class PriceUpdateRequest(BaseModel):
    sku: str = Field(..., min_length=2)
    unit_price_inr: float = Field(..., gt=0)
    discount_percent: float = Field(0.0, ge=0, le=50)
    tax_percent: float = Field(5.0, ge=0, le=28)
    reason: str = "Manual price update"


class OrderItemInput(BaseModel):
    sku_query: str = Field(..., min_length=1)
    quantity: float = Field(..., gt=0)
    unit: str = Field(..., min_length=1)


class OrderCreateRequest(BaseModel):
    dealer_query: str = Field(..., min_length=1)
    items: list[OrderItemInput] = Field(..., min_length=1)
    delivery_location: Optional[str] = None
    delivery_date: Optional[str] = None
    priority: Literal["standard", "urgent", "scheduled"] = "standard"
    crop_code: Optional[str] = None
    source_language: LanguageCode = "en-IN"
    notes: str = ""
    idempotency_key: Optional[str] = None
    allow_partial_fulfilment: bool = False
    conversation_id: Optional[str] = None


class OrderApprovalRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    notes: str = ""


class OrderCancelRequest(BaseModel):
    reason: str = Field(..., min_length=2)


class FulfilmentActionRequest(BaseModel):
    action: Literal["PREPARE_DISPATCH", "MARK_IN_TRANSIT", "CONFIRM_DELIVERY", "CANCEL"]
    vehicle_ref: Optional[str] = None
    notes: str = ""


class ConversationTurnRequest(BaseModel):
    conversation_id: Optional[str] = None
    utterance: str = ""
    ui_language: LanguageCode = "en-IN"
    state_code: StateCode = "MH"
    dealer_code: Optional[str] = None
    idempotency_key: Optional[str] = None
    allow_partial_fulfilment: bool = False
    channel: Literal["TEXT", "VOICE_TRANSCRIPT", "LIVE_AUDIO", "MULTIMODAL"] = "TEXT"
    audio_b64: Optional[str] = None
    audio_mime_type: str = "audio/wav"
    image_b64: Optional[str] = None
    image_mime_type: str = "image/jpeg"


class StateCropConfigUpdate(BaseModel):
    is_supported: bool
    significance_level: Literal["MAJOR", "MODERATE", "MINOR", "NEGLIGIBLE"]
    notes: str = ""


class CropCalendarCreateRequest(BaseModel):
    state_code: StateCode
    crop_code: Literal["RICE", "WHEAT", "COTTON", "CHILLI", "BANANA"]
    season: Literal["Kharif", "Rabi", "Summer", "Perennial/Annual"]
    sowing_window: str = Field(..., min_length=3)
    growing_window: str = Field(..., min_length=3)
    harvest_window: str = Field(..., min_length=3)
    notes: str = ""


class RoiInput(BaseModel):
    orders_per_day: float = Field(120, ge=1, le=50000)
    manual_minutes_per_order: float = Field(8.5, ge=0.5, le=120)
    assisted_minutes_per_order: float = Field(2.0, ge=0.2, le=120)
    working_days_per_year: int = Field(300, ge=1, le=366)


class RoiOutput(BaseModel):
    is_illustrative_estimate: bool = True
    disclaimer: str = (
        "All inputs and outputs are illustrative operational estimates for planning, "
        "not measured customer outcomes."
    )
    annual_orders: int
    annual_manual_hours: float
    annual_assisted_hours: float
    estimated_hours_saved: float
    estimated_time_savings_percent: float
