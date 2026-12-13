# AutoKirshak-AI
### India Multilingual Agentic Agricultural Input Distributor Operations Platform

AutoKirshak-AI is an enterprise operations platform for agricultural input distributors, regional wholesalers, order-processing staff, sales representatives, and registered retailers across India. It converts unstructured multilingual voice and text retailer requests (English, Hindi, Telugu, Tamil, Marathi) into validated, authorized, idempotent, and auditable distributor orders.

> **Data Provenance Notice:** All seeded distributors, dealers, SKUs, price lists, warehouse stock levels, sample orders, and user accounts are **synthetic demonstration fixtures** (`is_synthetic = true`). State-level crop significance and seasonal crop calendars cite authoritative Government of India publications (Ministry of Agriculture & Farmers Welfare / Directorate of Economics & Statistics, National Horticulture Board, ICAR), while unverified district-level production rankings are explicitly marked `UNAVAILABLE`.

---

## India Market & Domain Configuration

### Supported States & Languages (Independent Selection)
UI language selection is completely independent of the active state, and input language detection (`LanguageDetectionNode`) never assumes the spoken/written request matches the UI language.

| State | Code | Primary Language | Additional Language |
| :--- | :--- | :--- | :--- |
| Tamil Nadu | `TN` | Tamil (`ta-IN`) | English (`en-IN`) |
| Andhra Pradesh | `AP` | Telugu (`te-IN`) | English (`en-IN`) |
| Maharashtra | `MH` | Marathi (`mr-IN`) | English (`en-IN`) |
| Madhya Pradesh | `MP` | Hindi (`hi-IN`) | English (`en-IN`) |
| Uttar Pradesh | `UP` | Hindi (`hi-IN`) | English (`en-IN`) |

### Supported Crops & Authoritative Grounding
- **Crops:** Rice (`RICE`), Wheat (`WHEAT`), Cotton (`COTTON`), Chilli (`CHILLI`), Banana (`BANANA`).
- **Crop-State Profiles:** Grounded in MoAFW/DES *Agricultural Statistics at a Glance* and *National Horticulture Board* profiles (e.g., Wheat is `NEGLIGIBLE` and unsupported in `AP`/`TN`, `MAJOR` in `UP`/`MP`; Chilli is `MAJOR` in `AP`/`MP`; Cotton is `MAJOR` in `MH`).

---

## Architecture & 13-Node Agent Workflow

```mermaid
flowchart TD
    A[ConversationInputNode] --> B[LanguageDetectionNode]
    B --> C[IntentRecognitionNode]
    C --> D[OrderExtractionNode — Gemini Structured Output / Deterministic Adapter]
    D --> E[ProductResolutionNode — Multilingual Aliases + Confidence]
    E --> F{Missing or Ambiguous?}
    F -- Yes --> G[ClarificationNode — Localized Prompt]
    F -- No --> H[DealerPolicyValidationNode]
    H --> I[InventoryValidationNode — Full / Partial Proposal]
    I --> J[PricingValidationNode — Decimal Arithmetic]
    J --> K[ApprovalNode — PENDING_APPROVAL + Localized Read-Back]
    K --> L{Authorized Manager Approval?}
    L -- Approved --> M[OrderExecutionNode — Atomic Stock Reservation & Fulfilment]
    M --> N[AuditNode — Immutable audit_events]
```

### Strict Separation of Responsibilities
- **Google Gemini (`google-genai` SDK):** Performs multilingual understanding, intent detection, structured entity extraction (`response_schema`), and optional native bidirectional voice (`LiveConnectConfig` via `/ws/live`).
- **Deterministic Python Services:** Own every stock availability check, Decimal pricing & GST computation, dealer credit limit verification, 10-state transition guard, authorized human approval gate, idempotency protection, and atomic `BEGIN IMMEDIATE` database commits.
- **Security:** Gemini API keys remain strictly server-side (`.env`), never exposed to the browser.

