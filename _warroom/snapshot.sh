#!/usr/bin/env bash
# snapshot.sh — chụp "dấu vân tay" trạng thái hệ thống. CHỈ ĐỌC.
# Dùng khi giao việc cho phiên khác hoặc trước một thao tác lớn, để PHÁT HIỆN thay đổi ngoài dự kiến:
#   bash _warroom/snapshot.sh > /tmp/truoc.txt ; …việc… ; bash _warroom/snapshot.sh > /tmp/sau.txt ; diff /tmp/truoc.txt /tmp/sau.txt
# Dòng đổi KHÔNG tự động là lỗi — là câu hỏi phải trả lời.
# Khi core_db có bảng thật: thêm đếm dòng các bảng chính (invoices, payments, proposals, approvals, payment_requests, audit_logs)
# bằng một user CHỈ ĐỌC, không dùng superuser.
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
export MSYS_NO_PATHCONV=1

echo "## git"
git rev-parse --short HEAD 2>/dev/null || echo "(chưa có commit)"
git status --short | sort

echo "## container (tên | khởi động lúc) — restart thì dòng này đổi"
if docker info >/dev/null 2>&1; then
  ids=$(docker ps -q --filter 'label=com.docker.compose.project=collectflow')
  [ -n "$ids" ] && docker inspect -f '{{.Name}} | {{.State.StartedAt}}' $ids | sed 's#^/##' | sort || echo "(không có)"
else echo "(Docker chưa chạy)"; fi
