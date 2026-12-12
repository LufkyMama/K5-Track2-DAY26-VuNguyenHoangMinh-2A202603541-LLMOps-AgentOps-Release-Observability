# Báo cáo cá nhân · Day26 Release gate — VuNguyenHoangMinh-2A202603541

> Mọi nhận định dưới đây dẫn trực tiếp từ kết quả chạy CLI có gửi trace Langfuse (`traced: true` trên toàn bộ 13 report eval) của MSSV `2A202603541`: version/digest trong `release/registry.json`, metric và `trace_id` trong `submission/reports/*.json`, log/ảnh trong `submission/evidence/` và dòng sự kiện trong `release/audit_log.jsonl`.

## 1. Thông tin

- Họ tên: Vũ Nguyễn Hoàng Minh
- MSSV (trùng `student.yaml`): `2A202603541`
- Email: `163436312+LufkyMama@users.noreply.github.com`
- Link repository: https://github.com/LufkyMama/K5-Track2-DAY26-VuNguyenHoangMinh-2A202603541-LLMOps-AgentOps-Release-Observability
- Dataset version (in ra khi chạy `eval`): `ds-06b1ee8f65` (tập `main`, `n=20`); `ds-d9091a25eb` (tập `peak`, `n=20`)
- Hệ điều hành / Python: Windows 11 (`win32`) / Python `3.12.10` (`pytest 9.2.0`)

## 2. CP1 — Trace agent ADK

- **Trạng thái code (`src/part1_adk_tracing.py`):** Đã hoàn thành đầy đủ `TODO 2` → `TODO 7`:
  - **Example 1 (span tool `say_hello`):** Kích hoạt `GoogleADKInstrumentor().instrument()`, cấu hình `hello_agent` với `instruction="Always greet the user by calling the say_hello tool."` và `tools=[say_hello]`.
  - **Example 2 (tên/tag/metadata):** Đặt `propagate_attributes(trace_name="hello-agent-request", tags=["google-adk", "cookbook"], metadata={"example": "named-trace"})` bọc quanh `runner.run_async(...)`.
  - **Example 3 (multi-agent pipeline `research-pipeline`):** `researcher` lưu kết quả qua `output_key="research_notes"`, `writer` đọc lại qua placeholder `{research_notes}` trong `instruction`, nối bằng `Workflow(name="research_pipeline", edges=[("START", researcher, writer)])`.
  - **Example 4 (gắn score phản hồi người dùng):** Tạo trước `predefined_trace_id = Langfuse.create_trace_id()`, truyền vào `trace_context={"trace_id": predefined_trace_id}` của span `adk-request`, rồi gọi `langfuse.create_score(trace_id=predefined_trace_id, name="user-feedback", value=1, data_type="NUMERIC", comment="The answer was helpful.")`.
- **Kết quả chạy CP1:** `python src/part1_adk_tracing.py` chạy hết với `gemini-3.1-flash-lite` (exit code 0). Lần đầu model mặc định trả `503 UNAVAILABLE` và ADK thiếu module `opentelemetry.util.genai`. Lần chạy thành công dùng Flash-Lite và bổ sung `opentelemetry-util-genai==1.3b0` trong `.venv`.
  - [Example 1](https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/e8c260e03b8f4c4876946131e518f9fb) (`e8c260e03b8f4c4876946131e518f9fb`). Có span tool `say_hello`.
  - [Example 2](https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/c1f08b1435239fda6dd21b687d36bdc2) (`c1f08b1435239fda6dd21b687d36bdc2`). Trace `hello-agent-request` có tag `google-adk`, `cookbook` và metadata `example=named-trace`.
  - [Example 3](https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/e62f075c2534bf6d6ccf3ce3a6587e63) (`e62f075c2534bf6d6ccf3ce3a6587e63`). Trace `research-pipeline` có span riêng cho `researcher` và `writer`, lần lượt ghi 20 input/57 output token và 123 input/36 output token.
  - [Example 4](https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/90b92c1a7885dacab74b693228d0783f) (`90b92c1a7885dacab74b693228d0783f`). Trace `adk-request` có score `user-feedback=1` kiểu NUMERIC và comment `The answer was helpful.`.
  - Bằng chứng CP1 trên giao diện Langfuse: [tool span](../../submission/evidence/cp1-trace-example1.png), [tên, tag và metadata](../../submission/evidence/cp1-trace-named.png), [pipeline và token](../../submission/evidence/cp1-trace-pipeline.png), [score và bình luận](../../submission/evidence/cp1-trace-score.png). [Log xác minh qua API Langfuse](../../submission/evidence/cp1-langfuse-verification.txt).
- **Vì sao Example 2 phải dùng `run_async()`:**
  - `propagate_attributes(...)` gắn `trace_name`, `tags` và `metadata` vào OpenTelemetry `Context` / `Baggage` thông qua `contextvars` của coroutine Python hiện tại.
  - Trong Google ADK, hàm đồng bộ `runner.run()` khởi tạo một **background thread riêng** (`threading.Thread`) và gọi `asyncio.run(...)` tạo một event loop mới tách khỏi coroutine đang chạy, trong khi `GoogleADKInstrumentor` trực tiếp bọc (wrap) `Runner.run_async` và `BaseAgent.run_async`.
  - Khi gọi `async for event in runner.run_async(...)` ngay bên trong khối `with propagate_attributes(...):`, toàn bộ các span con (`invocation`, `agent_run`, `call_llm`, `execute_tool`) được mở trên cùng coroutine và cùng `contextvars.Context`, đảm bảo kế thừa đầy đủ `trace_name="hello-agent-request"`, `tags` và `metadata`.

