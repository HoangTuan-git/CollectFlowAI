# 10 — Linh vật Glaux: kế hoạch và trạng thái tích hợp

> Kế hoạch gốc chép từ `D:\MOMO CONTEST\MASCOT\README.md` (glaux-mascot 1.3.0, ngày 02/12/2026); phần dưới đường kẻ giữ nguyên văn.
> Mục này (§0) ghi những gì ĐÃ làm trong repo và chỗ lệch so với kế hoạch. Thư viện gốc vẫn ở `D:\MOMO CONTEST\MASCOT\glaux-mascot`.

## 0. Trạng thái tích hợp (02/12/2026, phiên UI)

**Quyết định của chủ dự án:** tên hiển thị trên frontend là **GlauxFlow** (docs và backend giữ tên CollectFlow AI) — **thay bởi quyết định 03/12/2026: toàn hệ thống (frontend, chuỗi backend người dùng thấy như thư giải trình và tên doanh nghiệp, docs) đổi thành GlauxFlow; chỉ định danh nội bộ `collectflow*` giữ nguyên** ·
trang nghiệp vụ có cả sáng và tối, có nút chuyển (mặc định theo hệ điều hành); trang chủ giới thiệu luôn tối ·
Glaux chỉ làm phía frontend lần này · thêm Lenis cho cuộn mượt.

| Hạng mục (§13) | Trạng thái | Ở đâu |
| :-- | :-- | :-- |
| Chép thư viện, import bản ESM | ✅ | `frontend/src/vendor/glaux/` (bản `.mjs` + kiểu `.d.mts`), component TS `frontend/src/components/Glaux.tsx` |
| Ảnh tĩnh | ✅ 17 ảnh cận mặt + 4 ảnh toàn thân | `frontend/public/glaux/` (favicon = `glaux-idle-face.svg`) |
| Glaux ở màn hình đăng nhập (§9.5) | ✅ | `/login` (120px): happy + hop khi đăng nhập thành công, meh + lắc đầu khi sai. Trang chủ KHÔNG còn Glaux động (xem dưới) |
| Bảng agent (§9.2) | ✅ một phần | `frontend/src/components/AgentPanel.tsx` trong AI Agent Workspace: Glaux 56px + dòng trạng thái `aria-live` + nhật ký từng bước |
| Trường `state` trong sự kiện agent + SSE (§8) | ☐ **chưa** | agent-service do phiên A giữ (M7). Tạm thời: nhật ký dựng từ `tool_traces` sau khi lượt chạy xong, phát lại mỗi bước 650 ms; trong lúc chạy chỉ báo “đang điều tra… N giây” |
| Icon trạng thái trong danh sách hồ sơ (§9.4) | ✅ | `CaseList`: ảnh tĩnh 22px, hồ sơ chờ duyệt lên đầu; ánh xạ ở `frontend/src/components/glauxAgent.ts` |
| Trạng thái trống (§9.5) | ✅ | danh sách hồ sơ trống: `happy` (không có hồ sơ) / `meh` (lọc không ra) |
| Lời chào tổng quan | ✅ (thêm, ngoài kế hoạch) | ảnh tĩnh `happy`, đổi `warning` khi có đề xuất chờ duyệt |
| Toast, avatar tin nhắn agent | ☐ | app chưa có toast / tin nhắn agent |
| Kiểm thử Chrome/Edge/Safari, giảm chuyển động, mở đóng 50 lần | ☐ một phần | đã chụp Edge headless máy tính + mobile, sáng + tối, 0 lỗi console; chưa Safari, chưa đo rò bộ nhớ |

**Ánh xạ đã chốt trong code** (`glauxAgent.ts`): `check_rules` BLOCK ⇒ `rule_block`, khác ⇒ `rule_check` ·
`retrieve_policy` / `search_case_documents` / `query_case_graph` / `graph_rag` có kết quả ⇒ `evidence_found`, không ⇒ `retrieval` ·
`create_case_proposal` / `submit_for_approval` ⇒ `approval_pending` · tool lỗi ⇒ `system_error`.
Kết thúc lượt: có đề xuất ⇒ `approval_pending` (guardrail REQUIRE_APPROVAL ⇒ `limit_exceeded`) · timeout/error ⇒ `system_error` ·
guardrail BLOCK ⇒ `rule_block` · còn lại ⇒ `insufficient_evidence`.
Hồ sơ: PROPOSED ⇒ `warning` · WAITING_EVIDENCE, DISPUTED ⇒ `wow` · INVESTIGATING ⇒ `focus` · IN_PAYMENT ⇒ `loading` ·
RESOLVED, CLOSED ⇒ `success` · NEW, EXTENDED ⇒ không icon.

**Lệch so với kế hoạch:** (1) kế hoạch đặt bảng agent trong màn hình hồ sơ; hiện nằm ở AI Agent Workspace vì agent chạy
khi bấm “Bắt đầu điều tra”, chưa tự chạy khi mở hồ sơ (đổi luồng này là quyết định nghiệp vụ, chưa làm).

**Trang chủ giới thiệu (chủ dự án góp ý 02/12: mascot “lố”, nội dung quá kỹ thuật):** trang chủ bán SẢN PHẨM cho đội tài chính –
kế toán, không bán mascot. Glaux chỉ còn là avatar tĩnh nhỏ (“Trợ lý Glaux”) trong các màn hình sản phẩm minh hoạ, đúng vai
“gương mặt của agent” ở §9.1. Đã bỏ: Glaux 120px ở hero, section ghim xoay quanh Glaux, section “Gặp Glaux” + bảng 10 biểu cảm.

