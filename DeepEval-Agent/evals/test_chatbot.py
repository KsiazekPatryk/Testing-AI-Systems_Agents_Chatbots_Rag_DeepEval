import sys, os 

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deepeval.test_case import ConversationalTestCase, Turn
from deepeval import evaluate
from chatbot import chat
from deepeval.metrics import TurnRelevancyMetric, ConversationCompletenessMetric



turns = []
history = []
for user_msg in[
    "Hi! I placed an order last week, the order ID is ORD-1042.",
    "Is it going to arrive on time?",
    "What was the ETA you just mentioned?",     #test memory retention
    "Can I upgrade to express shipping",
]:
    reply,history, _ = chat(user_msg,history)
    turns.append(Turn(role="user", content=user_msg))
    turns.append(Turn(role="assistant", content=reply))




turn_relevancy_metric = TurnRelevancyMetric(threshold=0.5)
retentionMetric = TurnRelevancyMetric(threshold=0.5)
completnessMetric = ConversationCompletenessMetric(threshold=0.5)
test_case = ConversationalTestCase(
    turns = turns
)

evaluate(test_cases = [test_case], metrics = [turn_relevancy_metric, retentionMetric, completnessMetric])