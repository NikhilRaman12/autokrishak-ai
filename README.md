# AUTO-KRISHAK
### Voice-Driven Agentic Operations for Agricultural Input Distribution

Auto-Krishak is an enterprise operations platform that enables agricultural input distributors and their dealer networks to receive, validate, confirm, and execute fertilizer, seed, and crop-protection orders through real-time voice conversations backed by deterministic Python transaction workflows.

> **Synthetic Data Notice:** All pre-seeded dealers, SKUs, warehouse inventory figures, sample orders, and audit records in this repository are synthetic demonstration data.

---

## Project Overview

Agricultural input distribution runs on high-frequency, seasonal order spikes across regional dealers ordering fertilizers (Urea, DAP, MOP, NPK), hybrid seeds, and crop protection chemicals. Traditional order capture relies on manual phone calls, fragmented WhatsApp messages, and error-prone spreadsheet/ERP entry—leading to SKU pack-size mismatches, unverified stock promises, credit-limit breaches, and delayed dispatch scheduling.

Auto-Krishak solves this single high-friction workflow end to end:
- **Real-Time Native Voice Capture:** Connects directly to the **Google Gemini Live API** (`gemini-2.5-flash-native-audio-preview-12-2025`) over bidirectional WebSockets (`16kHz` 16-bit PCM input / `24kHz` 16-bit PCM output) with natural barge-in support and no cascaded STT/TTS pipeline.
- **Deterministic Business Execution:** Gemini coordinates tool calls and natural spoken read-back, while Python + Pydantic + SQLite own every validation rule, stock check, GST/tier-discount calculation, credit limit check, idempotency guard, and atomic database write.
- **Explicit Confirmation Gate:** No order, inventory reservation, or dispatch request can ever execute without explicit dealer confirmation following a complete spoken order summary.

---

## Problem Statement & Target Users

### Operational Bottlenecks Addressed
1. **Ambiguous Verbal Orders:** Dealers frequently ask for generic items (*"10 bottles of fungicide"*) without specifying pack size (`500ml` vs `1L`) or exact SKU.
2. **Stock & Credit Blind Spots:** Manual phone operators accept orders without real-time visibility into `on_hand - reserved` warehouse inventory or dealer credit holds.
3. **Duplicate & Unaudited Transactions:** Re-sent messages or dropped calls result in duplicate dispatches and zero audit trail.

### Target Users
- **Regional Agri-Input Distributors & Depot Managers:** Supervise inventory reservations, credit controls, and vehicle dispatch queues.
- **Inside Sales / Order Desk Coordinators:** Monitor live voice sessions, review order previews, and audit transaction history.
- **Agricultural Input Dealers:** Place, clarify, and confirm replenishment orders by speaking naturally.

---

## Architecture Diagram

```mermaid
flowchart LR
    Dealer["Dealer / Operator Browser\n(React + Vite + Web Audio API)"]
    WS["FastAPI WebSocket Bridge\n(/ws/live: 16kHz PCM In / 24kHz PCM Out)"]
    Gemini["Google Gemini Live API\n(Native Audio + Tool Calling)"]
    Tools["Deterministic Python Tools\n(Pydantic Validation & Business Rules)"]
    DB[("SQLite Database\n(Dealers, SKUs, Inventory,\nOrders, Dispatches, Audit Logs)")]

    Dealer <-->|"Bidirectional Audio & JSON Events"| WS
    WS <-->|"client.aio.live.connect"| Gemini
    Gemini -->|"Function Calls"| WS
    WS -->|"Dispatch"| Tools
    Tools <-->|"BEGIN IMMEDIATE Transactions"| DB
    Tools -->|"Structured Tool Results"| WS
    WS -->|"send_tool_response"| Gemini
```

---

## Agent Workflow Diagram

```mermaid
flowchart TD
    A["Dealer Speaks Order Request"] --> B["Gemini Live Understands Intent"]
    B --> C["identify_dealer & identify_product_sku"]
    C --> D{"Missing or Ambiguous\nDealer / SKU / Unit?"}
    D -- "Yes" --> E["Ask Targeted Clarifying Question"]
    E --> A
    D -- "No" --> F["prepare_order_preview\n(Validate Qty, Stock, Tier Discount, GST, Credit, Delivery)"]
    F --> G{"Validation & Stock OK?"}
    G -- "No" --> H["Explain Guardrail Error & Propose Options"]
    G -- "Yes" --> I["Read Back Complete Order Summary via Voice"]
    I --> J{"Explicit Dealer Confirmation?"}
    J -- "No / Cancelled" --> K["Abort Without DB Write"]
    J -- "Yes" --> L["execute_confirmed_order\n(Idempotency Check -> Create Order -> Reserve Stock -> Schedule Dispatch)"]
    L --> M["Return Order ID, Dispatch ID & Audit Status"]
```

