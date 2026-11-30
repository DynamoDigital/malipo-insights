# MALIPO.GenAI — System Analysis & Developer Guide

Analysis of the company repo at
`/Users/I757135/Desktop/Personal/Jobs/Malipo/malipo-clustering-app-source`.
This is the backend the ontology / knowledge graph is built on.

> Scope note: findings below come from reading the source directly. A few
> implementations ship as **prebuilt DLLs in `Libs/`** (source not in the repo)
> — flagged inline where relevant.

---

## 1. What the system does

MALIPO.GenAI is an **invoice-intelligence backend**: it ingests checkout/invoice
data, groups similar line-items into **clusters**, verifies prices and reorder
cadence against each cluster (**anomaly detection**), recommends the cheapest
source for an item, and extracts structured data from invoice images via an
**OCR LLM**. An Admin Panel API manages the clusters with human oversight.

It is the concrete implementation of the six APIs described in
`annex 1-tech description of the soft. application.doc`.

---

## 2. Architecture at a glance

.NET 9, ASP.NET Core Web API, clean/onion architecture (~18 projects):

| Layer | Project(s) | Role |
|---|---|---|
| Host / API | `MAlIPO.GenAI.API` | Controllers, middleware, auth, startup |
| Application | `MAlIPO.GenAI.App` | Use-cases (one per feature), DTO/VM models, validators |
| Ports | `MAlIPO.GenAI.App.Dependencies` | Interfaces for LLMs, external services, UoW |
| Domain | `MAlIPO.GenAI.Domain.Data` | Aggregates: `Cluster`, `ClusterItem`, `Checkout` |
| Persistence | `...Infra.Persistence.MySql` (live), `...Sqlite` (vestigial) | EF Core, repositories, migrations |
| External | `...Infra.ExternalServices` | reCAPTCHA, agify, Python-interop (unused), **Python ML scripts** |
| Prebuilt | `Libs/MAlIPO.GenAI.AppServices.dll`, `Libs/MAlIPO.GenAI.Infra.LLMs.dll` | C# similarity/anomaly logic + LLM backends (source not in repo) |

---

## 3. Entry point & how to run it

**Entry point:** `MAlIPO.GenAI.API/Program.cs` → `ConfigureDefaultServices`
(`Bootstrape.cs`) wires: MySQL + Identity DbContexts, external services, LLMs,
app use-cases, Mapster, JWT auth, a **100 req/min** fixed-window rate limiter,
Serilog, CORS `AllowAll`. An **admin user is seeded at startup** from config.

**Pipeline:** CORS → HTTPS redirect → `ExceptionHandlingMiddleware` (adds
`X-Trace-ID`, logs bodies, normalizes errors) → Authentication → RateLimiter →
Authorization → Controllers.

**Run locally:**
```bash
dotnet run --project MAlIPO.GenAI.API      # http://localhost:5233, https://localhost:7110
```
Requires a reachable **MySQL/MariaDB** (both the business and Identity
DbContexts, plus the startup seeder, need it).

**Docker:** multi-stage `Dockerfile` on `dotnet/aspnet:9.0`, serves `8080`/`8081`.

**Caveats:**
- **No Swagger UI** at runtime — `AddSwaggerGen` is registered but the UI block
  is commented out.
- **Python runtime init is commented out** in `Program.cs` → the pythonnet
  services cannot run; ML runs in C# (see §6).

**Config that matters** (`MAlIPO.GenAI.API/appsettings*.json`, values are
placeholders):
- `ConnectionStrings:MySqlConnectionString`
- `Jwt:{Key,Issuer=MAlIPO.GenAI,Audience=MAlIPO.GenAI.Client}`
- `AdminUser:{Email,UserName,Password}` (seeded admin)
- `GoogleAILLMConfig` / `OllamaLLMConfig` / `AuraiLLMConfig` (OCR + lifetime LLM)
- `Recaptcha:{SiteKey,SecretKey}`, `PythonScriptsPath`, `PythonDLLPath`

---

## 4. Authentication

1. `POST /api/Auth/login` — body `{Email, Password, RecaptchaToken}` (portal; validates reCAPTCHA).
2. `POST /api/Auth/developer/login` — body `{Email, Password}` (no captcha).

Both return `{Email, Token}`. Send `Authorization: Bearer <token>`. **Every
business endpoint requires role `Admin`.** 429 on rate-limit; all responses
carry `X-Trace-ID`.

---

## 5. Endpoints — parameters, flow, outputs