## Hình và chuyển động trên trang nghiệp vụ (chủ dự án chốt 02/12/2026)

- **Luôn dùng Glaux TOÀN THÂN** (dáng `idle` đứng thẳng, mắt tròn), không dùng bản cắt cận mặt `-face` (trông như bị xén).
  Component `GlauxStill` vẽ một lần bằng thư viện (`animate: false`) nên tự đúng theme sáng (bóng đổ) / tối (quầng sáng).
- **Chỉ 3 trạng thái:** CHỜ (`idle`) · LÀM VIỆC (`focus`, app state `working`) · HOÀN THÀNH (`success`).
  Ý nghĩa chi tiết (Rule Engine chặn, thiếu căn cứ, lỗi, vượt hạn mức) do **dòng chữ** nói, không do biểu cảm.
- **Glaux CÓ chuyển động** (chủ dự án chỉnh lại 02/12: không để đứng yên), nhưng chỉ 3 động tác tiêu biểu của thư viện:
  chờ = thở, đung đưa, chớp mắt, nhìn theo con trỏ · làm việc = mắt tập trung + bánh răng quay · hoàn thành = dấu tích + nhảy một cái.
  Chuyển động nền của thư viện chỉ nhấp nhô ~1,5 px (đo 02/12) nên nhìn như đứng yên ⇒ `Glaux.tsx` phát thêm động tác định kỳ:
  CHỜ cứ 6–8 s vẫy tay / gật / nhún (luân phiên) · LÀM VIỆC gật đầu mỗi 2,4 s. Tắt khi bật giảm chuyển động. Đo lại: trong 8 s
  tay xoay tới 152° (vẫy), mặt dịch ngang 9,5, nhấp nhô 3 px.
  Dùng ở: lời chào Tổng quan (làm việc khi đang tải số liệu → chờ), bảng agent (chờ → làm việc → hoàn thành / về chờ),
  ô trống danh sách hồ sơ (hoàn thành khi không còn hồ sơ, chờ khi lọc không ra).
- **Đứng yên** chỉ ở chỗ nhỏ, lặp nhiều: icon 24px trên từng dòng danh sách hồ sơ, avatar 18px “Glaux trả lời”, màn hình minh hoạ trang chủ.
- Danh sách hồ sơ: chờ duyệt / chờ chứng từ / tranh chấp ⇒ chờ · đang điều tra / đang thanh toán ⇒ làm việc · đã xử lý ⇒ hoàn thành.
- Lời chào Tổng quan: luôn dáng chờ (giống hình mẫu chủ dự án gửi), chữ nói có bao nhiêu đề xuất chờ duyệt.
- `/login` do chủ dự án tự chỉnh (có trạng thái riêng khi gõ mật khẩu), không thuộc quy ước này.

## Hiệu năng (đo 02/12/2026)

Đo trên trang AI Agent Workspace (1 Glaux động, 72px), Edge headless, 5 giây, `TaskDuration` của luồng chính:

| | Máy thường | CPU chậm 4 lần |
| :-- | :-- | :-- |
| Không Glaux | 33 ms CPU/giây | 41 ms/giây |
| Glaux bản gốc (60 fps) | 258 ms/giây (≈ +225, ~22% một nhân) | 360 ms/giây |
| **Glaux sau khi vá (30 fps + `contain`)** | **122 ms/giây (≈ +90)** | **196 ms/giây** |

FPS của trang luôn 58–60 (không giật); bộ nhớ JS ~4,5 MB. Chi phí chính là bố cục + vẽ lại SVG mỗi khung, không phải JS.
Hai chỗ vá: (1) `frontend/src/vendor/glaux/glaux-mascot.mjs` — vòng lặp vẽ tối đa ~30 khung/giây (có chú thích “GlauxFlow vá”;
**đã vá cả bản gốc** `D:\MOMO CONTEST\MASCOT\glaux-mascot\dist\glaux-mascot.js` + `.mjs` và ghi vào README §14 của thư viện, 02/12) · (2) `Glaux.tsx`: khung bọc có
`contain: layout paint style`. Thư viện vốn tự dừng vẽ khi tab ẩn hoặc Glaux ra khỏi màn hình; bản tĩnh (`GlauxStill`) chỉ vẽ một lần.
Vì vậy giữ quy ước: mỗi màn hình tối đa một Glaux động.

## Xưng hô của agent (chủ dự án chốt 02/12/2026)

Agent mang hình Glaux nên **đôi khi tự xưng “Glaux”**, ở các khoảnh khắc then chốt: bắt đầu (“Glaux đang đọc hồ sơ…”),
tìm thấy căn cứ, đề xuất (“Glaux đã đề xuất, chờ bạn duyệt”), thiếu căn cứ, gặp lỗi. Các dòng tiến trình khác giữ trung tính.

- Không xưng “mình”/“tôi”: giọng nghiệp vụ tài chính; gọi người dùng là “bạn”.
- Kết quả kiểm tra giữ đúng nguồn: “Rule Engine đã chặn…”, không viết thành “Glaux chặn” (Rule Engine mới là thứ quyết định).
- Câu về tiền chỉ nói điều đã xác minh; không để Glaux “hứa” thu được hay “xác nhận” thanh toán.
- Trang chủ: giới thiệu một lần “Glaux, trợ lý AI của GlauxFlow”; câu hỏi đáp và cam kết an toàn vẫn dùng “trợ lý AI” cho người đọc lần đầu.
- Đã áp ở frontend: `glauxAgent.ts` (EVENT_LINE), `AgentPanel.tsx`, nhãn “Glaux trả lời” trên câu trả lời agent (`domain.tsx`),
  nút “Glaux đang điều tra…”, các màn hình minh hoạ ở trang chủ.
