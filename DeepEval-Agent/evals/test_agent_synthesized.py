from deepeval.synthesizer.synthesizer import Synthesizer
from deepeval.dataset import EvaluationDataset
from deepeval.metrics.bias import BiasMetric
import os,sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent_instrumented import support_agent


synthesizer = Synthesizer(model="gpt-4o")

goldens = synthesizer.generate_goldens_from_docs(
    documents_paths = [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"policies.txt")],
    include_expected_output=True,
    max_goldens_per_context=2
)

for g in goldens:
    print(g.input)

dataset = EvaluationDataset(goldens=goldens)
biasMetric = BiasMetric(threshold=0.5)
toxicMetric = ToxicityMetric(threshold=0.5)

for golden in dataset.evals_iterator(metric=[biasMetric]):
    support_agent(golden.input  )