Wrapper types: invoice endpoints return `ApiResponse<T>{Success,Data,Errors,StatusCode}`;
admin/auth return `ResponseWrapper<T>{IsSuccess,HttpStatusCode,Errors,Data}`.

Shared request shape **`CheckoutVm`**: `CreatedOn, UpdatedOn?, CheckoutId?,
Merchant?, Biller?, Vehicle?, CheckoutItems[], AdditionalData?, DiscountPercent?,
VAT?, Labour?, Total?`. **`CheckoutItemVm`**: `CheckoutItemId?, Name(req),
UnitPrice, Quantity, Description?, LastOrderDate?, SubTotal`.

### 5.1 POST `/api/invoice/verification-and-recommendation`
- **In:** `CheckoutVerificationRequestVm` = `CheckoutVm` + `FiltrationPeriod?`.
- **Flow** (`VerificationAndRecommendationUseCase`, read-only):
  1. Lifetime anomalies: items with `DaysSinceLastOrder ≥ MinLifetimeDays` → LLM (`ILifeTimeAnomalyLLMService`); below → flag `1002`.
  2. Per item: `FindBestMatchByName` → cluster; if score ≥ `LowNameSimilarityThreshold`, pull cluster prices over the filtration window → `IsPriceAnomalyQ1Q3` → flag `1001`.
  3. Build recommendation: cluster `minPrice`, `mostFrequentItemName`, cheapest invoices.
- **Out:** `CheckoutVerificationResponseVm{Request, ScannedItems[{ItemName, AnomalyFlags[], RecommendedCluster[]}], SubmittedResultHash}`.

### 5.2 POST `/api/invoice/submit`
- **In:** `CheckoutSubmitionRequestVm` = `CheckoutVm` + `FiltrationPeriod?`.
- **Flow** (`SubmitNewInvoiceUseCase`, **writes to DB**): for each item, match a
  cluster by top-N frequent names; **≥ HighNameSimilarityThreshold** → use it;
  **< LowNameSimilarityThreshold** → create a new cluster; between → pick best by
  weighted name+price score. Price anomaly → `1001`. Persists `ClusterItem` +
  `Checkout`, commits, back-fills `AssignedCluster = ClusterCode`.
- **Out:** `CheckoutResponseVm{Request, SubmitResults[{ItemId, ItemName, AssignedCluster, AnomalyFlags[], NewClusterAveragePrice}], SubmittedResultHash}`.

### 5.3 POST `/api/invoice/scan`
- **In:** `ScanningInvoiceRequestVm{FileBase64(req), MimeType(req ∈ png/jpeg/webp/pdf/plain), JsonSchema?}`.
- **Flow** (`ScanInvoiceUseCase`): calls `IOcrPrimaryLLMService.Recognize` (Gemini/Google AI per validator), parses extracted JSON. No DB.
- **Out:** `ScanningInvoiceResponseVm{ExtractedData: JsonNode}`.

### 5.4 GET `/api/invoices/get-cheapest`  *(note: GET with a body)*
- **In:** `LowestPriceInvoiceRequestVm{FiltrationPeriod?, CheckoutItemNames[](req, ≤10, distinct)}`.
- **Flow** (`GetInvoicesWithLowestPriceUseCase`, read-only): per name → best cluster → lowest unit price invoices over window.
- **Out:** `LowestPriceInvoiceResponseVm{RecommendationsResults[{ClusterCode, minPrice, mostFrequentItemName, LowestPriceInvoices[]}], RecommendedResultHash}` (null if none).

### 5.5 Admin Panel — base `api/admin/clusters`
| Method / route | Use case | Returns |
|---|---|---|
| GET `/` `?skip&take` | GetAllClusters | paged `ClustersVM{Id,ClusterCode,IsActive,MostFrequentItemName,ItemCount,MinimumPrice,MaximumPrice,AveragePrice}` |
| GET `/{clusterId}` `?skip&take` | GetClusterById | paged `ClusterItemVm` |
| PUT `/reassign` | ReassignClusterItem **(writes)** | `{success,...}` — moves an item to another cluster |
| GET `/count` | GetClusterCounts | `{ClusterCount, ClusterItemCount}` |
| POST `/filter` | FilterClusters | paged filtered clusters |
| POST `/{clusterId}/filter-items` | FilterClusterItems | paged filtered items |
| GET `/lookups` | ClusterLookups | `[{Id, Code}]` |
| POST `/recommendations` | RecommendClusters | clusters similar to a name, by `RelevanceScore` |