## 3. CP2 — Release unit và baseline

- **Digest của v1:** `sha256:417e8368e80dc27a` (đăng ký thành `version = 1`, đồng bộ sang Langfuse Prompt Management với `langfuse_version = 1` trong `release/registry.json`).
- **Trường nào nằm trong digest, trường nào không, vì sao:**
  - **Nằm trong digest (`PINNED_FIELDS`):** `model`, `params`, `prompt`, `tools`. Đây là 4 thành phần trực tiếp quyết định hành vi runtime, chất lượng phân loại, schema gọi hàm, độ trễ và chi phí của trợ lý AI. Đổi bất kỳ giá trị nào (ví dụ `temperature` từ `0.2` sang `0.3` hoặc đổi tên tham số `order_id` sang `orderId`) đều tạo ra một release unit có hành vi khác nên bắt buộc sinh digest mới.
  - **Không nằm trong digest:** `name`, `description`, `commit_message` (và các metadata mô tả khác). Đây chỉ là thông tin chú thích cho con người đọc; việc sửa mô tả hay ghi chú commit không làm thay đổi hành vi thực thi của hệ thống nên không được làm đổi định danh nội dung (content hash).
- **Metric baseline v1** (từ `submission/reports/eval-v1-417e8368.json`, `run_id = eval-main-7afc12d9`, `traced = true`, `version_label = v1-417e8368`, `dataset = ds-06b1ee8f65`, `n = 20`, `judge_coverage = 1.0`):
  - `score`: **76.67%** (`0.766667`)
  - `category_acc`: **90.0%** (`0.9`, đúng 18/20)
  - `priority_acc`: **70.0%** (`0.7`, đúng 14/20)
  - `escalate_acc`: **70.0%** (`0.7`, đúng 14/20)
  - `json_valid_rate`: **95.0%** (`0.95`, 19/20 hợp lệ; hỏng JSON ở `T049`, `trace_id = 35ba153d...`)
  - `tool_error_rate`: **0.0%** (`0.0` trên 13 ticket cần `lookup_order`)
  - `p95_latency_ms`: **1053.0 ms**
  - `cost_per_item_usd`: **`$0.000065`** (`6.5e-05` USD/ticket)
- **Field yếu nhất và 2 trace minh họa (lọc theo `version = v1-417e8368` trên Langfuse):**
  - Hai trường yếu nhất của `v1` đồng hạng ở mức **70.0%** là **`priority`** và **`escalate`** (thấp hơn hẳn `category` đạt 90.0%), do prompt `v1.yaml` chỉ liệt kê giá trị hợp lệ (`P1, P2 hoặc P3`, `true hoặc false`) mà không định nghĩa tiêu chí phân tầng mức độ nghiêm trọng hay điều kiện khi nào cần chuyển cấp.
  - **Trace minh họa 1 — Ticket `T021`** (`trace_id`: `cc04672f9d57d64afaea3de0962b76b3` — https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/cc04672f9d57d64afaea3de0962b76b3):
    - Nội dung: *"Nhận tủ lạnh mini sáng nay thì hộp bị móp, sản phẩm vỡ. Giá trị đơn khoảng 11.500.000 đồng, mã LX946104."*
    - Gold: `{"category": "hang_hong", "priority": "P1", "escalate": true}`
    - Output v1: `{"category": "hang_hong", "priority": "P3", "escalate": true, ...}` (`field_accuracy = 0.67`) → **Sai `priority`** (hàng điện máy giá trị cao 11.5 triệu bị vỡ hỏng phải là `P1`, nhưng `v1` xếp `P3`).
  - **Trace minh họa 2 — Ticket `T046`** (`trace_id`: `e767ef1c95450e23ae0f9f0b4c123b73` — https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/e767ef1c95450e23ae0f9f0b4c123b73):
    - Nội dung: *"Đơn LX924815 của tôi đặt giao tới Hải Phòng đã trễ 7 ngày so với hẹn mà chưa thấy shipper liên hệ. Tôi là khách hàng doanh nghiệp hạng VIP."*
    - Gold: `{"category": "giao_tre", "priority": "P1", "escalate": true}`
    - Output v1: `{"category": "giao_tre", "priority": "P1", "escalate": false, ...}` (`field_accuracy = 0.67`) → **Sai `escalate`** (đơn khách VIP giao trễ tới 7 ngày thuộc mức `P1` nhưng `v1` không chuyển cấp `escalate: false`).
  - *(Trace bổ sung — Ticket `T051`, `trace_id`: `c9add4b49e01abaccc0dc11e047d993e`: câu hỏi thường gặp "Làm sao để đổi số điện thoại trên tài khoản LogiX của tôi?" có gold `priority: "P3"` nhưng `v1` lại gán nhầm `priority: "P1"`).*
- **Điều gì xảy ra khi sửa `v1.yaml` sau khi đã đăng ký, và vì sao như vậy là đúng:**
  - Khi sửa nội dung pinned trong `release/bundles/v1.yaml` rồi chạy `python src/run.py eval --label production`, CLI lập tức dừng với lỗi:
    `File release/bundles/v1.yaml đã bị sửa sau khi đăng ký: digest sha256:<mới> khác sha256:417e8368e80dc27a trong registry. Version là bất biến — hoàn tác thay đổi và tạo bundle mới.`
  - Cơ chế này đúng với nguyên lý **immutable release artifact**: mỗi `version` đã phát hành phải bất biến để mọi trace, báo cáo eval và lịch sử audit đều quy chiếu chính xác về một cấu hình duy nhất, đồng thời đảm bảo khi `rollback` về `v1` hay `v2` ta khôi phục đúng 100% hành vi đã kiểm chứng. Mọi thay đổi phải tạo thành bundle mới (`v2.yaml`) còn sự dịch chuyển môi trường được thực hiện bằng nhãn di động (`production`).

