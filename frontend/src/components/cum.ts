// Ngắt dòng theo CỤM NGHĨA cho tiếng Việt.
// Tiếng Việt cách nhau theo âm tiết, nên trình duyệt coi mọi dấu cách là chỗ được xuống dòng ⇒ dễ tách
// "không | khó", "căn | cứ" sang hai dòng và đọc dòng trên ra nghĩa khác (lần 30, phiên UI).
// cum("Thu hồi công nợ|không khó") : trong một cụm, dấu cách thành dấu cách KHÔNG ngắt (U+00A0);
// chỉ được xuống dòng ở chỗ đánh dấu "|". Giữ mỗi cụm ≤ ~16 ký tự để màn 360px không tràn ngang.
const NBSP = " "
export function cum(s: string): string {
  return s.split("|").map((p) => p.trim().replace(/ +/g, NBSP)).join(" ")
}
