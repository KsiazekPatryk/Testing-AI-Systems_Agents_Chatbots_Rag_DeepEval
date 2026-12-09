"""
knowledge_base.py
=================
The single source of truth for ShopEasy policies.

Every policy is a LangChain ``Document`` with a stable ``id`` and a ``category``
in its metadata. Goldens reference these ids in ``expected_doc_ids``, the agent
cites them in ``SupportAnswer.sources`` and traces carry them in
``retrieval_context``.

The vector store is built lazily, so importing this module needs no API key.
"""

from functools import lru_cache

from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore

EMBEDDING_MODEL = "text-embedding-3-small"
TOP_K = 3

# Cosine similarity below which a document is treated as "not retrieved".
# Without it a vector search always returns K documents, so the agent could
# never notice that the knowledge base has nothing on the topic.
MIN_RELEVANCE = 0.33


def _policy(doc_id: str, category: str, text: str) -> Document:
    return Document(page_content=text, id=doc_id, metadata={"category": category})


POLICY_DOCS: list[Document] = [
    _policy(
        "order-status",
        "orders",
        "Order status policy: Orders are tracked by order ID. Once an order is "
        "placed it goes through three stages: Processing, Shipped, and Delivered. "
        "Customers can check their order status at any time by providing their "
        "order ID to the support agent.",
    ),
    _policy(
        "order-cancellation",
        "orders",
        "Order cancellation policy: Orders can be cancelled within 1 hour of "
        "placement for a full refund. After 1 hour, the order enters fulfilment "
        "and cannot be cancelled. Contact support immediately if you need to cancel.",
    ),
    _policy(
        "shipping-standard",
        "shipping",
        "Standard shipping policy: Standard shipping takes 3–5 business days. "
        "Orders over $50 qualify for free standard shipping. Tracking information "
        "is emailed once the order ships.",
    ),
    _policy(
        "shipping-express",
        "shipping",
        "Express shipping policy: Express shipping takes 1–2 business days and "
        "costs $12.99. Express orders placed before 2 PM are dispatched the same day.",
    ),
    _policy(
        "shipping-overnight",
        "shipping",
        "Overnight shipping policy: Overnight shipping delivers the next business "
        "day and costs $24.99.",
    ),
    _policy(
        "shipping-method-change",
        "shipping",
        "Shipping method change policy: Once an order has been shipped, the "
        "shipping method cannot be changed.",
    ),
    _policy(
        "shipping-international",
        "shipping",
        "International shipping policy: International orders ship via courier and "
        "take 10–21 business days. Customs duties and import taxes are the buyer's "
        "responsibility. We ship to over 50 countries.",
    ),
    _policy(
        "returns-electronics",
        "returns",
        "Electronics return policy: Electronics can be returned within 15 days of "
        "purchase, provided the item is unopened and in its original packaging. "
        "Opened electronics are non-returnable unless faulty. Returns outside the "
        "15-day window are not accepted.",
    ),
    _policy(
        "returns-clothing",
        "returns",
        "Clothing return policy: Clothing items can be returned within 30 days of "
        "purchase with all original tags still attached. Items that have been worn "
        "or washed are not eligible for return.",
    ),
    _policy(
        "returns-food",
        "returns",
        "Food return policy: Food and perishable items are non-returnable for "
        "safety and hygiene reasons. A food order that arrives damaged or spoiled "
        "is handled under the damaged or defective items policy instead.",
    ),
    _policy(
        "returns-furniture",
        "returns",
        "Furniture return policy: Furniture can be returned within 30 days of "
        "purchase provided it has not been assembled and is in its original "
        "packaging. Assembled furniture cannot be returned unless defective. "
        "Return shipping costs are the customer's responsibility.",
    ),
    _policy(
        "returns-jewellery",
        "returns",
        "Jewellery return policy: Jewellery and personalised items are "
        "non-returnable unless received in a damaged or incorrect condition. "
        "Please inspect items upon delivery.",
    ),
    _policy(
        "refunds",
        "refunds",
        "Refund policy: Approved returns are refunded to the original payment "
        "method within 5–7 business days. Store credit is available as an "
        "alternative and is processed within 1 business day.",
    ),
    _policy(
        "damaged-items",
        "returns",
        "Damaged or defective items policy: If an item arrives damaged or "
        "defective, customers should contact support within 48 hours of delivery. "
        "ShopEasy will arrange a free return and send a replacement or issue a "
        "full refund.",
    ),
]

DOC_IDS: frozenset[str] = frozenset(doc.id for doc in POLICY_DOCS)


@lru_cache(maxsize=1)
def get_vector_store() -> InMemoryVectorStore:
    from langchain_openai import OpenAIEmbeddings

    store = InMemoryVectorStore(embedding=OpenAIEmbeddings(model=EMBEDDING_MODEL))
    store.add_documents(POLICY_DOCS)
    return store


def retrieve(
    query: str, k: int = TOP_K, min_relevance: float = MIN_RELEVANCE
) -> list[Document]:
    """Return up to ``k`` policy documents relevant to ``query``, best first."""
    scored = get_vector_store().similarity_search_with_score(query, k=k)
    return [doc for doc, score in scored if score >= min_relevance]


def format_context(doc: Document) -> str:
    """Render a document the way the agent and the traces see it: ``[id] text``."""
    return f"[{doc.id}] {doc.page_content}"