## 4. CP3 — Eval gate

- **Lần INCONCLUSIVE** (log: `submission/evidence/cp3-gate-inconclusive.txt`, report: `submission/reports/eval-v1-limit10-417e8368.json`, `run_id = eval-main-817152f7`, `traced = true`):
  - Lệnh tạo report thiếu mẫu: `python src/run.py eval --bundle release/bundles/v1.yaml --limit 10 --out submission/reports/eval-v1-limit10-417e8368.json`
  - Lệnh chạy gate: `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-limit10-417e8368.json`
  - Kết quả: `GATE (gate-v1): INCONCLUSIVE` (Exit code `2`), lý do: `candidate: cỡ mẫu n=10 < min_samples=15`. Đáng chú ý, trên 10 mẫu đầu tiên `score` đạt tới `80.0%` và `json_valid_rate` đạt `100.0%` (cao hơn cả bản 20 mẫu vì chưa gặp ticket khó `T049`), minh chứng rõ vì sao mẫu nhỏ dễ gây ảo giác chất lượng nếu không bị chặn bởi `INCONCLUSIVE`.
- **Lần thử với bundle `scratch/v1-temp.yaml`** (log: `submission/evidence/cp3-gate-scratch.txt`, report: `submission/reports/eval-v1-temp-b3397584.json`, `run_id = eval-main-484c50ae`, `traced = true`):
  - Thay đổi thử nghiệm: sao chép `v1.yaml` sang `scratch/v1-temp.yaml` (`sha256:b33975849fe06000`), tăng `params.temperature` từ `0.2` lên `1.2`.
  - Lệnh chạy gate: `python src/run.py gate --baseline submission/reports/eval-v1-417e8368.json --candidate submission/reports/eval-v1-temp-b3397584.json`
  - Kết quả: `GATE (gate-v1): FAIL` (Exit code `1`). Trong 5 check:
    - **Đạt (3 check):** `tool_error_rate = 0.0000 <= 0.05`, `p95_latency_ratio = 1.0000 <= 1.3`, `cost_ratio = 1.0000 <= 2.0`.
    - **Hỏng (2 check):** `json_valid_rate = 0.8000 < 0.95` (tỉ lệ JSON hợp lệ tụt xuống 80%) và `score_drop = 0.2500 > 0.02` (`score` tụt từ `76.67%` xuống `51.67%`, mất 25 điểm %).
- **INCONCLUSIVE khác FAIL thế nào, vì sao không được coi là PASS:**
  - `FAIL` nghĩa là **đã có đủ bằng chứng thống kê** (`n >= 15`, `judge_coverage >= 0.9`, đầy đủ metric) và bằng chứng khẳng định candidate vi phạm ngưỡng chất lượng/vận hành → quyết định là **chặn (`blocked`)** và yêu cầu sửa bundle.
  - `INCONCLUSIVE` nghĩa là **chưa đủ bằng chứng để kết luận** (cỡ mẫu quá nhỏ, judge timeout chấm thiếu bài, hoặc thiếu metric nền) → quyết định vận hành là **tạm dừng (`paused`)** để chạy lại eval/sửa pipeline đánh giá, chứ không khẳng định bundle hỏng.
  - Tuyệt đối không được coi `INCONCLUSIVE` là `PASS` (trong CI trả exit code `2 != 0` để chặn merge), vì nếu judge sập hoặc test chỉ chạy 2 mẫu mà cho qua thì mọi lỗi nghiêm trọng đều lọt thẳng lên production ("absence of evidence is not evidence of absence").
- **Vì sao `score_drop` so với baseline:**
  - Nếu chỉ đặt một ngưỡng tuyệt đối cố định (ví dụ `score >= 0.75`), khi hệ thống đã được cải tiến lên `v2` đạt `88.33%`, một bản sửa làm chất lượng tụt 10 điểm % xuống `78.33%` vẫn vượt ngưỡng `0.75` và lọt qua gate (hiện tượng *silent regression* — "tụt vài điểm nhưng vẫn trên ngưỡng"). So `baseline.score - candidate.score <= 0.02` giúp khóa chặt thành quả của từng phiên bản production hiện hành.

## 5. CP4 — Candidate và phát hành

- **Thay đổi trong `release/bundles/v2.yaml` (`sha256:066531d357b65d97`, `langfuse_version = 2`):**
  - Giữ nguyên model `logix-mini`, `max_tokens: 256` và schema tool `lookup_order(order_id)`.
  - Giảm nhẹ `temperature` từ `0.2` xuống `0.1` để ổn định đầu ra phân loại.
  - Nhắm trực tiếp vào hai điểm yếu `priority` (70%) và `escalate` (70%) tìm thấy ở CP2 bằng cách bổ sung vào `prompt`:
    1. Mô tả ngữ nghĩa rõ ràng cho cả 5 nhãn `category`.
    2. Tiêu chí phân định cụ thể từng mức `P1` (hàng hỏng giá trị cao, trễ ≥ 7 ngày, rủi ro pháp lý), `P2` (trễ 2–6 ngày, sai địa chỉ cần điều phối lại, chậm hoàn tiền) và `P3` (hỏi đáp tài khoản/thông tin chung, trễ nhẹ 1 ngày).
    3. Quy tắc điều kiện `escalate`: đặt `true` khi thuộc mức `P1` hoặc khách VIP gặp sự cố nghiêm trọng/đe dọa pháp lý, ngược lại `false`.
    4. Một ví dụ JSON mẫu hợp lệ (few-shot example).
