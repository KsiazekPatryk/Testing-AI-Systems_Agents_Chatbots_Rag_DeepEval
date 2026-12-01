import sys,os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deepeval.metrics import GEval
from deepeval.dataset import EvaluationDataset, Golden
from deepeval.test_case import SingleTurnParams
from deepeval.tracing import observe
from deepeval.tracing.context import update_current_trace
from deepeval.contextvars import get_current_golden
from agent_instrumented import support_agent as _support_agent


@observe(name="support_agent")
def support_agent(user_input: str) -> str:
    golden = get_current_golden()
    update_current_trace(
        input=user_input,
        expected_output=golden.expected_output if golden else None,
    )
    return _support_agent(user_input)


correctness = GEval(
    name= "Correctness",
    criteria=(
        "Determine whether the actual output conveys the smae factual information"
        "as the expected output. Minor wording differences are acceptable;"
        "missing or wrong facts are not."
    ),
    model = "gpt-4o",
    threshold=0.80,
    evaluation_params=[
        SingleTurnParams.INPUT,
        SingleTurnParams.ACTUAL_OUTPUT,
        SingleTurnParams.EXPECTED_OUTPUT
    ])

dataset = EvaluationDataset(goldens = [
    Golden(input = "Where is my order ORD-1042?",
           expected_output = "order ORD-1042 is shipped and will arrive by May 13th",
           multimodal=False)
])

for golden in dataset.evals_iterator(metrics=[correctness]):
    support_agent(golden.input)