---

## Technology Stack

| Layer | Technology | Purpose |
| :--- | :--- | :--- |
| **Voice & Multimodal AI** | Google Gemini Live API (`google-genai` SDK) | Bidirectional native audio (`16kHz` PCM in / `24kHz` PCM out), barge-in, live transcriptions, and tool calling |
| **Backend & Orchestration** | Python 3.11, FastAPI, Uvicorn, WebSockets | Real-time WebSocket audio bridge, REST APIs, and tool execution |
| **Validation & Rules** | Pydantic v2 | Strict schema validation, unit normalization, pricing, and credit/stock guardrails |
| **Persistence** | SQLite (WAL mode, `BEGIN IMMEDIATE`) | Reliable transactional storage for orders, inventory reservations, dispatches, and audit logs |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Web Audio API | Enterprise operations console, 16kHz/24kHz PCM audio worklet/capture, and ROI estimator |
| **Testing** | Pytest, FastAPI TestClient | Automated verification of business rules, confirmation gates, idempotency, and API failure handling |

---

## Setup and Execution Instructions

### Prerequisites
- Python 3.11+ and `uv`
- Node.js 20+ and `npm`
- Optional for live voice: A valid `GEMINI_API_KEY` from Google AI Studio

### 1. Install Backend Dependencies
```bash
uv sync
```

### 2. Build Frontend Assets
```bash
cd frontend
npm install
npm run build
cd ..
```

### 3. Configure Environment
Copy `.env.example` to `.env` and set your `GEMINI_API_KEY` if you want to run Gemini Live native audio sessions:
```bash
cp .env.example .env
```
*(If no valid API key is present, Auto-Krishak starts cleanly and provides a transparent Deterministic Demo Mode without fabricating live connections.)*

### 4. Start the Application
```bash
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in your browser.

---

## Demo Scenarios

All scenarios can be executed via **Gemini Live Audio** (with a valid `GEMINI_API_KEY`) or one-click **Deterministic Demo Mode** on the **Live Voice Order Desk**:

1. **Standard Multi-Item Order (`DLR-101`):**
   *"Hello, this is Kisan Seva Agro Kendra DLR-101. I need 40 bags of Urea and 15 bags of DAP for tomorrow."*
   - Validates active Gold dealer, resolves both SKUs, checks warehouse stock, calculates 3% tier discount + 5% GST, produces spoken read-back, and awaits explicit confirmation before creating Order ID + Dispatch ID.
2. **Ambiguous SKU Clarification (`DLR-102`):**
   *"This is Malwa Krishi Bhandar DLR-102. Send 10 bottles of fungicide."*
   - Detects ambiguity between `CROP-FUNG-500` (500ml) and `CROP-FUNG-1L` (1L) and prompts for pack-size clarification before previewing.
3. **Insufficient Inventory Guardrail:**
   *"DLR-101 here, I want 500 bags of NPK 19:19:19."*
   - Rejects cleanly because available stock is lower than 500 bags.
4. **Credit Hold Dealer Guardrail (`DLR-106`):**
   *"Deccan Crop Care DLR-106 requesting 20 bags of Urea."*
   - Blocks order creation because `DLR-106` is flagged `HOLD`.

---

## Testing Instructions

Run the automated test suite covering dealer validation, SKU resolution, inventory checks, unit/quantity rules, pricing, ambiguity clarification, confirmation gating, duplicate prevention, dispatch generation, ROI math, and API error handling:

```bash
uv run pytest -v
```

---

## Known Limitations

- **Gemini Live API Key Requirement:** Native bidirectional audio streaming requires a valid `GEMINI_API_KEY` with access to `gemini-2.5-flash-native-audio-preview-12-2025` (or another configured Live-compatible model). Without valid credentials, the application transparently falls back to Deterministic Demo Mode.
- **Browser Microphone Permissions:** Live voice capture requires HTTPS or `localhost` (`127.0.0.1`) microphone access in a modern Chromium/Firefox/Safari browser.
- **Single-Node SQLite Storage:** Suitable for MVP and single-depot deployments; multi-region concurrent distribution centers would migrate `app/db.py` to PostgreSQL/Cloud SQL with row-level locking.
- **Illustrative ROI & Synthetic Data:** All dataset records and unit-economics defaults are synthetic/illustrative planning estimates, not measured production metrics.