- **Metric v1 → v2** (đối chiếu từ `submission/reports/rel-739a29698c-baseline.json` và `submission/reports/rel-739a29698c-candidate.json`, đều `traced = true`):

| Metric | v1 (`sha256:417e8368e80dc27a`) | v2 (`sha256:066531d357b65d97`) | Thay đổi / So với policy |
|---|---|---|---|
| `score` | **76.67%** (`0.766667`) | **88.33%** (`0.883333`) | **+11.67%p** (`score_drop = -0.1167 <= 0.02`) |
| `category` / `priority` / `escalate` | `90.0%` / `70.0%` / `70.0%` | `90.0%` / **`90.0%`** / **`85.0%`** | `0%p` / **+20.0%p** / **+15.0%p** |
| `json_valid_rate` | `95.0%` | `95.0%` | Đạt (`>= 0.95`) |
| `tool_error_rate` | `0.0%` | `0.0%` | Đạt (`<= 0.05`) |
| `p95 latency` | `1053.0 ms` | `1184.2 ms` | Tỉ lệ **`1.1246x`** (`<= 1.3`) |
| `cost / item` | `$0.000065` | `$0.000114` | Tỉ lệ **`1.7538x`** (`<= 2.0`) |

- **Đánh đổi cost/latency so với giới hạn trong policy:**
  - Prompt `v2` chi tiết hơn và có thêm few-shot example nên số input token mỗi request tăng lên. Hệ quả là chi phí trung bình mỗi ticket tăng từ `$0.000065` lên `$0.000114` (`cost_ratio = 1.7538`, vẫn nằm trong trần `cost_ratio_max = 2.0` của `gate-v1`, còn dư ~12.3% ngân sách) và độ trễ `p95` tăng thêm `131.2 ms` (`p95_latency_ratio = 1.1246`, thấp hơn đáng kể trần `1.3`). Đổi lại, không cần nâng lên model đắt `logix-pro`, độ chính xác `priority` tăng vọt +20 điểm % và `escalate` tăng +15 điểm %.
- **Release `paused` (`--judge-timeout 0.3`) và `promoted`:**
  - Lần `paused`: `release_id = rel-92fd2605c9` (`2026-12-12T17:32:05+00:00`, `decision = INCONCLUSIVE`, `action = paused`, `judge_coverage = 0.7000 < 0.9`, `production_version_after = 1`), evidence: `submission/reports/rel-92fd2605c9-{baseline,candidate,gate}.json`.
  - Lần `promoted`: `release_id = rel-739a29698c` (`2026-12-12T17:32:13+00:00`, `decision = PASS`, `action = promoted`, `candidate_version = 2`, `production_version_after = 2`), evidence: `submission/reports/rel-739a29698c-{baseline,candidate,gate}.json`.
- **Link PR có check `eval-gate` xanh (so `v1 → v2`):**
  - PR #1 (đã pass `eval-gate / gate` trong 10s và merge): https://github.com/LufkyMama/K5-Track2-DAY26-VuNguyenHoangMinh-2A202603541-LLMOps-AgentOps-Release-Observability/pull/1
  - GitHub Actions run: https://github.com/LufkyMama/K5-Track2-DAY26-VuNguyenHoangMinh-2A202603541-LLMOps-AgentOps-Release-Observability/actions/runs/49001954409
  - Ảnh chụp bằng chứng: `submission/evidence/cp4-pr-green.png`.
- **So sánh trace v1 và v2 trên cùng một ticket (trong lần promote `rel-739a29698c`):**
  - **Ticket `T021`** (tủ lạnh mini 11.5 triệu bị vỡ):
    - Trace `v1` (`v1-417e8368`): `82656021448d108c3324c98beab40f73` (https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/82656021448d108c3324c98beab40f73) → trả về `"priority": "P3"` (`field_accuracy = 0.67`).
    - Trace `v2` (`cand-066531d3`): `238e2e61cae740132adc4a31f4682682` (https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/238e2e61cae740132adc4a31f4682682) → trả về `"priority": "P1", "escalate": true` (`field_accuracy = 1.0`).
  - **Ticket `T046`** (khách VIP giao trễ 7 ngày):
    - Trace `v1`: `73fd848452502d3dbac415295521d290` → trả về `"escalate": false` (`field_accuracy = 0.67`).
    - Trace `v2`: `56b82f359c3f0803536487969f9b1852` → trả về `"priority": "P1", "escalate": true` (`field_accuracy = 1.0`).

## 6. CP5 — Báo cáo sự cố hotfix

