import sys, os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deepeval.dataset import EvaluationDataset, Golden
from deepeval.metrics import AnswerRelevancyMetric, ContextualPrecisionMetric, ContextualRecallMetric, FaithfulnessMetric
from deepeval.tracing import observe
from deepeval.tracing.context import update_current_trace
from deepeval.contextvars import get_current_golden
from rag_agent import rag_support_agent as _rag_support_agent


@observe(name="rag_support_agent")
def rag_support_agent(user_input: str) -> str:
    golden = get_current_golden()
    if golden:
        if golden.expected_output:
            update_current_trace(expected_output=golden.expected_output)
    return _rag_support_agent(user_input)


dataset = EvaluationDataset(goldens = [
    Golden(
        input="What is the return policy for electronics?",
        expected_output = (
            "Electronics can be returned within 15 days of delivery if unopened"
            "and in original packaging. Refunds take 5-7 business days."
        ),),
    Golden(
        input="How long does does express shipping take and what does it cost?",
        expected_output = (
            "Express shipping takes 1-2 business days and costs $15."
            "Orders placed before 2 PM are dispatched the same day."
        ))
])

PrecisionMetric = ContextualPrecisionMetric(
    threshold=0.7,
    model = "gpt-4o"
)
recallMetric = ContextualRecallMetric(
    threshold=0.7,
    model = "gpt-4o",
    include_reason=True    
)
relevancyMetric = AnswerRelevancyMetric(
    threshold=0.7,
    model="gpt-4o",
    include_reason=True     
)
faithfulMetric = FaithfulnessMetric(
    threshold=0.7,
    model="gpt-4o",
    include_reason=True
)


for golden in dataset.evals_iterator(metrics = [PrecisionMetric,recallMetric,relevancyMetric,faithfulMetric]):
    rag_support_agent(golden.input)