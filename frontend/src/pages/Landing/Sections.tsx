// Các section trang chủ. Người đọc: đội tài chính – kế toán / thu hồi công nợ ở doanh nghiệp B2B, fintech.
// Nói bằng ngôn ngữ nghiệp vụ (kết quả, rủi ro, trách nhiệm), không bằng tên kỹ thuật.
// Chỉ mô tả thứ hệ thống ĐANG làm được; số liệu lấy từ số đo nội bộ (_warroom M11, M23).
import { useRef, useState, type CSSProperties, type ReactNode } from "react"
import { Link } from "react-router-dom"
import { GlauxStill } from "@/components/Glaux"
import Logo from "@/components/Logo"
import { scrollToId, useCountUp, useScrollProgress, spotlight } from "./motion"
import { cum } from "@/components/cum"

/* ---------- nỗi đau: đội thu hồi đang mất gì ---------- */
const PAINS = [
  { k: "01", t: cum("Lục hợp đồng,|phụ lục|cho từng cuộc gọi"), d: "Trước mỗi lần nhắc nợ, nhân viên phải mở hợp đồng, phụ lục gia hạn, email cũ và chính sách đang áp dụng. Hồ sơ càng nhiều, việc càng chậm." },
  { k: "02", t: cum("Đòi nhầm|khoản khách đã trả"), d: "Khách báo đã chuyển khoản nhưng kế toán chưa đối soát. Nhắc nợ sai một lần là mất uy tín, và có khi mất luôn khách hàng." },
  { k: "03", t: cum("Duyệt qua tin nhắn,|không để lại vết"), d: "Giãn nợ, giảm phí, chuyển cấp duyệt qua chat. Khi kiểm toán hỏi ai duyệt, theo chính sách nào, không ai trả lời được." },
]
export function Pains() {
  return (
    <section className="sec" id="why">
      <div className="lp-wrap">
        <div className="eyebrow rv">Vấn đề</div>
        <h2 className="h2 rv" style={{ maxWidth: "22ch" }}><span className="grad-x">{cum("Thu hồi công nợ|không khó|vì thiếu người.")}<br />{cum("Khó vì|thiếu căn cứ.")}</span></h2>
        <div className="pains">
          {PAINS.map((p) => (
            <article key={p.k} className="pain spot rv" onPointerMove={spotlight}>
              <span className="pain-k">{p.k}</span>
              <h3>{p.t}</h3>
              <p>{p.d}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ---------- tính năng: section ghim, màn hình sản phẩm đổi theo cuộn ----------
   Motion: phần tử .sq/.sq-type/.sq-pop diễn lần lượt theo --i mỗi khi màn hình được .show (CSS ở landing-v2.css). */
const d = (i: number) => ({ "--i": i }) as CSSProperties
function ScreenPriority() {
  const rows = [
    { c: "HS-0187", n: "Công ty TNHH An Phát", a: "128.400.000", d: 48, p: "Cao", t: "Chờ duyệt", tone: "warn" },
    { c: "HS-0201", n: "TNHH Hưng Thịnh", a: "74.900.000", d: 29, p: "Cao", t: "Cần gọi", tone: "blue" },
    { c: "HS-0192", n: "CP Minh Long", a: "56.000.000", d: 12, p: "Vừa", t: "Chờ đối soát", tone: "" },
    { c: "HS-0175", n: "CP Sao Việt", a: "31.200.000", d: 7, p: "Thấp", t: "Đã gia hạn", tone: "ok" },
  ]
  return (
    <div className="scr">
      <div className="scr-h"><b>Hồ sơ quá hạn hôm nay</b><span className="tag sq-pop" style={d(5)}>Chờ duyệt lên đầu</span></div>
      {rows.map((r, i) => (
        <div className={`scr-row sq${i === 0 ? " hot" : ""}`} key={r.c} style={d(i)}>
          <span className={`prio prio-${r.p === "Cao" ? "hi" : r.p === "Vừa" ? "md" : "lo"}`}>{r.p}</span>
          <span><b>{r.n}</b><small>{r.c} · quá hạn {r.d} ngày</small></span>
          <span className="amt">{r.a} đ</span>
          <span className={`tag ${r.tone}`}>{r.t}</span>
        </div>
      ))}
    </div>
  )
}
function ScreenInvestigate() {
  return (
    <div className="scr">
      <div className="scr-h"><span className="who"><GlauxStill expression="success" size={24} /><b>Glaux tóm tắt hồ sơ HS-0187</b></span><span className="tag ok sq-pop" style={d(8)}>Có căn cứ</span></div>
      <div className="facts">
        <div className="sq" style={d(0)}><small>Còn phải thu</small><b>64.200.000 đ</b></div>
        <div className="sq" style={d(1)}><small>Đã thu (đã đối soát)</small><b>64.200.000 đ</b></div>
        <div className="sq" style={d(2)}><small>Khách báo đã trả thêm</small><b className="dim">chưa thấy tiền về</b></div>
      </div>
      <ul className="steps">
        <li className="sq-type" style={d(3)}><i className="i-star">★</i>Phụ lục PL-02 gia hạn thanh toán đến 30/11, đã ký hai bên</li>
        <li className="sq-type" style={d(4)}><i className="i-ok">✓</i>Đúng chính sách thu hồi phiên bản 3.2 đang hiệu lực</li>
        <li className="sq-type" style={d(5)}><i className="i-warn">!</i>Khoản khách báo đã chuyển: chờ đối soát, không tính là đã thu</li>
      </ul>
      <div className="rec sq" style={d(6.5)}><small>Đề xuất</small><span className="sq-type" style={d(7)}>Tạm dừng nhắc nợ, chờ đối soát giao dịch. Chưa gửi yêu cầu thanh toán.</span></div>
    </div>
  )
}
function ScreenApprove() {
  return (
    <div className="scr">
      <div className="scr-h"><b>Đề xuất chờ duyệt · HS-0213</b><span className="tag warn sq-pop" style={d(3)}>Vượt hạn mức</span></div>
      <div className="facts two">
        <div className="sq" style={d(0)}><small>Đề xuất</small><b>Thu phần còn lại</b></div>
        <div className="sq" style={d(0.5)}><small>Giá trị</small><b>156.000.000 đ</b></div>
        <div className="sq" style={d(1)}><small>Hạn mức của bạn</small><b>100.000.000 đ</b></div>
        <div className="sq" style={d(1.5)}><small>Cần duyệt bởi</small><b>Hạn mức ≥ 156 tr</b></div>
      </div>
      <div className="acts sq" style={d(2)}><span className="pri">Xem căn cứ</span><span className="off sq-deny" style={d(3)}>Duyệt · vượt hạn mức</span></div>
      <div className="trail">
        <small className="sq" style={d(4)}>Nhật ký</small>
        <div className="sq" style={d(4.5)}><i />09:12 · Glaux tạo đề xuất kèm 3 căn cứ</div>
        <div className="sq" style={d(5.5)}><i />09:20 · Lan (hạn mức 100 tr): không đủ thẩm quyền duyệt</div>
        <div className="sq" style={d(6.5)}><i />10:05 · Người duyệt bấm duyệt, quy tắc được kiểm lại lúc bấm</div>
      </div>
    </div>
  )
}
function ScreenPay() {
  return (
    <div className="scr">
      <div className="scr-h"><b>Yêu cầu thanh toán · HS-0187</b><span className="tag ok sq-pop" style={d(6)}>Đã thu</span></div>
      <div className="pay-amt sq" style={d(0)}><small>Số tiền</small><b>64.200.000 đ</b><span className="tag">MoMo · giả lập</span></div>
      <ol className="timeline">
        <li className="done sq-step" style={d(1)}><b>Đã duyệt</b><small>Người duyệt · trong hạn mức</small></li>
        <li className="done sq-step" style={d(2.2)}><b>Đã gửi yêu cầu thanh toán</b><small>Mỗi khoản nợ chỉ một yêu cầu đang mở</small></li>
        <li className="done sq-step" style={d(3.4)}><b>Giao dịch được xác nhận thành công</b><small>Thông báo lặp lại không bị cộng hai lần</small></li>
        <li className="done sq-step" style={d(4.6)}><b>Số dư cập nhật: 0 đ</b><small>Hồ sơ chuyển sang đã xử lý</small></li>
      </ol>
    </div>
  )
}

const FEATURES: { t: string; d: string; pts: string[]; screen: ReactNode }[] = [
  { t: cum("Biết ngay|hồ sơ nào|cần xử lý trước"), d: "Mỗi hồ sơ hiện rõ số tiền, số ngày quá hạn, tình trạng và cách xử lý được khuyến nghị. Việc nào chờ bạn duyệt luôn nằm trên cùng.",
    pts: ["Nạp hoá đơn, khách hàng, giao dịch từ CSV", "Mở hồ sơ thu hồi cho hoá đơn quá hạn chỉ một thao tác"], screen: <ScreenPriority /> },
  { t: cum("Tóm tắt hồ sơ,|kèm căn cứ"), d: "Glaux, trợ lý AI của GlauxFlow, đọc hợp đồng, phụ lục, phản hồi của khách và chính sách đang áp dụng, rồi nói rõ nên làm gì và vì sao.",
    pts: ["Mỗi kết luận dẫn tới điều khoản cụ thể", "Thiếu căn cứ thì nói “chưa đủ bằng chứng”"], screen: <ScreenInvestigate /> },
  { t: cum("Duyệt theo hạn mức,|có vết kiểm toán"), d: "Mỗi người duyệt có hạn mức riêng. Đề xuất vượt hạn mức sẽ bị chặn cho tới khi người có thẩm quyền cao hơn duyệt, và mọi quyết định đều được lưu lại.",
    pts: ["Ghi người duyệt, thời điểm, chính sách áp dụng", "Kiểm tra lại quy tắc ngay lúc bấm duyệt"], screen: <ScreenApprove /> },
  { t: cum("Thu tiền qua MoMo,|số dư tự cập nhật"), d: "Sau khi duyệt, hệ thống gửi yêu cầu thanh toán qua MoMo. Số dư chỉ giảm khi giao dịch được xác nhận thành công. Cổng MoMo trong hệ thống là giả lập.",
    pts: ["Không gửi trùng yêu cầu cho cùng khoản nợ", "Thông báo thanh toán lặp không cộng tiền hai lần"], screen: <ScreenPay /> },
]
export function Features() {
  const ref = useRef<HTMLElement>(null)
  const [k, setK] = useState(0)
  useScrollProgress(ref, (p) => setK(Math.min(FEATURES.length - 1, Math.floor(p * FEATURES.length * 0.999))))
  return (
    <section className="how" id="features" ref={ref} style={{ height: `${FEATURES.length * 85 + 25}vh` }}>
      <div className="how-pin">
        <div className="lp-wrap how-grid">
          <div>
            <div className="eyebrow">Tính năng</div>
            <h2 className="h2">{cum("Từ hoá đơn|quá hạn")}<br /><span className="hl">{cum("tới tiền về|tài khoản.")}</span></h2>
            <ol className="how-list">
              <span className="bar" style={{ height: `calc(${(k / (FEATURES.length - 1)) * 100}% - 16px)` }} />
              {FEATURES.map((f, i) => (
                <li key={f.t} className={`${i <= k ? "on" : ""} ${i === k ? "cur" : ""}`}>
                  <span className="n">{i + 1}</span>
                  <div>
                    <h3>{f.t}</h3>
                    <p>{f.d}</p>
                    {i === k && <ul className="pts">{f.pts.map((x) => <li key={x}>{x}</li>)}</ul>}
                  </div>
                </li>
              ))}
            </ol>
          </div>
          <div className="screens" aria-live="polite">
            {FEATURES.map((f, i) => (
              <div key={f.t} className={`screen ${i === k ? "show" : i < k ? "past" : ""}`} aria-hidden={i !== k}>{f.screen}</div>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}

/* ---------- dành cho ai ---------- */
const ROLES = [
  { t: cum("Nhân viên"), d: "Xử lý các hồ sơ được giao: mở ra là có tóm tắt kèm căn cứ và việc nên làm. Được cấp hạn mức thì duyệt luôn đề xuất trong phạm vi đó.",
    pts: ["Hồ sơ được giao cho mình", "Tóm tắt kèm căn cứ", "Ghi phản hồi của khách", "Duyệt trong hạn mức được cấp"] },
  { t: cum("Quản trị"), d: "Nắm toàn bộ dư nợ, phân công hồ sơ và cấp hạn mức cho từng người. Khoản vượt hạn mức phải qua quản trị; mọi quyết định đều truy được khi kiểm toán.",
    pts: ["Tổng quan dư nợ toàn công ty", "Phân công hồ sơ, hạn mức duyệt và hạn mức AI", "Duyệt khoản vượt hạn mức", "Nhật ký kiểm toán"] },
]
export function Roles() {
  return (
    <section className="sec" id="roles">
      <div className="lp-wrap">
        <div className="eyebrow rv">Dành cho ai</div>
        <h2 className="h2 rv"><span className="grad-x">{cum("Một quy trình|cho cả|phòng tài chính.")}</span></h2>
        <div className="roles">
          {ROLES.map((r) => (
            <article key={r.t} className="role spot rv" onPointerMove={spotlight}>
              <h3>{r.t}</h3>
              <p>{r.d}</p>
              <ul>{r.pts.map((x, i) => <li key={x} style={{ "--i": i } as CSSProperties}>{x}</li>)}</ul>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ---------- cam kết an toàn: bento 3 + 2, ngôn ngữ nghiệp vụ ---------- */
export function Guarantees() {
  return (
    <section className="sec" id="guard">
      <div className="lp-wrap">
        <div className="eyebrow rv">An toàn tiền</div>
        <h2 className="h2 rv"><span className="grad-x">{cum("AI hỗ trợ|quyết định.")}<br />{cum("Tiền vẫn do|con người quyết.")}</span></h2>
        <p className="lead rv">Các nguyên tắc dưới đây được hệ thống kiểm tra ở từng bước, không phụ thuộc vào việc AI “nhớ lời dặn”.</p>
        <div className="bento">
          <article className="cc rv">
            <div className="viz">
              <div className="mini">
                <div className="mini-row"><span>Đọc hồ sơ, hợp đồng</span><span className="lock yes">✓</span></div>
                <div className="mini-row"><span>Đề xuất phương án</span><span className="lock yes">✓</span></div>
                <div className="mini-row"><span>Sửa số dư</span><span className="lock no">✕</span></div>
                <div className="mini-row"><span>Tự gửi yêu cầu thanh toán</span><span className="lock no">✕</span></div>
              </div>
            </div>
            <div className="txt"><h3>{cum("AI không bao giờ|chạm vào tiền")}</h3><p>Trợ lý chỉ đọc và đề xuất. Gửi yêu cầu thanh toán luôn cần người có thẩm quyền duyệt.</p></div>
          </article>
          <article className="cc rv">
            <div className="viz">
              <div className="mini">
                <div className="mini-row"><span>Phải thu</span><b>128.400.000</b></div>
                <div className="mini-row"><span>Đã thu, đã đối soát</span><b>−64.200.000</b></div>
                <div className="mini-row strike"><span>Khách báo đã chuyển</span><b>−64.200.000</b></div>
                <div className="mini-row total"><span>Còn phải thu</span><b>64.200.000 đ</b></div>
              </div>
            </div>
            <div className="txt"><h3>{cum("Không đòi nhầm,|không ghi nhận khống")}</h3><p>Số dư chỉ tính tiền đã về và đã đối soát. Lời khách báo “đã trả” chỉ là căn cứ để kiểm tra, không phải tiền.</p></div>
          </article>
          <article className="cc rv">
            <div className="viz">
              <div className="blockcard">
                <header><span>Kiểm tra lại lúc duyệt</span><em>DỪNG</em></header>
                <p>Khách vừa thanh toán một phần sau khi đề xuất được tạo ⇒ đề xuất cũ không còn đúng, cần làm lại.</p>
              </div>
            </div>
            <div className="txt"><h3>{cum("Quy tắc|được kiểm lại|đúng lúc")}</h3><p>Dữ liệu có thể đổi từ lúc đề xuất tới lúc duyệt. Hệ thống kiểm tra lại quy tắc ngay khi bạn bấm duyệt.</p></div>
          </article>
          <article className="cc wide rv">
            <div className="viz">
              <div className="cite">
                <p>“Bên B được gia hạn thời hạn thanh toán đến hết ngày 30/11 theo đề nghị ngày 02/11…”</p>
                <div><span className="tag ok">Phụ lục PL-02 · §3</span><span className="tag">Hợp đồng HĐ-0931</span><span className="tag">Chính sách v3.2</span></div>
              </div>
            </div>
            <div className="txt"><h3>{cum("Đúng hợp đồng,|đúng phiên bản|chính sách")}</h3><p>Mỗi kết luận trích đúng điều khoản và phiên bản chính sách đang hiệu lực. Tài liệu khách gửi được xem là chưa kiểm chứng và không thể ra lệnh cho trợ lý.</p></div>
          </article>
          <article className="cc wide rv">
            <div className="viz">
              <div className="appr">
                <div className="row"><span>Ai duyệt</span><b>Người có hạn mức phù hợp</b></div>
                <div className="row"><span>Theo chính sách</span><b>Thu hồi v3.2</b></div>
                <div className="row"><span>Trạng thái</span><b>Chờ duyệt ⇒ Đã duyệt</b></div>
                <div className="log">Mỗi phê duyệt lưu người duyệt, thời điểm, chính sách áp dụng, trạng thái trước/sau và căn cứ.</div>
              </div>
            </div>
            <div className="txt"><h3>{cum("Sẵn sàng|cho kiểm toán")}</h3><p>Không còn “ai đồng ý giãn nợ cho khách này?”. Mọi quyết định đều truy được tới người, thời điểm và lý do.</p></div>
          </article>
        </div>
      </div>
    </section>
  )
}

/* ---------- số đo (nguồn: _warroom M11, M23; docs/05 §4) ---------- */
// Số đo nội bộ mới nhất (M34, 02/12 — _warroom/evidence/measurements.md), đổi sang %; mỗi thẻ ghi rõ mẫu số.
function Stat({ to, suffix = "", label, base }: { to: number; suffix?: string; label: string; base?: string }) {
  const { ref, v } = useCountUp(to)
  return <div className="stat rv"><b><span ref={ref}>{v}</span>{suffix}</b><span>{label}</span>{base && <small className="stat-base">{base}</small>}</div>
}
export function Stats() {
  return (
    <section className="sec">
      <div className="lp-wrap">
        <div className="eyebrow rv">Kết quả thử nghiệm</div>
        <h2 className="h2 rv"><span className="grad-x">{cum("Đo trên|tình huống thật|của nghề.")}</span></h2>
        <div className="stats">
          <Stat to={94} suffix="%" label="tình huống thu hồi được trợ lý đề xuất đúng hướng xử lý" base="17/18 tình huống" />
          <Stat to={100} suffix="%" label="phản hồi tự do của khách được hiểu đúng ý định" base="10/10 phản hồi" />
          <Stat to={0} label="lần đề xuất thu tiền khi lẽ ra phải dừng" base="trên 28 tình huống của hai bộ trên" />
          <Stat to={95} suffix="%" label="lần tìm đúng điều khoản ngay kết quả đầu tiên" base="19/20 · tìm theo từ khoá: 70%" />
        </div>
        <p className="stat-note rv">Số đo nội bộ trên dữ liệu giả lập (khách đã trả một phần, phụ lục gia hạn, tranh chấp, khách báo đã chuyển khoản…), chưa phải số liệu vận hành thực tế.</p>
      </div>
    </section>
  )
}

/* ---------- hỏi đáp ---------- */
const FAQ = [
  { q: cum("Trợ lý AI|có tự nhắc nợ|hay tự thu tiền không?"), a: "Không. Trợ lý chỉ đọc hồ sơ và đề xuất. Yêu cầu thanh toán chỉ được gửi sau khi người có thẩm quyền duyệt, và hệ thống kiểm tra lại quy tắc ngay lúc duyệt." },
  { q: cum("Khách báo|đã chuyển khoản|thì sao?"), a: "Khoản đó được đánh dấu chờ đối soát và không được tính là đã thu. Trợ lý đề xuất tạm dừng nhắc nợ cho tới khi giao dịch được xác nhận." },
  { q: cum("Dữ liệu của chúng tôi|vào hệ thống|bằng cách nào?"), a: "Hiện tại nạp từ tệp CSV (khách hàng, hợp đồng, hoá đơn, giao dịch) và tải lên tài liệu hợp đồng, phụ lục. Hoá đơn quá hạn có thể mở thành hồ sơ thu hồi ngay." },
  { q: cum("Ai được xem|hồ sơ nào?"), a: "Nhân viên chỉ thấy hồ sơ được giao. Trợ lý AI cũng làm việc với đúng quyền của người đang dùng, không thấy hồ sơ ngoài phạm vi." },
  { q: cum("Hệ thống|dùng dữ liệu thật không?"), a: "Không. Dữ liệu trong hệ thống chỉ là dữ liệu giả lập. Hệ thống không đưa dữ liệu tài chính thật vào mô hình AI của bên thứ ba." },
]
const hoverable = () => window.matchMedia("(hover: hover) and (pointer: fine)").matches
export function Faq() {
  const [open, setOpen] = useState(0)
  return (
    <section className="sec" id="faq">
      <div className="lp-wrap faq">
        <div>
          <div className="eyebrow rv">Hỏi đáp</div>
          <h2 className="h2 rv"><span className="grad-x">{cum("Câu hỏi|thường gặp")}</span></h2>
        </div>
        <div className="rv">
          {FAQ.map((f, i) => (
            // chuột: rê vào là mở (giữ mở tới khi rê sang câu khác); cảm ứng/bàn phím: bấm để mở/đóng như cũ
            <div key={f.q} className={`q ${open === i ? "open" : ""}`} onPointerEnter={(e) => { if (e.pointerType === "mouse") setOpen(i) }}>
              <button type="button" aria-expanded={open === i} onClick={(e) => setOpen(e.detail > 0 && hoverable() ? i : open === i ? -1 : i)}>{f.q}<i aria-hidden="true">+</i></button>
              <div className="a"><div><p>{f.a}</p></div></div>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ---------- CTA ---------- */
export function Cta() {
  return (
    <section className="cta">
      <div className="lp-wrap">
        <h2 className="h2 rv"><span className="grad">{cum("Thu đúng|khoản cần thu.")}</span><br /><span className="grad">{cum("Giữ được|khách hàng.")}</span></h2>
        <p className="rv">Theo một hồ sơ quá hạn đi trọn vòng: tóm tắt có căn cứ, duyệt theo hạn mức, rồi tiền về tài khoản.</p>
        <div className="cta-acts rv">
          <Link to="/login" className="btn-pill btn-light cta-go">Trải nghiệm ngay<i aria-hidden="true">↗</i></Link>
        </div>
      </div>
    </section>
  )
}

/* ---------- footer (Hebbia: cột liên kết + chữ thương hiệu lớn; chữ sáng theo chuột như Foresee) ---------- */
const WORD = "GlauxFlow"
export function Footer() {
  const [on, setOn] = useState(-1)
  return (
    <footer className="foot">
      <div className="lp-wrap">
        <div className="foot-cols">
          <div className="about">
            {/* logo chân trang: trang khác ⇒ về trang chủ; đang ở trang chủ ⇒ cuộn lên đầu */}
            <Link to="/" aria-label="GlauxFlow, về trang chủ" className="inline-block"
              onClick={(e) => { if (window.location.pathname === "/") { e.preventDefault(); scrollToId("top") } }}>
              <Logo tone="auto" height={30} />
            </Link>
            <p>Thu hồi công nợ B2B có căn cứ. Trợ lý AI đề xuất, con người duyệt, tiền chỉ đổi khi đã xác nhận.</p>
            <a className="foot-mail" href="mailto:glauxflow@gmail.com">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2.5" /><path d="M3.5 7l8.5 6 8.5-6" /></svg>
              glauxflow@gmail.com
            </a>
          </div>
          <div>
            <h4>Sản phẩm</h4>
            <ul>
              <li><button onClick={() => scrollToId("features")}>Tính năng</button></li>
              <li><button onClick={() => scrollToId("roles")}>Dành cho ai</button></li>
              <li><button onClick={() => scrollToId("guard")}>An toàn tiền</button></li>
            </ul>
          </div>
          {/* xếp theo mục đích: tìm hiểu ↔ hành động. Câu "dữ liệu giả lập" chỉ nằm ở dải dưới cùng (không lặp thành cột). */}
          <div>
            <h4>Tìm hiểu</h4>
            <ul>
              <li><Link to="/about">Về GlauxFlow</Link></li>
              <li><button onClick={() => scrollToId("faq")}>Hỏi đáp</button></li>
            </ul>
          </div>
          <div>
            <h4>Bắt đầu</h4>
            <ul>
              <li><Link to="/login">Trải nghiệm ngay</Link></li>
              <li><Link to="/verify">Xác minh yêu cầu thanh toán</Link></li>
            </ul>
          </div>
        </div>
        <div className="wordmark" aria-hidden="true" onMouseLeave={() => setOn(-1)}>
          {[...WORD].map((c, i) => (
            <span key={i} data-l={c} onMouseEnter={() => setOn(i)} className={`lt ${on === i ? "on" : on >= 0 && Math.abs(on - i) === 1 ? "near" : ""}`}>{c}</span>
          ))}
        </div>
        <div className="foot-bottom">
          <span>© 2026 GlauxFlow</span>
          <span>Dữ liệu trong hệ thống chỉ là giả lập</span>
        </div>
      </div>
    </footer>
  )
}