---

## Setup & Local Execution

### Prerequisites
- Python 3.11+ and `uv`
- Node.js 20+ and `npm`

### 1. Configure Environment
```bash
cp .env.example .env
# Edit .env to set AUTH_SECRET_KEY and optionally GEMINI_API_KEY
```

### 2. Install & Build
```bash
uv sync
cd frontend
npm install
npm run build
cd ..
```

### 3. Run Locally
```bash
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000`.
API Documentation (OpenAPI/Swagger): `http://127.0.0.1:8000/api/v1/docs`.

### Demo Login Credentials (`SYNTHETIC DEMO`)
All seeded demo accounts use password `DemoPass@2026`:
- `west.manager` (`DISTRIBUTOR_MANAGER`, `DIST-WEST-01`, Maharashtra/MP)
- `south.manager` (`DISTRIBUTOR_MANAGER`, `DIST-SOUTH-01`, AP/TN)
- `north.manager` (`DISTRIBUTOR_MANAGER`, `DIST-NORTH-01`, UP)
- `west.staff` (`ORDER_STAFF`, `DIST-WEST-01`)
- `retailer.ap` / `retailer.mh` / `retailer.tn` / `retailer.up` (`RETAILER`)
- `platform.admin` (`PLATFORM_ADMIN`)

---

## Testing & Verification Commands

### Backend Tests (`pytest`)
```bash
uv run pytest -v
```
Covers:
- RBAC & JWT refresh/logout & cross-distributor/cross-retailer tenant isolation
- Multilingual product resolution across all 5 languages + ambiguity + failure guards
- Decimal pricing, 10-state transition machine, inventory concurrency (thread-safe reservation)
- All 5 end-to-end scenarios (Telugu order, Marathi ambiguity, Hindi stock shortage partial proposal, Tamil duplicate idempotency, English approval & audit)
- Mocked Gemini structured extraction, failure fallback, and `/ws/live` WebSocket readiness

### Frontend Tests, Type Checking & Production Build
```bash
cd frontend
npm test
npx tsc -b
npm run build
```

---

## Docker Deployment
```bash
docker compose build
docker compose up -d
# Optional PostgreSQL profile:
docker compose --profile postgres up -d
```

### Deployment Checklist
1. Replace `AUTH_SECRET_KEY` in `.env` with a cryptographically random 32+ byte secret.
2. Configure `CORS_ORIGINS` for your exact domain(s).
3. Set `GEMINI_API_KEY`, `GEMINI_TEXT_MODEL`, and `GEMINI_LIVE_MODEL` in server `.env` (never in frontend code).
4. Run database migrations (`migrations/sqlite/` for SQLite or `migrations/postgres/` for PostgreSQL).
5. Verify `/api/v1/health` returns `database_ready: true`.

---

## Known Limitations
- **Database Driver:** Out-of-the-box runtime executes against SQLite WAL (`migrations/sqlite/001_initial_schema.sql`). PostgreSQL schema (`migrations/postgres/001_initial_schema.sql`) and Docker Compose PostgreSQL service are provided, while migrating runtime SQL queries to `psycopg` / SQLAlchemy is needed before multi-node PostgreSQL execution.
- **Gemini Live Native Audio:** Requires a valid server `GEMINI_API_KEY` with access to `GEMINI_LIVE_MODEL`. When credentials are absent or unavailable, the platform transparently operates in `DETERMINISTIC_ADAPTER` mode without claiming live Gemini audio.
- **Forecasting Module:** Provides chronological baseline evaluation (`Naive Persistence` vs `3-Period Moving Average` across MAE, RMSE, WAPE, Bias) and enforces a minimum history threshold; synthetic demo data is never presented as a validated national demand forecast.
- **Logistics:** Fulfilment tracks internal depot dispatch states (`PENDING`, `DISPATCH_PREPARED`, `IN_TRANSIT`, `DELIVERED`) with no external third-party courier API integration claimed.
