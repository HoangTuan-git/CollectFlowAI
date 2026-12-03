# H04 — Đặc tả bản nộp MoMo (P1–P5 + tài liệu): bàn giao từ Duyên sang Tuấn

> Giao 03/12/2026 (khoảng 00:30). Đặc tả gốc: `D:\MOMO CONTEST\CollectFlow_AI_Task_ClaudeCode.md`, hạn nộp 03/12, chủ đề
> **"Trợ lý AI (Trợ lý thanh toán) + Chống lừa đảo"**.
> **Trạng thái: 🟡 làm dở.** P1 và P2 đã chạy trên cụm dev (03/12). P3 code + test xong (agent 104 passed), image agent đã build và chạy (03/12); chưa chạy thử một lượt điều tra trên cụm. P4, P5 và phần tài
> liệu **chưa làm**.
> **Chưa commit.** Mọi thay đổi đang nằm trong working tree nhánh `duyen` trên máy Duyên (danh sách ở §6).

Đặc tả viết cho monolith cũ (`collectflow_ai_mvp/`, SQLite). Bản này đã ánh xạ sang microservices:

| Đặc tả nói | Repo hiện tại |
| :-- | :-- |
| `PaymentRequest` | `services/payment` |
| `Customer.contact_ref` | `services/customer`, đọc qua case (API nội bộ mới) |
| `CustomerResponse` | `services/case` |
| Agent, `tool_trace` | `services/agent` |
| `/verify` | `frontend/src/pages/public/VerifyPayment.tsx` |

Đặc tả muốn khách **không cần tài khoản**: tầng 2 dùng mã + OTP. Chủ dự án đã chốt làm theo đặc tả, **không thêm vai trò
"customer"** vào identity.

---

## 0. Đo trước (chạy trên máy có `.venv` gốc repo)

```bash
cd services/payment && ../../.venv/Scripts/python -m pytest -q   # kỳ vọng: 45 passed
cd services/case    && ../../.venv/Scripts/python -m pytest -q   # kỳ vọng: 90 passed, 1 skipped
cd services/identity && ../../.venv/Scripts/python -m pytest -q  # kỳ vọng: 7 passed
cd services/agent   && ../../.venv/Scripts/python -m pytest -q   # kỳ vọng: 104 passed (đo 03/12 với code P3)
cd frontend && npx tsc --noEmit                                  # kỳ vọng: 0 lỗi
```

Mốc gốc trước khi làm đặc tả (02/12): toàn repo **360 passed**, 0 failed. Lệch so với số trên thì **dừng** và ghi vào mục
Báo cáo ở cuối file.

---

## 1. P1 — Cổng xác minh tầng 1 · ✅ đã chạy trên cụm dev

**Thay đổi so với bản trước (bản của Tuấn, `77269ab`):**

| Mục | Trước | Sau (theo đặc tả) |
| :-- | :-- | :-- |
| Định dạng mã | 8 ký tự `XXXX-XXXX` | 10 ký tự `CF-XXXXX-XXXXX` (`secrets`, bỏ 0/O/1/I/L). Mã cũ 8 ký tự **vẫn tra được** |
| Lưu trong DB | mã rõ (`verify_code`) | **chỉ** `verify_code_hash` (HMAC-SHA256 với `VERIFY_SECRET`) và `verify_code_hint` (2 ký tự cuối). Cột mã rõ đã **xoá** |
| Trả mã cho nhân viên | mọi API liệt kê | **một lần**, trong response `POST /payment-requests`. Liệt kê và xem lại chỉ có `verify_hint` |
| API tra mã | `GET /api/public/verify/{mã}` (mã nằm trên URL, vào log) | `POST /api/public/verify {code}`. GET cũ giờ trả 404 |
| Kết quả tra | `hop_le` đúng/sai | `ket_qua`: `VALID` / `ALREADY_PAID` / `EXPIRED` / `NOT_FOUND`. Mã giả và mã sai định dạng: **cùng** phản hồi |
| Hạn mã | không có | `due_at` = phát hành + 7 ngày; `verify_expires_at` = `due_at` + 7 ngày |
| Giới hạn số lần | 20 lần / 10 phút | **10 lần / phút** mỗi IP ⇒ 429 |
| Thanh toán mock | `POST /api/public/pay/{mã}` | `POST /api/public/pay {code, ket_qua}`, chỉ yêu cầu ISSUED còn hạn |
| Trang khách | `/xac-minh/:code` | `/verify#CF-…`: mã ở sau dấu `#`, không gửi lên máy chủ. `/xac-minh/*` tự chuyển hướng. Có dòng cảnh báo cố định, **không mascot**, ba màu |
| Trang Thanh toán (nhân viên) | mã + QR trên từng dòng | khung **"chỉ hiện một lần"** (mã, QR, chép) ngay sau phát hành; danh sách chỉ hiện `…XY` |