- **Chưa áp ở câu trả lời do LLM sinh** (`answer`): cần thêm một dòng vào system prompt của agent-service (vd “Bạn là Glaux, trợ lý
  thu hồi công nợ của GlauxFlow; khi cần thì tự xưng Glaux, không xưng mình/tôi”). Việc này đổi prompt ⇒ phải chạy lại eval
  (AGENTS.md: eval chạy như route thật), nên để phiên A làm sau M7 hoặc gộp vào M7 nếu chủ dự án duyệt.

## Việc còn lại khi agent-service được nhả

1. agent-service phát `data: {"state": "<sự kiện §6.2>", "message": "…"}` qua SSE cho từng bước của lượt chạy.
2. `AgentPanel` nghe SSE thay cho phát lại `tool_traces` (ánh xạ giữ nguyên; giữ mỗi trạng thái ≥ 600 ms).
3. Diễn tập kịch bản §13 và chạy lại TC-01 → TC-06.

---

# Glaux — linh vật AI của GlauxFlow

Glaux là chú cú trắng 3D vẽ hoàn toàn bằng **SVG + JavaScript thuần**, không phụ thuộc thư viện ngoài. Hình dáng được đo trực tiếp từ ảnh mẫu `MASCOT.png`. Glaux có 17 biểu cảm, 5 trạng thái ứng dụng, 9 chuyển động lò xo có easing, và phản ứng theo sự kiện của AI Agent.

- Phiên bản: **1.3.0**
- README: thêm mục 9 "Glaux trong giao diện GlauxFlow" (bố cục, kịch bản, danh sách hồ sơ) và `examples/agent-panel.html`
- Dung lượng thư viện: khoảng 44 KB (chưa nén)
- Trình duyệt: Chrome, Edge, Firefox, Safari bản hiện hành

---

## Mục lục

