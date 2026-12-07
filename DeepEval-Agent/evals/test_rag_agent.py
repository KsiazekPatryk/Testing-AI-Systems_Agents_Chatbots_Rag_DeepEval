import sys, os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deepeval.dataset import EvaluationDataset, Golden
from deepeval.metrics import ContextualPrecisionMetric
from rag_agent import rag_support_agent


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

for golden in dataset.evals_iterator(metrics = [PrecisionMetric]):
    rag_support_agent(golden.input)