# Auto-Krishak — Presentation Slide Content

> **Note:** All sample dealer/order figures are synthetic demonstration records, and ROI model numbers are illustrative planning estimates.

---

## Slide 1: Title & Core Proposition
- **Title:** Auto-Krishak
- **Subtitle:** Voice-Driven Agentic Operations for Agricultural Input Distribution
- **One-Line Pitch:** Turning messy dealer voice calls into validated, confirmed, and audited agricultural input orders and depot dispatches in real time.

## Slide 2: The Operational Problem in Agri-Input Sales
- Seasonal planting windows create intense call spikes from thousands of rural agro-dealers ordering fertilizers, seeds, and crop protection products.
- Manual phone and WhatsApp order taking causes:
  - Pack-size and SKU ambiguity (e.g., 500ml vs. 1L fungicide bottles).
  - Unchecked warehouse promises (`on_hand` vs. `reserved` stock).
  - Missed credit-hold checks and inconsistent tier/GST pricing.
  - Duplicate entries and lack of transaction auditability.

## Slide 3: Why Gemini Live Native Audio + Deterministic Python
- **Native Bidirectional Audio (`google-genai` Live API):** Sub-second speech understanding and spoken read-back without brittle STT -> LLM -> TTS cascades, supporting natural barge-in interruptions.
- **Strict Separation of Responsibility:**
  - **Gemini Live** handles conversational intent, clarification dialogue, tool coordination, and spoken read-back.
  - **Deterministic Python + Pydantic + SQLite** owns dealer validation, SKU resolution, stock checks, pricing, idempotency, and atomic order/dispatch commits.

## Slide 4: End-to-End Order Execution Workflow
1. Dealer speaks order over browser 16kHz PCM WebSocket stream.
2. Gemini Live invokes deterministic tools: `identify_dealer`, `identify_product_sku`, `validate_quantity_and_unit`, `check_inventory_availability`.
3. Ambiguous or missing details trigger immediate voice clarification.
4. `prepare_order_preview` computes tier discount, GST, credit availability, and generates a `confirmation_token` + read-back script.
5. Assistant speaks the complete summary aloud and waits for **explicit dealer confirmation**.
6. `execute_confirmed_order` atomically creates the Order, reserves warehouse inventory, schedules a Dispatch Request, and logs an immutable audit event.

## Slide 5: Safety, Reliability & Guardrails
- **Explicit Confirmation Gate:** `execute_confirmed_order(dealer_confirmed=False)` refuses execution.
- **Idempotency Protection:** Duplicate confirmation tokens or idempotency keys return `DUPLICATE_PREVENTED` without double-reserving stock.
- **Credit & Stock Guardrails:** Blocked `HOLD` dealers and insufficient inventory requests are stopped before commit.
- **Honest Connectivity & Demo Fallback:** Live status strictly reflects real WebSocket/API state; deterministic Demo Mode enables offline testing without fabricating live sessions.

## Slide 6: Enterprise Operations Console & Illustrative Unit Economics
- **8 Operational Views:** Dashboard, Live Voice Order Desk, Dealer Network, Product Catalogue, Inventory & Stock, Orders & Dispatch, Transaction Audit, and Unit Economics Calculator.
- **Illustrative Planning Model (Editable in App):**
  - Example baseline: 120 orders/day × 300 days = 36,000 orders/year.
  - At an illustrative 8.5 min manual vs. 2.0 min assisted per order, the planning model estimates 3,900 hours/year saved (~76.47% time reduction) — clearly labeled as an illustrative estimate rather than measured field data.