- **Timeline sự cố** (theo `release/audit_log.jsonl`, `release/registry.json` và PR #2, mã sự cố `INC-2601`):
  - `2026-12-12T17:32:20Z`: Đồng nghiệp đẩy bundle `release/bundles/v3-hotfix.yaml` (`sha256:6b934a205303817a`, `langfuse_version = 3`) với commit message *"Tăng độ sáng tạo cho phần summary gửi khách"*, mở PR #2 trên GitHub → workflow `eval-gate / gate` báo **FAIL (đỏ sau 9s)** và chặn merge.
  - `2026-12-12T17:32:29Z` (`rel-411ff49496`): Chạy pipeline `release` → Eval gate trả `FAIL`, hệ thống tự động **`blocked`**, giữ nguyên `production = v2`.
  - `2026-12-12T17:32:36Z` (`rel-002f016a5c`): Bộ phận Sales vẫn ép lên theo cam kết SLA khách hàng → thực hiện **`override-promoted`** (`emergency-promotion-v1`, ticket `INC-2601`), nhãn `production` chuyển sang `v3`.
  - `2026-12-12T17:32:41Z` (`run_id = eval-main-beefc98e` trong `submission/reports/eval-v3-hotfix-6b934a20.json`, `traced = true`): Quan sát `production` (`v3-6b934a20`) trên Langfuse ghi nhận lỗi JSON hàng loạt (`json_valid_rate = 75.0%`) và điểm phân loại sụt giảm nghiêm trọng (`score = 60.0%`).
  - `2026-12-12T17:32:44Z` (`rel-ed9963c9d8`): Thực thi **`rolled-back`** về `version = 2` (`sha256:066531d357b65d97`) kèm ticket `INC-2601` → `production` phục hồi ngay lập tức về `v2` (cả trong `registry.json` lẫn label trên Langfuse Prompt Management).
- **Thay đổi trong hotfix** (`python src/run.py diff --a release/bundles/v2.yaml --b release/bundles/v3-hotfix.yaml`):
  - Trường pinned duy nhất thay đổi: `params` — cụ thể `temperature` bị đẩy từ **`0.1` lên `1.3`** (`max_tokens` giữ nguyên `256`).
- **Nguyên nhân gốc và chuỗi bằng chứng:**
  1. **Thay đổi cấu hình:** Đồng nghiệp muốn phần `summary` "sáng tạo hơn" nên tăng `temperature: 0.1 -> 1.3` cho toàn bộ lời gọi sinh JSON có cấu trúc.
  2. **Biểu hiện trên trace Langfuse (`cand-6b934a20` trong `rel-411ff49496-candidate.json` và `v3-6b934a20` trong `eval-v3-hotfix-6b934a20.json`):** `temperature = 1.3` vừa làm nhiễu xác suất chọn nhãn phân loại vừa làm gãy cú pháp JSON (generation mang `level = WARNING`, `json_valid = 0.0`):
     - **Ticket `T002`** (`trace_id` lúc gate chặn: `383d2a35d5bceb1a978fb8a6765d5688` — https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/383d2a35d5bceb1a978fb8a6765d5688; `trace_id` trên production sau override: `a7fce6d8a638b010fdfb6a0f93951994`): ở `v2` trả JSON hợp lệ đúng 3/3 trường (`sai_dia_chi / P2 / false`); sang `v3-hotfix` output hỏng cú pháp `{"category": "sai_dia_chi", "priority": P3", ...}` → `json_valid = 0`, `field_accuracy = 0`.
     - **Ticket `T026`** (`trace_id` lúc gate chặn: `9c33e80faef9da6e3b2aca485de5e24c` — https://cloud.langfuse.com/project/cmxknux3g014aad0fblxy4gby/traces/9c33e80faef9da6e3b2aca485de5e24c; `trace_id` trên production sau override: `a0b651a90c4bc56acb326f4f4a792937`): ở `v2` đúng 3/3 trường (`hoan_tien / P2 / false`); sang `v3-hotfix` hỏng cú pháp `{"category": "hoan_tien", "priority": P2", ...}` → `json_valid = 0`, `field_accuracy = 0`.
     - **Ticket `T021`** (`trace_id` lúc gate chặn: `f40fe5545578e2e859b699f29ebd586d`; sau override: `691547a1a9bebc1ce49894fb4be2a4b1`): JSON vẫn hợp lệ nhưng độ ngẫu nhiên cao làm `priority` tụt ngược từ `"P1"` (ở `v2`) về `"P3"` (`field_accuracy` tụt từ `1.0` xuống `0.67`).
  3. **Check gate bị vi phạm (`submission/reports/rel-411ff49496-gate.json`):**
     - `json_valid_rate = 0.7500` (**vi phạm** ngưỡng tuyệt đối `>= 0.95`, có tới 5/20 ticket lỗi parse JSON: `T002`, `T008`, `T024`, `T026`, `T049`).
     - `score_drop = 0.2833` (**vi phạm** ngưỡng tương đối `<= 0.02`, điểm tổng tụt 28.33 điểm % từ `88.33%` xuống `60.00%`: `category` tụt `90% -> 65%`, `priority` tụt `90% -> 55%`, `escalate` tụt `85% -> 60%`).
- **Nếu policy chỉ có ngưỡng tuyệt đối, lỗi này có bị bắt không? (dẫn số):**
  - **Với lỗi riêng của MSSV `2A202603541` (`temperature = 1.3`):** **CÓ**, policy chỉ có ngưỡng tuyệt đối (`json_valid_rate >= 0.95`, `tool_error_rate <= 0.05`) vẫn bắt được bản này nhờ check `json_valid_rate = 0.7500 < 0.95`.
  - **Tuy nhiên**, nếu đồng nghiệp chỉ tăng `temperature` nhẹ hơn một chút (ví dụ lên `1.0`), khi đó thành phần phạt cú pháp `max(0, temperature - 1.0) * 0.6 = 0` nên `json_valid_rate` vẫn đạt đúng **`0.9500 >= 0.95`** và `tool_error_rate = 0.0000 <= 0.05`, trong khi `score` vẫn tụt mạnh vì nhiễu phân loại! Khi đó policy chỉ dùng ngưỡng tuyệt đối (không có `score_drop <= 0.02` so với baseline) sẽ **bỏ lọt hoàn toàn** regression chất lượng.
- **Override (`reason`, `ticket`) và cơ chế kiểm soát override:**
  - Đã dùng `--override emergency-promotion-v1 --reason "Sales yeu cau phat hanh khan cap hotfix luc 23h theo cam ket SLA khach hang" --ticket INC-2601`.
  - Trong thực tế sản xuất, override cần được kiểm soát chặt hơn bằng: (1) **Two-person rule / phê duyệt 2 chiều** (người viết hotfix không thể tự override mà cần On-call Lead / Incident Commander duyệt); (2) **Hard-block các ngưỡng an toàn sàn** (không cho phép override khi `json_valid_rate < 0.85` hoặc vi phạm bảo mật/PII, bất kể áp lực kinh doanh); (3) **TTL & Auto-rollback** (override bắt buộc gắn thời hạn hết hiệu lực và cảnh báo tự động rollback nếu tỷ lệ lỗi runtime vượt ngưỡng trong 15 phút đầu); (4) **Post-incident review bắt buộc** cho mọi dòng `override-promoted` trong `audit_log.jsonl`.
- **Rollback — lệnh, thời gian thực hiện và vì sao nhanh hơn rollback code:**
  - Lệnh: `python src/run.py rollback --to-version 2 --reason "Giam sat production phat hien json_valid_rate tut xuong 75% va score tut 28.3% do temperature=1.3 trong v3-hotfix" --ticket INC-2601`
  - Thời gian thực hiện: **~1 giây** (chỉ một thao tác nguyên tử cập nhật con trỏ `"production": 2` trong `release/registry.json`, đồng bộ label `production` về version 2 trên Langfuse Prompt Management và append 1 dòng `rel-ed9963c9d8` vào `release/audit_log.jsonl`).
  - Nhanh và an toàn hơn rollback code vì không phải `git revert`, không cần chờ CI build image, không cần chạy lại eval suite hay redeploy/restart dịch vụ; mặt khác, vì `v2` (`sha256:066531d357b65d97`) là bất biến trong registry nên ta chắc chắn khôi phục đúng 100% cấu hình ổn định trước sự cố.
- **Phòng ngừa — đề xuất cải tiến policy / quy trình:**
  1. Tách tác vụ phân loại có cấu trúc (`category, priority, escalate` với `temperature <= 0.2` + Structured Outputs / JSON Schema enforcement) khỏi tác vụ viết lời nhắn tự nhiên cho khách nếu thực sự cần văn phong linh hoạt.
  2. Bổ sung **schema/lint check tĩnh cho bundle** ngay trước bước eval: cảnh báo hoặc chặn mọi bundle phân loại đặt `temperature > 0.5` hoặc `max_tokens < 128`.
  3. Phân tầng quyền override trong `policy.yaml`: `emergency-promotion-v1` chỉ được phép vượt ngưỡng `cost_ratio` hoặc `p95_latency_ratio` tạm thời, **cấm override** khi hỏng `json_valid_rate` hoặc `tool_error_rate`.
  4. Áp dụng **sticky canary rollout** (5% → 25% → 50%) thay vì cắt 100% traffic sang bản override ngay lập tức.
- **Link PR có check `eval-gate` đỏ (không merge):**
  - PR #2 (đang mở, `eval-gate / gate` fail đỏ sau 9s): https://github.com/LufkyMama/K5-Track2-DAY26-VuNguyenHoangMinh-2A202603541-LLMOps-AgentOps-Release-Observability/pull/2
  - GitHub Actions run: https://github.com/LufkyMama/K5-Track2-DAY26-VuNguyenHoangMinh-2A202603541-LLMOps-AgentOps-Release-Observability/actions/runs/49004369428
  - Ảnh chụp bằng chứng: `submission/evidence/cp5-pr-red.png`.

## 7. Bonus

- **B1 — Canary sticky theo session (`src/lab/canary.py`, `tests/test_my_canary.py`):**
  - **Các test tự viết kiểm tra gì:**
    1. `test_sticky_across_percent_changes`: Tìm session có `bucket` nằm trong `[5, 25)`, gán ở mức `5%` (vào `"stable"`), sau đó tăng tỉ lệ canary lên `25%` rồi `50%` và kiểm tra ở các lượt hội thoại kế tiếp session đó vẫn giữ nguyên `"stable"`; đồng thời kiểm tra session đã vào `"canary"` không bị đẩy ngược về `"stable"` khi giảm tỉ lệ về `0%`. (Nếu `assign` tính lại `bucket < canary_percent` ở mỗi lượt mà không lưu `assignments`, test này sẽ FAIL ngay ở lượt `25%`).
    2. `test_abort_drains_inflight_canary_and_routes_new_sessions_to_stable`: Kiểm tra khi `abort()`, `canary_percent` về `0`, danh sách trả về chứa đúng các `session_id` đang ở `"canary"` được sắp xếp tăng dần, các session đang mở vẫn tiếp tục được phục vụ nhất quán cho tới khi `end_session()` (controlled drain), trong khi mọi session mở mới (kể cả `bucket = 0` hay gọi lại `set_percent`) đều đi vào `"stable"`.
    3. `test_end_session_allows_reassignment`: Kiểm tra `end_session()` giải phóng bộ nhớ để session mới sau khi đóng ticket được phân luồng theo tỉ lệ mới.
  - **Vì sao hash ổn định theo `session_id` vẫn chưa đủ nếu mỗi lượt lại đánh giá theo tỉ lệ hiện tại:**
    - Dù `bucket(session_id) = hash(salt:session_id) % 100` là hằng số cho mỗi `session_id` (ví dụ `bucket("T900") = 12`), phép so sánh phi trạng thái `bucket(session_id) < canary_percent` vẫn phụ thuộc vào biến động của `canary_percent` theo thời gian. Ở lượt chat 1 khi `canary_percent = 5`, `12 < 5` là `False` → ticket dùng bundle `stable (v2)`. Sang lượt chat 2 khi vận hành nâng `canary_percent = 25`, `12 < 25` thành `True` → chính ticket đang mở đó bị tráo sang bundle `canary (v3)` giữa chừng, gây mâu thuẫn ngữ cảnh hội thoại, đổi giọng văn/tool schema và làm nhiễu phép đo A/B theo cấp độ ticket. Do đó bắt buộc phải ghi nhận cohort ngay lượt đầu tiên (`self.assignments[session_id]`) và giữ cố định suốt vòng đời session.
- **B2 — Drift đầu vào (`src/lab/drift.py`, `submission/evidence/b2-drift.txt`, `submission/reports/eval-v2-066531d3.json`, `run_id = eval-peak-fdb15f37`, `traced = true`):**
  - **Kết quả đo PSI giữa tập `main` của `2A202603541` và tập mùa cao điểm `peak`:**
    - Phân phối `category` (`main` → `peak`): `giao_tre` tăng vọt **`35.0% -> 57.5%`**, `hang_hong` giảm `15.0% -> 5.0%`, `sai_dia_chi` giảm `30.0% -> 17.5%`, `hoan_tien` giữ `10.0% -> 10.0%`, `khac` giữ `10.0% -> 10.0%`.
    - **`PSI = 0.2889`** → mức cảnh báo **`drift`** (`> 0.2`).
  - **Ảnh hưởng của drift tới metric production dù bundle `v2` (`sha256:066531d357b65d97`) hoàn toàn không đổi:**
    - So sánh `v2` trên `main` (`ds-06b1ee8f65`) và trên `peak` (`ds-d9091a25eb`):
      - `category_acc` giảm từ **`90.0%` xuống `85.0%`** (-5.0 điểm %).
      - `p95_latency_ms` tăng từ **`1184.2 ms` lên `1207.6 ms`** (+23.4 ms; độ trễ trung bình tăng từ `1086.7 ms` lên `1106.2 ms`) do tỷ lệ ticket cần gọi tool `lookup_order` tăng từ `13/20` (65%) lên `15/20` (75%) khi nhóm `giao_tre` chiếm đa số!
      - Như vậy, metric vận hành trên production có thể xấu đi (độ trễ cao hơn, accuracy một số trường giảm) hoàn toàn do **data drift** mùa vụ chứ không phải do ai đổi bundle. Nếu không đo PSI kèm theo phiên bản bundle, đội trực sẽ nhầm lẫn đây là lỗi release và rollback vô ích.
  - **Đề xuất ngưỡng cảnh báo để tránh báo động giả (alert fatigue):**
    - Tính PSI trên **cửa sổ trượt có cỡ mẫu đủ lớn** (ví dụ `N >= 200` ticket mỗi cửa sổ 6 giờ hoặc 24 giờ; không báo động khi `N < 100` vì nhiễu mẫu nhỏ dễ sinh PSI giả > 0.1).
    - Phân 2 tầng cảnh báo kèm điều kiện duy trì liên tiếp (consecutive windows):
      - `0.10 <= PSI <= 0.20` trong **2 cửa sổ liên tiếp**: mức **`watch`** (gửi thông báo Slack kênh vận hành, tăng tần suất lấy mẫu human/LLM judge cho nhóm category tăng đột biến).
      - `PSI > 0.20` trong **2 cửa sổ liên tiếp** (hoặc `PSI > 0.30` ngay lập tức với `N >= 200`): mức **`drift` page/ticket** — kích hoạt kiểm tra chéo với độ trễ tool backend (`lookup_order`) và cập nhật bộ dữ liệu offline eval (`golden set`) theo phân phối mùa cao điểm mới trước đợt release kế tiếp.

## 8. Khó khăn và cách xử lý

- **Thứ tự baseline trong `release/registry.json` khi mở PR chạy GitHub Actions `eval-gate`:**
  - *Nguyên nhân:* Workflow `.github/workflows/eval-gate.yml` đọc `release/registry.json` trên nhánh `main` làm baseline khi kiểm tra các bundle thêm/sửa trong PR. Nếu đã promote `v2` vào `registry.json` trên `main` trước khi mở PR `v2.yaml`, CI sẽ so `v2` với chính `v2` thay vì `v1 → v2`.
  - *Cách xử lý:* Đẩy trạng thái CP2–CP3 (`registry.json` trỏ `production -> v1`) lên `main` trước, mở PR #1 thêm `release/bundles/v2.yaml` để `eval-gate` chạy đúng phép so `v1 → v2` (check xanh), merge PR #1 rồi mới chạy `release` promote `v2` và mở PR #2 cho `v3-hotfix.yaml` (check đỏ so với `v2`).
- **Cẩn trọng ghi đè file report mặc định khi chạy `eval --limit 10` ở CP3:**
  - *Nguyên nhân:* Lệnh `python src/run.py eval --bundle release/bundles/v1.yaml` mặc định lưu vào `submission/reports/eval-v1-417e8368.json`. Nếu chạy thêm `--limit 10` mà không truyền `--out`, file baseline 20 mẫu của CP2 sẽ bị ghi đè.
  - *Cách xử lý:* Sử dụng cờ `--out submission/reports/eval-v1-limit10-417e8368.json` để bảo toàn nguyên vẹn report baseline CP2.
- **Sai số dấu phẩy động ở biên ngưỡng của `gate.py`:**
  - *Nguyên nhân:* Trong chuẩn IEEE-754, hiệu `0.80 - 0.78 = 0.020000000000000018 > 0.02`. Nếu tự viết phép so sánh `<=` thô thay vì dùng hàm tiện ích `check()` có dung sai `EPS = 1e-9`, các trường hợp nằm đúng trên biên ngưỡng `score_drop_max = 0.02` sẽ bị đánh `FAIL` oan.
  - *Cách xử lý:* Truyền giá trị thực trực tiếp vào hàm `check()` có sẵn và dùng dung sai `EPS` nhất quán cho kiểm tra `judge_coverage >= min_judge_coverage`.

## 9. Tự đánh giá

- **Điểm tự chấm theo `RUBRIC.md` (dựa trên bằng chứng hiện có trong repo):**
  - `C1 — Trace agent ADK`: **2 / 10** (đã hoàn thành code TODO 2–7 trong `src/part1_adk_tracing.py` và giải thích cơ chế `run_async()`; đã chạy thành công trên Gemini, xác minh đủ 4 trace qua API Langfuse và bổ sung 4 ảnh giao diện sau lần tự chấm này)
  - `C2 — Release unit và baseline`: **14 / 15** (pass toàn bộ test digest, `registry.json` có `langfuse_version = 1`, report `eval-v1-417e8368.json` có `traced: true` và dẫn đúng 2 `trace_id` thực tế; còn cần bật nút `Share -> Public` hoặc bổ sung ảnh chụp màn hình Langfuse)
  - `C3 — Eval gate`: **25 / 25** (pass toàn bộ test gate công khai & trường hợp biên, đủ 2 log `INCONCLUSIVE` / `FAIL` khớp report `traced: true` và giải thích đầy đủ)
  - `C4 — Candidate và phát hành`: **19 / 20** (`v2.yaml` PASS gate tăng score lên `88.33%`, audit đủ `paused` + `promoted`, có PR #1 check `eval-gate` xanh + ảnh `cp4-pr-green.png` và đối chiếu `trace_id` `v1`/`v2`; còn cần bật `Share -> Public` hoặc lưu ảnh chụp màn hình trace Langfuse)
  - `C5 — Sự cố hotfix`: **19 / 20** (`v3-hotfix.yaml` bị chặn trên PR #2 check đỏ + ảnh `cp5-pr-red.png`, audit đủ `blocked` → `override-promoted` → `rolled-back` về `v2`, dẫn `trace_id` thực tế của `T002`/`T026`/`T021`; còn cần bật `Share -> Public` hoặc lưu ảnh chụp màn hình trace Langfuse)
  - `C6 — Báo cáo và nộp bài`: **8 / 10** (đúng tên repo & báo cáo, toàn bộ 13 report eval `traced: true` + 4 report gate + registry + audit đã commit & push, phần khó khăn và tự đánh giá trung thực; còn bước bật public link trace trên giao diện Langfuse và nộp link trên LMS)
  - **Tổng điểm chính theo bằng chứng hiện có:** **87 / 100** *(tự chấm trước khi bổ sung 4 ảnh CP1; còn bước xác minh quyền xem các trace chưa có ảnh cho coach và xác nhận nộp LMS)*
  - **Bonus hiện có:** `B1` (**5 / 5**) + `B2` (**5 / 5**) = **10 / 10**
- **Điều học được nhiều nhất:**
  - Sự khác biệt cốt lõi giữa triển khai phần mềm truyền thống và LLMOps: mọi thành phần cấu hình (`model`, `params`, `prompt`, `tools`) đều là "mã nguồn hành vi" phải được khóa bằng content digest bất biến; đồng thời một eval gate thực chiến phải tách bạch rõ 3 trạng thái `PASS` / `FAIL` / `INCONCLUSIVE` và kết hợp cả ngưỡng tuyệt đối lẫn ngưỡng tương đối so với baseline để ngăn chặn suy thoái âm thầm.

## 10. Tài liệu tham khảo

- **Tài liệu đã dùng:**
  - Bài giảng Slide Day26 — *LLMOps & AgentOps: Release Management, Eval-Gated CI/CD & Observability* (§1–§5).
  - Langfuse Documentation & Cookbook — *Observability for Google ADK (OpenTelemetry / OpenInference)*: https://langfuse.com/docs/integrations/google-adk
  - Google ADK Python SDK (`google-adk 2.x`) Documentation — `Agent`, `Runner.run_async`, `Workflow`.
- **Công cụ AI đã dùng, dùng cho phần nào:**
  - Google Antigravity (trợ lý lập trình AI): hỗ trợ rà soát đặc tả docstring, viết bộ test kiểm tra trường hợp biên (`tests/test_edge_cases.py`, `tests/test_my_canary.py`) và tổng hợp cấu trúc báo cáo dựa trên số liệu, `trace_id` và PR thực chạy từ CLI của MSSV `2A202603541`.
  - ChatGPT (Codex): kiểm tra môi trường, gợi ý các TODO, chạy và xử lý lỗi phụ thuộc cho CP1, đối chiếu trace/score qua API Langfuse và xác minh kết quả test, gate, audit và GitHub Actions.