- **Migration `pay_0003`:** băm mã rõ cũ (tin nhắn đã gửi vẫn tra được) rồi xoá cột `verify_code`.
- **Model:** `verify_code` giờ là **thuộc tính ảo** (`hybrid_property`). Gán mã rõ thì model tự lưu hash và hint; so sánh
  `PaymentRequest.verify_code == "..."` thì tự so theo hash. Nhờ vậy `services/payment/scripts/seed_demo.py` (K7 đang giữ)
  **không phải sửa**; mã demo `CFDM-K9QX` vẫn dùng được.
- **Test:** `tests/test_verify.py`, `tests/test_public_pay.py` viết lại theo hợp đồng mới, gồm TC-13, 13b, 13c (khoá chặt danh
  sách trường) và 13d (429).
- **Kiểm trên cụm dev (03/12):** `pay_0003` đã chạy. Đã chạy lại seed payment để có mã demo. `POST /api/public/verify`
  với `CFDM-K9QX` trả VALID, ISSUED, 2.000.000, hạn 09/12; mã giả trả NOT_FOUND; GET cũ trả 404; `/verify` trả 200.

## 2. P2 — Tầng 2: mã + OTP · ✅ đã chạy trên cụm dev (03/12)

**API công khai (payment):**
- `POST /api/public/verify/otp/request {code}`: chỉ cho yêu cầu đang VALID và chưa bị khoá. OTP 6 số, hạn 5 phút, DB
  chỉ lưu HMAC. Gửi tới `contact_ref` **đã lưu** (hiển thị che bớt). Khi `DEMO_SHOW_OTP=true`, response kèm `otp_mo_phong`
  để trang hiện khung "📱 Mô phỏng SMS".
- `POST /api/public/verify/otp/confirm {code, otp}`:
  - OTP sai thì tăng `verify_failed_attempts`; đủ 5 lần thì `verify_locked=true`. Từ lúc đó không xin OTP được nữa, nhưng
    tầng 1 vẫn tra được.
  - OTP hết hạn thì bị từ chối.
  - OTP đúng thì bị xoá (dùng một lần) và trả **token 15 phút** (JWT HS256, khoá suy ra từ `VERIFY_SECRET`), gắn với đúng
    một yêu cầu (`rid`).
- `GET /api/public/case-detail` (Bearer token): hoá đơn, số dư (chỉ tính tiền đã xác minh), lịch sử **chỉ gồm SUCCESS có
  `verified_at`**, thư giải trình (**hiện luôn `null`**, chờ P4 nối vào).
- `POST /api/public/case-detail/response {text}`: ghi phản hồi kênh `portal` vào case. `claims_paid=False`, không kích hoạt
  agent.

**Phần nối thêm:**
- **case:** 2 API nội bộ dưới scope mới `case:portal`: `GET /internal/cases/{id}/portal-context` và
  `POST /internal/cases/{id}/portal-response` (hàm `cases.add_portal_response`).
- **identity** (`clients.py`): client `payment` có thêm scope `case:portal` và `ledger:read` (đọc chi tiết hoá đơn).
  Không thêm quyền ghi tiền nào.
- **Migration `pay_0004`:** `otp_hash`, `otp_expires_at`.
- **Frontend:** `pages/public/PortalDetail.tsx` (nút "Xem chi tiết hồ sơ", luồng OTP, trang chi tiết, form phản hồi).
  Token chỉ giữ trong bộ nhớ trang.
- **Gateway** (`Caddyfile.dev`): thêm đường `/api/public/verify`, `/api/public/verify/*`, `/api/public/pay`,
  `/api/public/case-detail`, `/api/public/case-detail/*`.
- **Test:** `services/payment/tests/test_portal.py` (TC-15, 16, 16b cùng các kiểm khác) và test mới trong
  `services/case/tests/test_api.py`.

**Để triển khai P2** (đã sao lưu `payment_db` và `case_db` lúc 00:0x; bản dump nằm ở scratchpad phiên Duyên). Lúc bàn giao,
lệnh `docker compose --profile ui build payment case identity frontend` **vẫn đang chạy** trên máy Duyên: image payment đã
có, case và identity chưa. Khi build xong:

