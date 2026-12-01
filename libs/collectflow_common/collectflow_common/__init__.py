"""collectflow_common — thư viện HẠ TẦNG dùng chung của các service (docs/08, docs/09 M0).

Luật: chỉ chứa hạ tầng (xác thực, HTTP giữa service, lỗi, outbox/inbox, sự kiện, id). KHÔNG chứa nghiệp vụ và KHÔNG chứa
Rule Engine — Rule Engine chỉ nằm ở ledger-service (B3, docs/08 §1).
"""
__version__ = "0.1.0"
