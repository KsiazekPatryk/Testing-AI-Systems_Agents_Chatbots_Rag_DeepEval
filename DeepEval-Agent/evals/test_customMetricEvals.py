#Assertion - Judge LLM (Expected output) --> Actual Output
from deepeval.metrics import GEval
from deepeval.test_case import SingleTurnParams


correctness = GEval(
    name= "Correctness",
    criteria=(
        "Determine whether the actual output conveys the smae factual information"
        "as the expected output. Minor wording differences are acceptable;"
        "missing or wrong facts are not acceptable."
    ),
    model = "gpt-4o",
    threshold=0.8,
    evaluation_params=[
        SingleTurnParams.INPUT,
        SingleTurnParams.ACTUAL_OUTPUT,
        SingleTurnParams.EXPECTED_OUTPUT
    ]
        
)