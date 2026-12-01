"""
store.py (kg-rag-service, D15) — CHUYỂN NGUYÊN từ monolith app/graph/store.py; thêm `find_by_prop` (tra id theo mã để
nối cạnh tham chiếu bằng MÃ giữa các service).

Kho đồ thị cho Graph RAG (docs/07 §8.3–8.4, D11–D13). Neo4j là BẢN CHIẾU từ dữ liệu của các service.

Interface tối thiểu (thao tác cơ bản, không nghiệp vụ). Mọi thuật toán (duyệt hàng xóm, lọc phạm vi, đối soát) viết MỘT lần
ở `kgrag_service/graph.py` trên các thao tác này ⇒ bản trong bộ nhớ (pytest) và bản Neo4j không thể lệch thuật toán
(bài học NexisHire: thứ gì có hai hiện thực thì sẽ lệch nhau âm thầm).

- Nút khoá theo (label, id). `upsert_nodes` ghi đè thuộc tính (SET n = props + id).
- Cạnh khoá theo (from, rel, to). Mỗi cạnh mang `src` = thực thể có phép chiếu sinh ra nó; `replace_edges_from_src`
  thay TOÀN BỘ cạnh của một `src` (mẫu `_prune_stale` của NexisHire graph_writer: ghi lại thì gỡ cạnh cũ không còn đúng).
- Ghi lô bằng UNWIND + MERGE (mẫu `_run_rows` của graph_writer) ⇒ idempotent: chạy 2 lần = 1 lần.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Protocol

NodeKey = tuple[str, str]          # (label, id)


class GraphStore(Protocol):
    def ensure_schema(self, labels: Iterable[str], vector_dim: int | None) -> None: ...
    def upsert_nodes(self, label: str, rows: list[dict]) -> None: ...
    def delete_node(self, label: str, node_id: str) -> None: ...
    def replace_edges_from_src(self, src: str, edges: list[dict]) -> None: ...
    def add_edges(self, src: str, edges: list[dict]) -> None: ...
    def neighbors(self, keys: list[NodeKey]) -> list[dict]: ...
    def get_nodes(self, keys: list[NodeKey]) -> list[dict]: ...
    def counts(self) -> dict[str, dict[str, int]]: ...
    def clear(self) -> None: ...
    def vector_search(self, vec: list[float], top_n: int) -> list[tuple[dict, float]]: ...
    def find_by_prop(self, label: str, prop: str, value: str) -> list[str]: ...


def _edge_key(e: dict) -> tuple:
    return (e["from_label"], e["from_id"], e["rel"], e["to_label"], e["to_id"])


class InMemoryGraphStore:
    """Bản trong bộ nhớ cho pytest — cùng ngữ nghĩa với Neo4jGraphStore."""

    def __init__(self) -> None:
        self.nodes: dict[NodeKey, dict] = {}
        self.edges: dict[tuple, dict] = {}
        self.schema_calls = 0

    def ensure_schema(self, labels, vector_dim) -> None:
        self.schema_calls += 1

    def upsert_nodes(self, label: str, rows: list[dict]) -> None:
        for r in rows:
            self.nodes[(label, r["id"])] = dict(r)

    def find_by_prop(self, label: str, prop: str, value: str) -> list[str]:
        return sorted(nid for (lb, nid), n in self.nodes.items() if lb == label and n.get(prop) == value)

    def delete_node(self, label: str, node_id: str) -> None:
        self.nodes.pop((label, node_id), None)
        for k in [k for k in self.edges if (k[0], k[1]) == (label, node_id) or (k[3], k[4]) == (label, node_id)]:
            del self.edges[k]

    def replace_edges_from_src(self, src: str, edges: list[dict]) -> None:
        for k in [k for k, e in self.edges.items() if e.get("src") == src]:
            del self.edges[k]
        for e in edges:
            # MERGE: chỉ nối khi cả hai đầu đã có (như MATCH … MATCH … MERGE ở Neo4j)
            if (e["from_label"], e["from_id"]) in self.nodes and (e["to_label"], e["to_id"]) in self.nodes:
                self.edges[_edge_key(e)] = {**(e.get("props") or {}), "src": src}

    def add_edges(self, src: str, edges: list[dict]) -> None:
        """Thêm cạnh (không xoá cạnh khác cùng nguồn) — nối bù cạnh hoãn."""
        for e in edges:
            if (e["from_label"], e["from_id"]) in self.nodes and (e["to_label"], e["to_id"]) in self.nodes:
                self.edges[_edge_key(e)] = {**(e.get("props") or {}), "src": src}

    def neighbors(self, keys: list[NodeKey]) -> list[dict]:
        want = set(keys)
        out = []
        for (fl, fid, rel, tl, tid), props in self.edges.items():
            if (fl, fid) in want or (tl, tid) in want:
                out.append({"from_label": fl, "from_id": fid, "rel": rel, "to_label": tl, "to_id": tid, "props": props,
                            "from": self.nodes.get((fl, fid)), "to": self.nodes.get((tl, tid))})
        return out

    def get_nodes(self, keys: list[NodeKey]) -> list[dict]:
        return [{"label": k[0], **self.nodes[k]} for k in keys if k in self.nodes]

    def counts(self) -> dict[str, dict[str, int]]:
        n: dict[str, int] = defaultdict(int)
        e: dict[str, int] = defaultdict(int)
        for (label, _id) in self.nodes:
            n[label] += 1
        for k in self.edges:
            e[k[2]] += 1
        return {"nodes": dict(n), "edges": dict(e)}

    def clear(self) -> None:
        self.nodes.clear()
        self.edges.clear()

    def vector_search(self, vec: list[float], top_n: int) -> list[tuple[dict, float]]:
        """Như `db.index.vector.queryNodes` (cosine; vector đã chuẩn hoá L2 ⇒ tích vô hướng). Điểm quy về [0, 1] giống
        Neo4j: (1 + cos) / 2."""
        scored = []
        for (label, _id), n in self.nodes.items():
            emb = n.get("embedding")
            if label == "Chunk" and emb and len(emb) == len(vec):
                cos = sum(a * b for a, b in zip(vec, emb))
                scored.append((n, (1 + cos) / 2))
        scored.sort(key=lambda t: -t[1])
        return scored[:top_n]


class Neo4jGraphStore:
    """Neo4j 5.x qua driver chính thức (import lười). Nhãn/quan hệ chỉ lấy từ danh sách trong code (projection.py),
    không bao giờ từ dữ liệu người dùng ⇒ ghép vào câu Cypher an toàn; mọi giá trị đi qua tham số."""

    def __init__(self, uri: str, user: str, password: str, database: str | None = None) -> None:
        from neo4j import GraphDatabase

        if not uri or not password:
            raise ValueError("Thiếu NEO4J_URI hoặc NEO4J_PASSWORD — không kết nối được Neo4j.")
        self._driver = GraphDatabase.driver(uri, auth=(user, password))
        self._db = database

    def close(self) -> None:
        self._driver.close()

    def _run(self, query: str, **params: Any) -> list[dict]:
        with self._driver.session(database=self._db) as s:
            return [r.data() for r in s.run(query, **params)]

    @staticmethod
    def _safe(name: str) -> str:
        if not name.replace("_", "").isalnum():
            raise ValueError(f"Tên nhãn/quan hệ không hợp lệ: {name!r}")
        return name

    def ensure_schema(self, labels, vector_dim) -> None:
        for label in labels:
            lb = self._safe(label)
            self._run(f"CREATE CONSTRAINT {lb.lower()}_id IF NOT EXISTS FOR (n:{lb}) REQUIRE n.id IS UNIQUE")
        if vector_dim:
            self._run("CREATE VECTOR INDEX chunk_embedding IF NOT EXISTS FOR (c:Chunk) ON c.embedding "
                      "OPTIONS {indexConfig: {`vector.dimensions`: $dim, `vector.similarity_function`: 'cosine'}}",
                      dim=int(vector_dim))

    def upsert_nodes(self, label: str, rows: list[dict]) -> None:
        if rows:
            self._run(f"UNWIND $rows AS r MERGE (n:{self._safe(label)} {{id: r.id}}) SET n = r", rows=rows)

    def find_by_prop(self, label: str, prop: str, value: str) -> list[str]:
        rows = self._run(f"MATCH (n:{self._safe(label)}) WHERE n[$prop] = $value RETURN n.id AS id ORDER BY id",
                         prop=self._safe(prop), value=value)
        return [r["id"] for r in rows]

    def delete_node(self, label: str, node_id: str) -> None:
        self._run(f"MATCH (n:{self._safe(label)} {{id: $id}}) DETACH DELETE n", id=node_id)

    def replace_edges_from_src(self, src: str, edges: list[dict]) -> None:
        self._run("MATCH ()-[r]->() WHERE r.src = $src DELETE r", src=src)
        self.add_edges(src, edges)

    def add_edges(self, src: str, edges: list[dict]) -> None:
        by_shape: dict[tuple, list] = defaultdict(list)
        for e in edges:
            by_shape[(e["from_label"], e["rel"], e["to_label"])].append(
                {"f": e["from_id"], "t": e["to_id"], "p": {**(e.get("props") or {}), "src": src}})
        for (fl, rel, tl), rows in by_shape.items():
            self._run(f"UNWIND $rows AS r MATCH (a:{self._safe(fl)} {{id: r.f}}) MATCH (b:{self._safe(tl)} {{id: r.t}}) "
                      f"MERGE (a)-[e:{self._safe(rel)}]->(b) SET e = r.p", rows=rows)

    def neighbors(self, keys: list[NodeKey]) -> list[dict]:
        if not keys:
            return []
        rows = self._run(
            "UNWIND $keys AS k MATCH (n {id: k.id}) WHERE k.label IN labels(n) "
            "MATCH (n)-[r]-(m) WITH DISTINCT r, startNode(r) AS a, endNode(r) AS b "
            "RETURN labels(a)[0] AS fl, a.id AS fid, type(r) AS rel, labels(b)[0] AS tl, b.id AS tid, "
            "properties(r) AS props, properties(a) AS fa, properties(b) AS fb",
            keys=[{"label": k[0], "id": k[1]} for k in keys])
        return [{"from_label": r["fl"], "from_id": r["fid"], "rel": r["rel"], "to_label": r["tl"], "to_id": r["tid"],
                 "props": r["props"], "from": r["fa"], "to": r["fb"]} for r in rows]

    def get_nodes(self, keys: list[NodeKey]) -> list[dict]:
        if not keys:
            return []
        rows = self._run("UNWIND $keys AS k MATCH (n {id: k.id}) WHERE k.label IN labels(n) "
                         "RETURN labels(n)[0] AS label, properties(n) AS p",
                         keys=[{"label": k[0], "id": k[1]} for k in keys])
        return [{"label": r["label"], **r["p"]} for r in rows]

    def counts(self) -> dict[str, dict[str, int]]:
        n = {r["l"]: r["c"] for r in self._run("MATCH (n) RETURN labels(n)[0] AS l, count(*) AS c")}
        e = {r["t"]: r["c"] for r in self._run("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c")}
        return {"nodes": n, "edges": e}

    def clear(self) -> None:
        self._run("MATCH (n) DETACH DELETE n")

    def vector_search(self, vec: list[float], top_n: int) -> list[tuple[dict, float]]:
        rows = self._run("CALL db.index.vector.queryNodes('chunk_embedding', $n, $vec) YIELD node, score "
                         "RETURN properties(node) AS p, score", n=int(top_n), vec=list(vec))
        return [(r["p"], float(r["score"])) for r in rows]