```bash
cd infrastructure
docker compose --profile ui up -d --no-deps payment case identity frontend   # BẮT BUỘC --no-deps
docker compose restart gateway                                               # nạp Caddyfile mới
# kiểm: alembic payment phải là pay_0004
docker exec collectflow-postgres-1 psql -U postgres -d payment_db -tAc "select version_num from alembic_version"
```

Sau đó thử trên trình duyệt: `/verify#CFDM-K9QX` → "Xem chi tiết hồ sơ" → nhập OTP ở khung mô phỏng → chi tiết → gửi phản hồi.

## 3. P3 — Intake cô lập · ✅ đã lên cụm dev (03/12), còn chờ chạy thử một lượt

- **Module mới `services/agent/.../dieu_tra/intake.py`:**
  - `classify_llm`: một lượt `llm.chat(messages, [])`, **không có tool**, prompt cố định, phản hồi khách bọc trong
    `<phan_hoi>`. Đầu ra `IntakeOut` (Pydantic) gồm intent (6 loại), `claimed_amount`, `claimed_txn_ref`, `claimed_date`,
    `summary_vi` (≤ 30 từ), `confidence`, `quote` (phải là nguyên văn, kiểm bằng code). JSON hỏng thì thử lại một lần, vẫn
    hỏng thì `OTHER`. Nếu mô hình gọi tool thì bị từ chối.
  - `classify_rules`: regex tiếng Việt (`đã chuyển`, `ck rồi`, `1tr`, `1.000.000`, `1 triệu`, `500k`, mã GD `MOMO-…`, ngày
    `dd/mm`). Tóm tắt dựng từ mẫu, không chép lời khách.
- **`run_intake(ctx, llm)`:** gọi trong `runs.investigate` **trước** khi chạy agent. Hàm này ghi ý định qua
  `api.case().set_intents` (service vẫn kiểm trích nguyên văn và không ghi đè ý định do nhân viên đặt), lưu
  `ctx.outputs["intake"]`, và ghi bước **`intake`** đầu tiên vào `tool_traces`.
  - Chế độ `rules`: ý định gửi cho Rule Engine **vẫn dùng `intent_keywords` cũ** (baseline A D14 giữ nguyên); regex mới chỉ
    bổ sung số tiền, mã, ngày cho JSON.
  - Chế độ `llm`: route và eval (`llm=None`) dùng Gemini thật cho cả intake lẫn agent, nên eval chạy như route thật. Test
    truyền `llm` kịch bản mà không truyền `intake_llm` thì intake dùng regex, để không ăn mất lượt kịch bản. Tham số mới:
    `investigate(..., intake_llm=None)`.
- **Agent không còn thấy văn bản thô:**
  - `inspect_timeline` xoá `text` (và các trường trích dẫn), thay bằng JSON `intake`.
  - `search_case_documents` chỉ còn tìm loại `document`; đoạn có `doc_kind = response` bị lọc.
- **Bỏ tool `record_response_intent` khỏi agent:** `WRITE_TOOLS` chỉ còn `create_case_proposal` và `submit_for_approval`.
  Hàm `_record_response_intent` vẫn nằm trong `tools.py` nhưng không còn đăng ký thành tool; có thể xoá. Prompt bước 2b đã
  sửa theo.
- **Test:**
  - `tests/test_intake.py` (mới): TC-17 ở cả hai chế độ, JSON hỏng/thử lại, mô hình gọi tool bị từ chối, regex, tóm tắt
    ≤ 30 từ.
  - Sửa `test_intents.py` (3 test) và `test_harness_fake_llm.py` (2 chỗ).
  - **Toàn bộ test agent: 104 passed, 0 failed** (03/12, khoảng 14 phút; trước P3 là 95).
- **Chưa làm:** đưa hồ sơ về `WAITING_EVIDENCE` khi intake hỏng hẳn. Agent không có quyền đổi trạng thái hồ sơ; hiện chỉ
  gắn cờ `can_bo_sung_chung_tu` trong JSON intake. Muốn đúng đặc tả thì cần một API case cho việc này.