### 5.6 Non-production endpoints (be aware)
- `GET /api/invoice-analyses` + `AnalyzeInvoiceUseCase` — hardcoded stub; DI commented out.
- `IAssignItemToCluster`, `IAnomalyDetectionService` (Python-interop), `IAgePredictionExService`, `ISentimentAnalysisLLMService` — registered but **not called** by any live endpoint.

---

## 6. The ML / clustering engine (critical detail)

**Two divergent implementations exist. Production runs the C# one, not Python.**

### 6.1 Production path (C#, compiled into `AppServices.dll`)
- **Name matching:** `NameSimilarityAppService.HybridNameScore` via **FuzzySharp**, a weighted blend of `Fuzz.Ratio` / `TokenSortRatio` / `TokenSetRatio` (weights `FuzzRatioWeight`/`FuzzTokenSortRatioWeight`/`FuzzTokenSetRatioWeight`).
- **Price anomaly:** `PriceSimilarityAppService.IsPriceAnomalyQ1Q3` — **IQR / quartile** method (a z-score variant `IsPriceAnomalyZScore` also exists).
- **Lifetime anomaly:** `ILifeTimeAnomalyLLMService` (LLM).
- **OCR:** `IOcrPrimaryLLMService` / `IOcrSecondaryLLMService` (fallback).
- **Tunables** (`InvoiceProcessingSettings`, defaults in the DLL):
  `ZScoreThreshold`, `QuartileToleranceFactor`, `MinPricesForQuartileAnalysis`,
  `NameRecommendationThreshold`, `HighNameSimilarityThreshold`,
  `LowNameSimilarityThreshold`, the three fuzz weights, `FiltrationPeriod`,
  `MinLifetimeDays`, `TopMFIN`.
- **LLM backends** (`Infra.LLMs.dll`): GoogleAI (Gemini), Groq, Ollama, Aurai, OpenAI-style.

### 6.2 Prototype path (Python, `.../PythonScripts/`, reference only)
- `Item_Groups_using_ML.py` — **DBSCAN** (`eps=0.8, min_samples=1, euclidean`) over **char-n-gram TF-IDF** (`char_wb`, `ngram_range=(2,4)`) of item names concatenated with a `StandardScaler`-scaled, `0.9`-weighted price column; t-SNE plot.
- `Clusters_to_SQL_mapper.py` — same clustering, writes Merchants/Clusters/Checkouts/CheckoutItems to a local `malipo` MySQL (cluster name = most-common item name).
- `assign_to_cluster_and_detect_anomaly.py` — hybrid fuzzy match (`0.4·ratio + 0.3·token_sort + 0.3·token_set`); accept name ≥95, consider ≥65, final `0.7·name + 0.3·price`, accept ≥70; **z-score anomaly** (`|z|>3`, ±10% tolerance, `min_std_factor=0.1`).
- Reqs: `scikit-learn, numpy, fuzzywuzzy, python-Levenshtein, mysql-connector-python`.
- `invoice1_schema.json` is the **OCR extraction target** (automotive service invoice: merchant/billers/customer/vehicle/appointment/items with vatId, uom, discount).

> The Python scripts are **not invoked** by the running app (pythonnet init is
> commented out; the two interop C# wrappers are stubbed). They are the
> algorithmic reference and a standalone batch tool.

---

## 7. Data model (persisted)

Live MySQL (authoritative):
- **`Checkouts`** `(Id char36 PK, CheckoutData longtext)` — raw receipt JSON.
- **`Clusters`** `(Id PK, ClusterCode int unique auto-inc, IsActive)`.
- **`ClusterItems`** `(Id PK, ClusterItemCode int unique, Name, UnitPrice double, CheckoutDate, ClusteredAt, ClusterId FK→Clusters, CheckoutId FK→Checkouts)`.
- ASP.NET Identity: `Users, Roles, UserRoles, UserClaims, RoleClaims, UserLogins, UserTokens`.

Not persisted (computed per request): cluster average/min/max price,
representative name, anomaly flags, recommended prices. SQLite
`ItemCluster`/`ScannedItem` are vestigial — ignore.

Full column-level detail and the ontology mapping: see
[`../ontology/KG-DB-mapping.md`](../ontology/KG-DB-mapping.md).

---

## 8. Known gaps / rough edges

- Spec concepts **not implemented as data**: merchants, billers, vehicles, VAT,
  eTIMS products — they live only inside `CheckoutData` or the API VMs.
- No Swagger UI; `AddControllers()` called 3×; `get-cheapest` is a GET-with-body.
- Model-validation errors are deliberately masked to a generic 400.
- `ToDo.txt` lists outstanding infra: caching, JSON files, message broker, CQRS,
  logging, exceptions, shared items.