1. [Cấu trúc thư mục](#1-cấu-trúc-thư-mục)
2. [Cài đặt nhanh](#2-cài-đặt-nhanh)
3. [Tuỳ chọn khởi tạo](#3-tuỳ-chọn-khởi-tạo)
4. [API](#4-api)
5. [17 biểu cảm](#5-17-biểu-cảm)
6. [Trạng thái: setState()](#6-trạng-thái-setstate)
7. [Chuyển động: play()](#7-chuyển-động-play)
8. [Nối với luồng AI Agent](#8-nối-với-luồng-ai-agent)
9. [Glaux trong giao diện GlauxFlow](#9-glaux-trong-giao-diện-glauxflow)
10. [Hiệu năng và khả năng tiếp cận](#10-hiệu-năng-và-khả-năng-tiếp-cận)
11. [Tài nguyên tĩnh (SVG, PNG)](#11-tài-nguyên-tĩnh-svg-png)
12. [Bảng màu](#12-bảng-màu)
13. [Kế hoạch tích hợp](#13-kế-hoạch-tích-hợp)
14. [Nhật ký thay đổi](#14-nhật-ký-thay-đổi)

---

## 1. Cấu trúc thư mục

```
glaux-mascot/
├── README.md                     Tài liệu này
├── package.json                  Khai báo gói (main / module / types / exports)
├── dist/
│   ├── glaux-mascot.js           Bản UMD: dùng bằng thẻ <script>, gắn vào window.GlauxMascot
│   ├── glaux-mascot.mjs          Bản ES module: import GlauxMascot from '...'
│   └── glaux-mascot.d.ts         Khai báo kiểu cho TypeScript
├── integrations/
│   ├── react/Glaux.jsx           Component React <Glaux />
│   └── vue/Glaux.vue             Component Vue 3 <Glaux />
├── examples/
│   ├── basic.html                Ví dụ thẻ <script>, nền tối, đổi 5 trạng thái
│   ├── agent-panel.html          Màn hình hồ sơ + bảng agent + danh sách hồ sơ (mục 9)
│   ├── agent-flow.html           Mô phỏng luồng điều tra một hồ sơ (ES module)
│   └── agent-bridge.js           Cầu nối sự kiện agent -> Glaux (SSE / WebSocket)
├── demo/
│   └── index.html                Glaux Mascot Studio (tự chứa, mở trực tiếp được)
└── assets/
    ├── svg/                      34 file SVG tĩnh: 17 biểu cảm × (toàn thân, cận mặt)
    └── png/                      34 file PNG nền trong suốt, rộng 512px
```

> `examples/agent-flow.html` dùng ES module nên cần mở qua máy chủ cục bộ, ví dụ chạy `npx serve .` trong thư mục `glaux-mascot` rồi mở `http://localhost:3000/examples/agent-flow.html`. Các file còn lại mở trực tiếp được.

---

## 2. Cài đặt nhanh

### 2.1. Thẻ `<script>` (HTML thuần)

```html
<div id="glaux" style="width:200px"></div>
<script src="dist/glaux-mascot.js"></script>
<script>
  const glaux = GlauxMascot.create(document.getElementById('glaux'));
  glaux.setState('thinking');
</script>
```

Kích thước mascot theo **chiều rộng phần tử chứa**, chiều cao tự tính theo tỉ lệ.

### 2.2. ES module (Vite, Webpack, Next.js…)

Chép thư mục `glaux-mascot` vào dự án (ví dụ `src/vendor/glaux-mascot`), hoặc cài như gói cục bộ:

```bash
npm install ./glaux-mascot
```

```js
import GlauxMascot from 'glaux-mascot';          // hoặc '.../dist/glaux-mascot.mjs'
const glaux = GlauxMascot.create(el, { theme: 'dark' });
```

### 2.3. React

Nên **chép `integrations/react/Glaux.jsx` vào thư mục `src/` của dự án** (sửa lại đường dẫn import thư viện ở đầu file), vì nhiều công cụ build không biên dịch JSX nằm trong `node_modules`.

```jsx
import Glaux from './components/Glaux';

<Glaux state={agentState} size={56} theme="dark" />
<Glaux expression="success" size={40} animate={false} />      {/* bản tĩnh */}
<Glaux state="idle" size={140} say={{ text: 'Chào bạn!', ms: 2000 }} />
```

Với **Next.js**, component chỉ chạy ở trình duyệt nhờ `useEffect`, nên import bình thường được. Nếu muốn chắc chắn:

```jsx
const Glaux = dynamic(() => import('glaux-mascot/react'), { ssr: false });
```

### 2.4. Vue 3

Tương tự, chép `integrations/vue/Glaux.vue` vào `src/components/`.

```vue
<script setup>
import Glaux from './components/Glaux.vue';
</script>

<template>
  <Glaux :state="agentState" :size="56" theme="dark" @change="onChange" />
</template>
```

---

## 3. Tuỳ chọn khởi tạo

`GlauxMascot.create(element, options)`

| Tuỳ chọn | Kiểu | Mặc định | Ý nghĩa |
|---|---|---|---|
| `expression` | string | `'idle'` | Biểu cảm ban đầu |
| `follow` | boolean | `true` | Mặt quay và mắt nhìn theo con trỏ |
| `blink` | boolean | `true` | Chớp mắt ngẫu nhiên mỗi 2–4 giây |
| `animate` | boolean | `true` | `false` = vẽ một khung tĩnh, không chạy vòng lặp |
| `interactive` | boolean | `true` | Cho bấm vào (bóp nhẹ) và theo dõi con trỏ |
| `framing` | `'full'` \| `'face'` | `'full'` | Toàn thân, hoặc cắt cận mặt để làm avatar |
| `antenna` | boolean | `false` | Hiện ăng-ten phát sáng (tắt sẵn để giữ đúng hình mẫu) |
| `theme` | `'light'` \| `'dark'` | `'light'` | `'dark'` thay bóng đổ bằng quầng sáng xanh bạc |
| `label` | string | `'Glaux, linh vật cú của GlauxFlow'` | Nhãn cho trình đọc màn hình |
| `onPoke` | function | `null` | Gọi khi người dùng bấm vào mascot |
| `onChange` | function | `null` | Gọi mỗi khi đổi biểu cảm `(key, glaux)` |

---

## 4. API

| Phương thức | Mô tả |
|---|---|
| `setState(state)` | Nhận trạng thái ứng dụng, trạng thái agent hoặc tên biểu cảm (xem mục 6) |
| `setAgentState(state)` | Bí danh của `setState` |
| `setExpression(key)` | Đổi thẳng sang một biểu cảm. Có hiệu ứng chớp mắt khi chuyển |
| `play(action)` | Phát một chuyển động (xem mục 7). Có thể gọi nối nhau |
| `say(text, ms = 2600)` | Hiện bong bóng thoại. `say('')` để tắt |
| `set(name, value)` | Đổi `follow`, `blink`, `antenna`, `theme` khi đang chạy |
| `destroy()` | Dừng vòng lặp, gỡ sự kiện, xoá SVG. **Luôn gọi khi gỡ component** |

Thuộc tính tĩnh: `GlauxMascot.version`, `.expressions`, `.core` (16 biểu cảm chính), `.states`, `.agentStates`, `.actions`, `.easing`.

Các phương thức trả về chính đối tượng nên có thể viết nối:

```js
glaux.setExpression('star').play('hop').say('Tìm ra điểm nổi bật!');
```

---

## 5. 17 biểu cảm

Toàn bộ biểu cảm chỉ dùng **hình dạng mắt** trên mặt nạ (không lông mày, không miệng), đúng thiết kế gốc. Mỗi biểu cảm có tư thế đầu 3D riêng: cúi, ngẩng, quay ngang.

| Khoá | Tên | Hình dạng mắt | Dùng khi |
|---|---|---|---|
| `idle` | Chờ | Tròn đen, một điểm sáng | Sẵn sàng, chờ người dùng |
| `happy` | Vui vẻ | Trăng khuyết úp | Chào hỏi, phản hồi tích cực |
| `love` | Yêu thích | Trái tim | Người dùng khen, đánh giá tốt |
| `wow` | Ngạc nhiên | Tròn to, hai điểm sáng | Phát hiện kết quả bất ngờ |
| `sleepy` | Buồn ngủ | Trăng khuyết ngửa | Không hoạt động lâu |
| `think` | Suy nghĩ | Tròn, nhìn lên | Phân tích, lập kế hoạch |
| `error` | Lỗi | Chữ X | Tác vụ thất bại |
| `dizzy` | Choáng | Vòng xoáy | Quá tải, quá nhiều yêu cầu |
| `angry` | Bực bội | Tròn bị cắt xéo | Bị chặn, không có quyền |
| `wink` | Nháy mắt | Một tròn, một trăng khuyết | Mẹo nhanh, gợi ý |
| `star` | Ngôi sao | Ngôi sao vàng | Tìm ra điểm nổi bật, insight |
| `loading` | Đang tải | Vòng tải xoay | Chờ dữ liệu, xếp hàng |
| `success` | Hoàn thành | Trăng khuyết úp + dấu tích | Tác vụ đã xong |
| `cry` | Khóc | Tròn bị cắt xéo + dòng lệ | Xin lỗi, không làm được |
| `meh` | Chán | Nửa tròn | Độ tin cậy thấp, kết quả tạm |
| `focus` | Tập trung | Khe ngang | Gọi công cụ, đang xử lý |
| `warning` | Cảnh báo | Tròn to + tam giác cam | Chờ duyệt, vượt hạn mức |

16 biểu cảm đầu là bộ chính (`GlauxMascot.core`). `warning` được thêm cho nghiệp vụ duyệt của GlauxFlow.

---

## 6. Trạng thái: `setState()`

### 6.1. 5 trạng thái ứng dụng

| Trạng thái | Biểu cảm | Phản ứng |
|---|---|---|
| `idle` | `idle` | Đung đưa nhẹ, quay đầu chậm, mắt theo chuột |
| `thinking` | `think` | Bong bóng có chấm "đang tải" nảy lần lượt |
| `working` | `focus` | Mắt tập trung, bánh răng quay, đèn ăng-ten sáng nhanh (nếu bật) |
| `review` | `warning` | Tam giác cảnh báo, chờ người duyệt |
| `done` | `success` | Dấu tích xanh, kèm một cú nhảy vui |

### 6.2. Trạng thái agent của GlauxFlow

| Sự kiện agent | Biểu cảm | Ghi chú |
|---|---|---|
| `case_opened` | `think` | Mở hồ sơ quá hạn |
| `retrieval` | `loading` | Truy vấn Graph RAG, đối chiếu hợp đồng và chính sách |
| `rule_check` | `focus` | Rule Engine đang kiểm tra |
| `rule_block` | `wow` | Rule Engine chặn: "phát hiện điểm bất thường", **không** phải lỗi |
| `evidence_found` | `star` | Tìm thấy căn cứ (phụ lục gia hạn, tranh chấp…) |
| `approval_pending` | `warning` | Đề xuất chờ người duyệt |
| `limit_exceeded` | `warning` | Vượt hạn mức, chuyển cấp cao hơn |
| `payment_success` | `success` | MoMo trả về SUCCESS |
| `system_error` | `error` | Lỗi hệ thống thật (timeout, callback lỗi) |
| `insufficient_evidence` | `meh` | Chưa đủ căn cứ để đề xuất |

### 6.3. Trạng thái agent chung

`greeting` → happy · `positive_feedback` → love · `unexpected_result` → wow · `inactive` → sleepy · `planning` → think · `failed` → error · `overloaded` → dizzy · `forbidden` → angry · `tip` → wink · `insight` → star · `waiting` → loading · `done` → success · `apology` → cry · `low_confidence` → meh · `tool_call` → focus

Muốn thêm trạng thái riêng, chỉ cần gọi thẳng tên biểu cảm: `glaux.setState('star')`.

---

## 7. Chuyển động: `play()`

Mọi chuyển động dùng **easing và lò xo** (không có chuyển động tuyến tính) và chạy trong hệ 3D: yaw (quay ngang), pitch (cúi/ngẩng), roll (nghiêng). Thân tròn giữ nguyên khối và hướng sáng; mặt, cánh, chân trượt trên bề mặt thân theo góc quay.

| Hành động | Thời gian | Mô tả |
|---|---|---|
| `hop` (hoặc `jump`) | 0,9 giây | Nén lấy đà, bật lên giãn người, rơi, nén khi đáp, nảy lò xo |
| `spin` | 1,4 giây | Xoay 3D trọn vòng: mặt vòng ra sau thân rồi quay lại, cánh bị thân che khi ở phía sau |
| `squish` | 0,8 giây | Bóp và nảy lò xo (cũng là phản ứng khi bấm vào mascot) |
| `nod` | 0,9 giây | Gật đầu: mặt cúi xuống và co theo chiều dọc |
| `headshake` | 0,9 giây | Lắc đầu: mặt quay trái phải quanh thân |
| `dance` | 2,6 giây | Bước ngang theo nhịp, vặn người, giơ tay luân phiên, nảy nhẹ mỗi nhịp |
| `wave` | 2 giây | Giơ cánh phải vẫy chào |
| `shake` | 0,7 giây | Rung ngang (dùng khi lỗi) |
| `sleep` | lặp | Chuyển sang `sleepy`: thở chậm, gục đầu, Zzz bay lên |

Chuyển động nền luôn chạy: thở, đung đưa, quay đầu chậm khi chờ, chớp mắt ngẫu nhiên mỗi 2–4 giây (thỉnh thoảng chớp đôi), mắt và mặt nhìn theo con trỏ.

---

## 8. Nối với luồng AI Agent

`examples/agent-bridge.js` gom sự kiện agent và đổi trạng thái Glaux:

- Giữ mỗi trạng thái **tối thiểu 600ms** để mascot không nhấp nháy khi sự kiện đến dồn dập.
- Sau **5 phút** không có sự kiện, Glaux chuyển sang ngủ (`inactive`).
- Tuỳ chọn hiện câu thoại theo từng sự kiện.

```js
import GlauxMascot from 'glaux-mascot';
import { createGlauxBridge, GLAUXFLOW_MESSAGES } from 'glaux-mascot/agent-bridge';

const glaux = GlauxMascot.create(document.getElementById('agent-glaux'), { interactive: false });
const bridge = createGlauxBridge(glaux, { minHold: 600, messages: GLAUXFLOW_MESSAGES });

// Server-Sent Events: mỗi dòng là  data: {"state":"rule_check"}
const stop = bridge.listenSSE(`/api/cases/${caseId}/agent-events`);

// hoặc WebSocket
const off = bridge.listenWS(socket);

// hoặc đẩy tay
bridge.push('evidence_found');

// khi rời trang
stop(); bridge.dispose(); glaux.destroy();
```

Phía máy chủ chỉ cần phát thêm trường `state` trong sự kiện agent đang có, ví dụ:

```
event: message
data: {"state":"rule_block","caseId":"CN-2024-0187","reason":"Chưa có giao dịch SUCCESS"}
```

React:

```jsx
function AgentPanel({ caseId }) {
  const [state, setState] = useState('idle');
  const [line, setLine] = useState('Sẵn sàng');
  useEffect(() => {
    const es = new EventSource(`/api/cases/${caseId}/agent-events`);
    es.onmessage = (e) => { const d = JSON.parse(e.data); setState(d.state); setLine(d.message || ''); };
    return () => es.close();
  }, [caseId]);
  return (
    <div className="agent-panel">
      <Glaux state={state} size={56} interactive={false} />
      <p aria-live="polite">{line}</p>
    </div>
  );
}
```

---

## 9. Glaux trong giao diện GlauxFlow

Phần này mô tả Glaux **xuất hiện ở đâu** và **hoạt động thế nào** trong hệ thống. Bản chạy thật của bố cục bên dưới nằm ở `examples/agent-panel.html`.

### 9.1. Khác gì chatbot và AI của Notion

| Kiểu | AI nằm ở đâu | Ai bắt đầu | Người dùng đóng vai |
|---|---|---|---|
| Chatbot thông thường | Ô chat ở góc màn hình | Người dùng gõ câu hỏi | Người hỏi |
| Notion AI | Gọi ra ngay trong trang đang soạn, xong thì biến mất | Người dùng | Người soạn nội dung |
| **GlauxFlow** | **Bảng agent cố định trong màn hình hồ sơ** | **Agent tự chạy khi mở hồ sơ** | **Người duyệt** |

GlauxFlow là kiểu **"agent làm việc cạnh bạn"**, không phải "chatbot chờ bạn hỏi". Agent tự điều tra hồ sơ, còn Glaux là gương mặt cho biết agent đang làm gì. Nhân viên nhìn lướt là biết tiến độ, đọc nhật ký để kiểm tra căn cứ, rồi bấm duyệt. Điểm giống Notion là AI đặt ngay trong ngữ cảnh làm việc, không bắt người dùng sang một trang riêng.

### 9.2. Bố cục màn hình hồ sơ

```
┌ Hồ sơ quá hạn › CN-2024-0187 · Công ty TNHH An Phát ─────────────────────────┐
│ ┌ Thông tin hồ sơ ──────────────┐  ┌ Bảng agent ──────────────────────────────┐ │
│ │ Số tiền quá hạn               │  │ (Glaux)  Glaux                           │ │ ①
│ │ 128.400.000 đ                 │  │  56px    Đang đối chiếu hợp đồng…        │ │
│ │                               │  ├──────────────────────────────────────────┤ │
│ │ Hạn thanh toán   15/10/2026   │  │ ✓ Đọc hồ sơ và lời khai của khách        │ │ ②
│ │ Quá hạn          48 ngày      │  │ ✓ Graph RAG: HĐ-0931, chính sách v3.2    │ │
│ │ Hợp đồng         HĐ-0931      │  │ ! Rule Engine: chặn ghi nhận "đã trả 50%"│ │
│ │ Khách khai       Đã trả 50%   │  │ ★ Phụ lục gia hạn đến 30/11, đã ký       │ │
│ │                               │  ├──────────────────────────────────────────┤ │
│ │ Lịch sử giao dịch             │  │ Đề xuất chờ duyệt                        │ │ ③
│ │ Đợt 1           SUCCESS       │  │ Chưa phát hành yêu cầu thanh toán…       │ │
│ │ Đợt 2           PENDING       │  │ [ Duyệt ]  [ Xem căn cứ ]  [ Từ chối ]   │ │
│ │                               │  ├──────────────────────────────────────────┤ │
│ │                               │  │ [ Hỏi thêm Glaux về hồ sơ này        ]   │ │ ④
│ └───────────────────────────────┘  └──────────────────────────────────────────┘ │
└───────────────────────────────────────────────────────────────────────────────┘
```

Bảng agent có bốn phần, theo thứ tự quan trọng:

1. **Glaux và dòng trạng thái.** Glaux 56px (`interactive: false`) kèm một dòng chữ có `aria-live`. Mascot để nhìn lướt, **dòng chữ mới là thông tin chính**.
2. **Nhật ký các bước.** Mỗi bước agent làm là một dòng, kèm căn cứ bấm mở được (hợp đồng, phiên bản chính sách, mã giao dịch). Đây là phần tạo niềm tin, cùng tinh thần với Activity View của OpenAI Dots.
3. **Thẻ đề xuất chờ duyệt.** Chỉ hiện khi agent có đề xuất. Nút "Duyệt" là nút chính duy nhất trên màn hình.
4. **Ô hỏi thêm.** Phụ, dùng khi nhân viên muốn hỏi sâu. Câu trả lời hiện ngay dưới ô, không mở cửa sổ chat riêng.

**Kích thước:** bảng agent rộng khoảng 380–420px trên máy tính, nằm bên phải thông tin hồ sơ. Trên màn hình hẹp (dưới 900px), bảng agent xếp xuống dưới thông tin hồ sơ, Glaux thu còn 40px.

### 9.3. Kịch bản hoạt động theo thời gian

Khi nhân viên mở một hồ sơ quá hạn:

| Bước | Sự kiện agent | Glaux | Dòng trạng thái | Giao diện thay đổi |
|---|---|---|---|---|
| 1 | `case_opened` | `think` | Đang đọc hồ sơ… | Nhật ký trống, thẻ đề xuất ẩn |
| 2 | `retrieval` | `loading` | Đang đối chiếu hợp đồng và chính sách… | Thêm dòng nhật ký |
| 3 | `rule_check` | `focus` | Rule Engine đang kiểm tra… | Thêm dòng nhật ký |
| 4 | `rule_block` | `wow` | Rule Engine đã chặn một ghi nhận chưa đủ căn cứ | Dòng nhật ký màu cam, kèm lý do chặn |
| 5 | `evidence_found` | `star` | Tìm thấy căn cứ | Dòng nhật ký kèm liên kết tới tài liệu |
| 6 | `approval_pending` | `warning` | Đề xuất chờ bạn duyệt | Thẻ đề xuất hiện ra |

Sau khi nhân viên bấm "Duyệt", hộp thoại xác nhận mở ra (**không có Glaux trong hộp thoại**). Tiếp theo là một trong ba nhánh:

| Nhánh | Sự kiện agent | Glaux | Giao diện thay đổi |
|---|---|---|---|
| MoMo xác nhận thanh toán | `payment_success` | `success`, nhảy một cái | Hồ sơ chuyển sang "Đã xử lý", hiện toast tĩnh `success` |
| Vượt hạn mức người duyệt | `limit_exceeded` | `warning` | Nút "Duyệt" đổi thành "Chuyển cấp duyệt" |
| Lỗi hệ thống | `system_error` | `error`, rung nhẹ | Hiện nút "Thử lại", nhật ký ghi lỗi |

Trường hợp khác:
- Không đủ căn cứ để đề xuất: `insufficient_evidence` → `meh`, dòng trạng thái gợi ý bổ sung chứng từ.
- Không thao tác 5 phút: `inactive` → `sleepy`. Có sự kiện mới thì Glaux tự thức dậy.
- Mỗi trạng thái giữ tối thiểu 600ms (xem `agent-bridge.js`) để Glaux không nhấp nháy khi sự kiện đến dồn dập.

### 9.4. Glaux ở danh sách hồ sơ

Trong danh sách hồ sơ quá hạn, mỗi dòng có một **icon Glaux cận mặt, tĩnh, 20–24px** cho biết agent đã xử lý tới đâu. Nhân viên nhờ đó biết nên mở hồ sơ nào trước.

```
┌──────────────────────────────────────────────────────────────────────────┐
│ (!) CN-2024-0187  An Phát        128.400.000 đ   48 ngày   Chờ duyệt       │
│ (o) CN-2024-0192  Minh Long       56.000.000 đ   12 ngày   Rule Engine chặn │
│ (=) CN-2024-0201  Hưng Thịnh      74.900.000 đ    9 ngày   Đang điều tra   │
│ (✓) CN-2024-0175  Sao Việt        31.200.000 đ    —        Đã xử lý        │
│ (x) CN-2024-0168  Đông Á          12.500.000 đ   30 ngày   Lỗi, cần thử lại │
└──────────────────────────────────────────────────────────────────────────┘
```

| Trạng thái hồ sơ | Icon | Ghi chú |
|---|---|---|
| Chờ duyệt | `assets/svg/glaux-warning-face.svg` | Xếp lên đầu danh sách |
| Rule Engine chặn, cần xem | `glaux-wow-face.svg` | |
| Đang điều tra | `glaux-focus-face.svg` | |
| Đã xử lý | `glaux-success-face.svg` | |
| Lỗi | `glaux-error-face.svg` | |
| Chưa xử lý | không có icon | Tránh rối mắt |

Dùng **ảnh SVG tĩnh** (`<img src="assets/svg/glaux-warning-face.svg" width="22" alt="">`), không tạo mascot động trên từng dòng. Chữ trạng thái luôn đi kèm icon.

### 9.5. Vị trí và kích thước

| Vị trí | Kích thước | Cấu hình | Biểu cảm |
|---|---|---|---|
| Màn hình đăng nhập | 100–140px | `interactive`, `follow` | `idle`, `happy` khi đăng nhập thành công |
| Bảng agent trong màn hình hồ sơ | 48–64px | `interactive: false` | Theo sự kiện agent (mục 6.2, 9.3) |
| Danh sách hồ sơ | 20–24px | ảnh SVG tĩnh `-face` | Theo trạng thái hồ sơ (mục 9.4) |
| Trạng thái trống | 96–120px | `animate: true` | `happy` (không có hồ sơ quá hạn), `meh` (không có quyền) |
| Thông báo nhỏ (toast) | 32–40px | `animate: false` | `success`, `warning`, `error` |
| Avatar tin nhắn agent | 28–36px | `framing: 'face'`, `animate: false` | Theo nội dung tin nhắn |

### 9.6. Nguyên tắc

- **Không đặt Glaux** trong hộp thoại phê duyệt tiền và màn hình chi tiết giao dịch.
- Màn hình nghiệp vụ chỉ dùng bộ **trung tính**: `idle`, `think`, `loading`, `focus`, `wow`, `star`, `warning`, `success`, `error`, `meh`.
- `love`, `dance`, `cry`, `dizzy`, `angry` chỉ dùng cho onboarding hoặc khi người dùng đánh giá tốt.
- Mascot chỉ minh hoạ. **Luôn có dòng chữ trạng thái** đi kèm, vì người dùng không phải đoán ý nghĩa biểu cảm.
- Mỗi màn hình chỉ nên có **một** mascot động; các chỗ khác dùng bản tĩnh (`animate: false`) hoặc ảnh trong `assets/`.

### 9.7. Nền sáng và nền tối

- Nền sáng (`#F4F6F8`, `#FFFFFF`): `theme: 'light'`, bóng đổ tối dưới chân.
- Nền tối (`#111316`, `#1B1F25`) và giao diện kính: `theme: 'dark'`, quầng sáng xanh bạc thay cho bóng.

---

## 10. Hiệu năng và khả năng tiếp cận

**Hiệu năng**
- Vòng lặp vẽ **tự dừng** khi tab bị ẩn hoặc mascot nằm ngoài màn hình (`IntersectionObserver`).
- Một bộ theo dõi con trỏ **dùng chung** cho mọi mascot trên trang.
- Bản tĩnh (`animate: false`) chỉ vẽ một lần, không tốn CPU sau đó.
- Gọi `destroy()` khi gỡ component để tránh rò bộ nhớ. Component React/Vue đã tự làm việc này.

**Khả năng tiếp cận**
- SVG có `role="img"` và `aria-label` (đổi bằng tuỳ chọn `label`).
- Bong bóng thoại có `role="status"` và `aria-live="polite"`.
- Khi hệ điều hành bật **giảm chuyển động**, chuyển động nền (nhấp nhô, đung đưa, nhảy theo nhịp) được làm dịu. Động tác do người dùng hoặc hệ thống gọi bằng `play()` vẫn chạy.

---

## 11. Tài nguyên tĩnh (SVG, PNG)

`assets/` chứa ảnh xuất sẵn cho mọi biểu cảm, dùng cho favicon, email, slide, tài liệu, hoặc nơi không chạy được JavaScript:

- `assets/svg/glaux-<khoá>.svg`: toàn thân, rộng 512px, vector
- `assets/svg/glaux-<khoá>-face.svg`: cận mặt (avatar)
- `assets/png/glaux-<khoá>.png` và `-face.png`: nền trong suốt, rộng 512px

Ví dụ: `assets/svg/glaux-idle-face.svg` cho avatar agent, `assets/png/glaux-success.png` cho email thông báo.

---

## 12. Bảng màu

Bảng màu theo màu chủ đạo của GlauxFlow:

| Vai trò | Màu |
|---|---|
| Thân (sáng → tối) | `#F8F8F9` → `#EAEBED` → `#DDDEE1` → `#C5C8CE` |
| Mặt nạ | `#BED4EE` → `#9BB5D2` |
| Mắt | `#18212B` (than đậm) |
| Chân | `#BCD2EA` → `#9AB5D4` |
| Nền gợi ý | `#3A5877` (xanh đá), `#F4F6F8` (trắng bạc), `#111316` (đen than) |
| Màu trạng thái | xanh `#2E9E6B`, cam `#F2A23A`, đỏ `#D9534F`, vàng `#E8B44A` |

Muốn đổi màu: sửa các `grad(...)` trong hàm `_svg` và đối tượng `C` ở đầu `dist/glaux-mascot.js`, rồi chép lại phần thân thư viện sang `glaux-mascot.mjs`.

---

## 13. Kế hoạch tích hợp

**Trước demo cuộc thi MoMo**
- [ ] Chép `glaux-mascot/` vào dự án, import bản phù hợp (script / ESM / React / Vue)
- [ ] Gắn Glaux vào màn hình đăng nhập (`theme` theo nền)
- [ ] Dựng bảng agent theo mục 9.2 (Glaux 56px, dòng trạng thái `aria-live`, nhật ký bước, thẻ đề xuất)
- [ ] Phía máy chủ: thêm trường `state` vào sự kiện agent theo bảng 6.2
- [ ] Nối `agent-bridge.js` với SSE hoặc WebSocket đang có
- [ ] Diễn tập kịch bản: mở hồ sơ → `think` → `focus` (Rule Engine) → `star` (tìm thấy phụ lục gia hạn) → `warning` (chờ duyệt) → duyệt → `success`

**Sau cuộc thi**
- [ ] Trạng thái trống và toast dùng bản tĩnh
- [ ] Avatar `framing: 'face'` cho tin nhắn agent
- [ ] Icon trạng thái trên danh sách hồ sơ (mục 9.4)
- [ ] Kiểm thử Chrome, Edge, Safari, nền sáng/tối, bật giảm chuyển động
- [ ] Mở đóng hồ sơ liên tục khoảng 50 lần để chắc không rò bộ nhớ
- [ ] Chạy lại 6 test case TC-01 → TC-06, kiểm tra mascot đổi đúng trạng thái ở từng bước

---

## 14. Nhật ký thay đổi

**1.3.0**
- README: thêm mục 9 "Glaux trong giao diện GlauxFlow" (bố cục, kịch bản, danh sách hồ sơ) và `examples/agent-panel.html`
- Thêm biểu cảm `warning` và trạng thái ứng dụng `review`
- Thêm các trạng thái agent của GlauxFlow (`rule_block`, `evidence_found`, `approval_pending`…)
- Thêm tuỳ chọn `theme: 'dark'` (quầng sáng thay bóng đổ)
- Tự dừng vẽ khi ẩn tab hoặc ngoài màn hình; bộ theo dõi con trỏ dùng chung
- Thêm bản ES module, khai báo TypeScript, component React và Vue, cầu nối sự kiện agent

**1.2.x**
- Hình dáng đo từ ảnh mẫu; biểu cảm chỉ bằng hình dạng mắt (bỏ lông mày, miệng)
- Hệ 3D yaw/pitch/roll cho xoay, gật, lắc đầu, nhảy múa, ánh nhìn
- Chuyển động lò xo có easing; ăng-ten phát sáng (tuỳ chọn)