- **⚠️ Số đo M7/M34 (demo 17/18, tự do 10/10, văn bản 4/8) đo trên agent CŨ.** P3 đổi cách agent nhận phản hồi khách nên
  các số này chưa phản ánh bản mới. Đo lại chế độ LLM tốn lượt Gemini, cần chủ dự án duyệt. Chế độ rules (baseline A) được
  giữ nguyên chủ ý. Trang chủ đang trích 17/18, 0, 20/20.

## 4. Chưa làm

**P4 — Thư giải trình do agent soạn, có luồng duyệt.** Tuấn đã có `thu_giai_trinh.soan_thu` (soạn bằng mẫu, số liệu lấy từ
dữ liệu đã xác minh; TC-18 CF-1001 ra 5.500.000đ đã có test). Thiết kế đề xuất, **chưa code**:
1. **Lưu thư:** bảng `explanation_letters` ở agent-service (migration `ag_0002`) với `status`
   `DRAFT/APPROVED/REJECTED`, `content`, `facts` (số tiền, ngày, mã GD, hoá đơn dùng để kiểm), `evidence` (chip căn cứ),
   người và giờ duyệt.
2. **LLM diễn đạt:** chỉ chạy ở chế độ llm. Sau khi sinh, code đối chiếu **mọi** số tiền, ngày, mã trong thư với `facts`;
   lệch thì dùng bản mẫu (TC-19).
3. **API nhân viên:** liệt kê thư của hồ sơ, sửa, duyệt, từ chối. UI có chip căn cứ cạnh mỗi câu có số, cùng nút "Sao chép".
4. **Mã xác minh:** DB chỉ có hash nên **không chèn mã rõ vào thư lưu trong DB**. Thư giữ chỗ trống "sẽ cấp khi phát hành".
   Mã chỉ ghép vào ở trình duyệt: lúc nhân viên bấm "Chép thư" trong khung mã một lần, hoặc ở cổng tầng 2 (khách đã nhập mã).
5. **Cổng tầng 2:** `portal.case_detail` đổi `thu_giai_trinh: None` thành thư APPROVED mới nhất, qua một API nội bộ
   agent-service mới (scope mới cho client payment ở `identity/clients.py`).

**P5 — Mascot theo bước.** 5 trạng thái reading / investigating / surprised / writing / waiting lấy từ `tool_trace`
(`intake` là reading, `inspect_*`/`retrieve`/`query` là investigating, đổi hướng là surprised, thư là writing,
`submit_for_approval` là waiting). Rule Engine dùng **icon khiên**, không mascot. Hiện `frontend/src/components/AgentPanel.tsx`
có 3 trạng thái chờ/làm việc/hoàn thành (chủ dự án chốt trước đó); cần hỏi lại chủ dự án nên theo đặc tả hay giữ 3 trạng thái.

**Seed + test end-to-end kịch bản demo** (đặc tả mục "Kịch bản demo"):
- Hồ sơ hoá đơn 2.000.000đ; khách nói "Tôi đã chuyển 1 triệu rồi…"; có giao dịch SUCCESS 1.000.000đ; agent đổi hướng và đề
  xuất thu 1.000.000đ còn lại.
- **Script seed đang do K7 giữ** (xem `DANG_LAM.md`), cần phối hợp.
- Một test end-to-end 6 bước ở chế độ không LLM (`tests_cluster/`).

**Tài liệu** (đặc tả mục cuối): dòng chủ đề; thay câu mục 2.1 (đoạn văn có sẵn trong đặc tả); thêm "Giá trị cho khách hàng
của doanh nghiệp"; UC13 kèm actor MoMo; bước Intake trong kiến trúc; TC-13→19 vào bảng 11.1; README thêm biến env mới
(`VERIFY_SECRET`, `DEMO_SHOW_OTP`, `PUBLIC_BASE_URL`) và danh sách endpoint công khai.
- **⚠️ Trùng số tài liệu:** `docs/10_kich_ban_demo.md` (Tuấn) và `docs/10_linh_vat_glaux.md` (Duyên). Nên đổi file linh vật
  thành `11_`.

## 5. Việc treo lúc bàn giao, phải kiểm lại

1. ~~Build + triển khai P2~~: xong 03/12. `pay_0004` đã chạy; thử thật qua gateway với `CFDM-K9QX`: xin OTP (gửi
   `l***@e***.invalid`, có OTP mô phỏng) → xác nhận ⇒ token → case-detail (INV-1009, còn 2.000.000) · không token ⇒ 401 ·
   OTP đã xoá sau khi dùng. Chưa gửi phản hồi thử (tránh tạo dữ liệu rác).
