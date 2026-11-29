from app.models.entities import *  # noqa: F401,F403
from app.models.entities import uid, utcnow  # noqa: F401

# Graph RAG §8.3: mọi Session ghi graph_outbox trong cùng giao dịch (đăng ký một lần, không I/O)
from app.graph import outbox as _graph_outbox  # noqa: E402

_graph_outbox.register()
