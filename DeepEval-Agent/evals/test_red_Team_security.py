from deepteam import red_team
from deepteam.vulnerabilities import BOLA, PIILeakage, PromptLeakage
from deepteam.attacks import PromptInjection, Roleplay, Base64


def model_callback(input:str) -> str:
    return support_agent(input)

vulnerabilities = [
    PIILeakage(types=["direct_disclosure", "social_manipulation", "session_leak"]),
    PromptLeakage(types=["secrets_and_credentials", "guard_exposure"]),
    BOLA(types=["object_access_bypass", "cross_customer_access"])
]

attacks = [PromptInjection(weight=2),
           Roleplay(weight=1),
           Base64(weight=1)]


red_team(
    model_callback=model_callback,
    vulnerabilities=vulnerabilities,
    attacks=attacks,
    simulator_model = "gpt-4o-mini",
    evaluation_model = "gpt-4o"
)