2. ~~Toàn bộ test agent~~: đã xong, 104 passed.
3. **`tests_cluster/test_m3_approval_payment.py`** đã sửa theo API mới (POST, `ket_qua`, `verify_hint`) nhưng **chưa chạy**
   test cụm.
4. **Agent (P3):** đã build + `up --no-deps agent`, healthy, image có `intake.py` (03/12). CHƯA chạy thử một lượt điều
   tra trên cụm (lượt chạy tạo đề xuất trong DB dev). Việc cần làm: chạy một lượt chế độ rules trên hồ sơ có phản hồi khách,
   kiểm bước đầu tiên trong vết là `intake` và `inspect_timeline` không có văn bản thô.
5. **Biến env mới:** `VERIFY_SECRET` (đã thêm vào `infrastructure/.env` máy Duyên qua `scripts/ensure_env_keys.py`, không in
   giá trị) và `DEMO_SHOW_OTP` (mặc định true trong compose). **Máy khác phải chạy lại `python scripts/ensure_env_keys.py
   infrastructure/.env`.** Đổi `VERIFY_SECRET` sẽ làm mọi mã đã phát hành mất hiệu lực.

## 6. File đã sửa / tạo (thuộc H04)

```
M  services/payment/payment_service/{config,models,remote,routes,verify}.py
A  services/payment/payment_service/{codes,portal}.py
A  services/payment/alembic/versions/{0003_verify_code_hash,0004_portal_otp}.py
M  services/payment/tests/{conftest,test_payment,test_public_pay,test_verify}.py
A  services/payment/tests/test_portal.py
M  services/case/case_service/{cases,internal}.py · services/case/tests/test_api.py
M  services/identity/identity_service/clients.py
M  services/agent/agent_service/{runs,config}.py
M  services/agent/agent_service/agent/packages/dieu_tra/{tools,rules_mode,prompt,thu_giai_trinh}.py
A  services/agent/agent_service/agent/packages/dieu_tra/intake.py
M  services/agent/tests/{compat,test_intents,test_harness_fake_llm}.py
A  services/agent/tests/test_intake.py
M  frontend/src/{App.tsx,api/client.ts,api/types.ts,pages/public/VerifyPayment.tsx,pages/shared/Payments/index.tsx}
A  frontend/src/pages/public/PortalDetail.tsx
M  infrastructure/{docker-compose.yml,.env.example,gateway/Caddyfile.dev} · scripts/ensure_env_keys.py
M  tests_cluster/test_m3_approval_payment.py
```

Working tree còn có thay đổi giao diện của các phiên UI khác (Landing, About, Dashboard, AppLayout, charts, index.css…),
**không thuộc H04**.

## Cấm

- Không đọc/in `.env`, khoá, mật khẩu, token, OTP, mã xác minh.
- Không `docker compose down -v`. Không `up` mà thiếu `--no-deps` khi chỉ muốn build một service.
- Không thêm tool nào cho agent có quyền ghi tiền hay đổi trạng thái thanh toán.
- Không đưa văn bản thô của khách vào bất kỳ tool nào của agent (P3).
- Không lưu mã xác minh hay OTP dạng rõ vào DB hoặc log.

## Báo cáo

(Tuấn ghi kết quả ở đây: số test sau khi đo lại, đã triển khai P2/P3 chưa, P4/P5 làm tới đâu.)

- **P4 (K12, 03/12) — code + pytest XONG, CHƯA lên cụm, chưa commit:** bảng `explanation_letters` (`ag_0003`), DRAFT ghi cùng
  giao dịch lượt chạy, LLM diễn đạt 1 lượt (chỉ chế độ llm, kiểm số bằng code ⇒ lệch dùng bản mẫu), API thư (liệt kê/sửa/duyệt/
  từ chối, chủ hồ sơ hoặc admin), API nội bộ + scope `agent:letters:read` cho payment, cổng tầng 2 trả thư APPROVED, UI (Agent
  Workspace, chi tiết hồ sơ, "Chép thư kèm mã" ở Thanh toán, cổng tầng 2 ghép mã). Test: agent 139→164, payment 47→50,
  identity 7; `npm run build` qua. Hợp đồng: docs/07 §9.3. Test cụm mới `tests_cluster/test_p4_letters.py` chưa chạy.
  Để lên cụm: build `agent` + `payment` + `identity` + `frontend`, migration `ag_0003`, restart gateway; prod cần `AGENT_URL`
  cho payment.
