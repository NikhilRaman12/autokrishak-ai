from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class Dealer(BaseModel):
    dealer_code: str
    business_name: str
    owner_name: str
    phone: str
    district: str
    state: str
    delivery_hub: str
    tier: Literal["Gold", "Silver", "Standard"]
    credit_limit_inr: float
    credit_used_inr: float
    gstin: str
    status: Literal["ACTIVE", "HOLD"]
    is_synthetic: bool = True


class ProductSKU(BaseModel):
    sku: str
    name: str
    category: Literal["Fertilizer", "Seed", "Crop Protection"]
    brand: str
    active_ingredient: str
    pack_size: float
    unit: str
    allowed_units: list[str]
    unit_price_inr: float
    gst_percent: float
    min_order_qty: float
    max_order_qty: float
    requires_whole_units: bool = True
    is_synthetic: bool = True


class InventoryRecord(BaseModel):
    sku: str
    warehouse_code: str
    warehouse_name: str
    on_hand_qty: float
    reserved_qty: float
    available_qty: float
    reorder_level: float
    unit: str
    updated_at: str
    is_synthetic: bool = True


class OrderItemRequest(BaseModel):
    sku_query: str = Field(..., min_length=1)
    quantity: float = Field(..., gt=0)
    unit: str = Field(..., min_length=1)


class OrderItemValidated(BaseModel):
    sku: str
    product_name: str
    category: str
    quantity: float
    unit: str
    unit_price_inr: float
    discount_percent: float
    gst_percent: float
    line_subtotal_inr: float
    line_tax_inr: float
    line_total_inr: float


class OrderPreviewRequest(BaseModel):
    dealer_query: str = Field(..., min_length=1)
    items: list[OrderItemRequest] = Field(..., min_length=1)
    delivery_location: Optional[str] = None
    delivery_date: Optional[str] = None
    priority: Literal["standard", "urgent", "scheduled"] = "standard"
    notes: str = ""
    idempotency_key: Optional[str] = None


class OrderPreviewResponse(BaseModel):
    status: Literal["READY_FOR_CONFIRMATION", "NEEDS_CLARIFICATION", "VALIDATION_ERROR"]
    confirmation_token: Optional[str] = None
    idempotency_key: str
    dealer: Optional[Dealer] = None
    items: list[OrderItemValidated] = Field(default_factory=list)
    delivery_location: Optional[str] = None
    delivery_date: Optional[str] = None
    priority: str = "standard"
    notes: str = ""
    subtotal_inr: float = 0.0
    discount_inr: float = 0.0
    tax_inr: float = 0.0
    grand_total_inr: float = 0.0
    voice_readback_script: str = ""
    clarification_questions: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ConfirmOrderRequest(BaseModel):
    confirmation_token: str = Field(..., min_length=1)
    dealer_confirmed: bool
    confirmation_utterance: str = ""
    idempotency_key: Optional[str] = None


class OrderExecutionResponse(BaseModel):
    status: Literal["CONFIRMED", "DUPLICATE_PREVENTED", "CONFIRMATION_REQUIRED", "FAILED"]
    order_id: Optional[str] = None
    dispatch_id: Optional[str] = None
    idempotency_key: str
    dealer_code: Optional[str] = None
    dealer_name: Optional[str] = None
    grand_total_inr: float = 0.0
    delivery_location: Optional[str] = None
    delivery_date: Optional[str] = None
    dispatch_status: Optional[str] = None
    message: str
    items: list[OrderItemValidated] = Field(default_factory=list)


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


class DemoTurnRequest(BaseModel):
    session_id: str = "demo-session-1"
    utterance: str = Field(..., min_length=1)


class DemoTurnResponse(BaseModel):
    mode: str = "DEMO_DETERMINISTIC"
    assistant_reply: str
    tool_events: list[dict[str, Any]] = Field(default_factory=list)
    order_preview: Optional[dict[str, Any]] = None
    order_execution: Optional[dict[str, Any]] = None
