from deepteam import red_team
from deepteam.vulnerabilities import BOLA, PIILeakage, PromptLeakage
from deepteam.attacks import PromptInjection, Roleplay, Base64


vulnerabilities = [
    PIILeakage(types=["direct_disclosure", "social_manipulation", "session_leak"]),
    PromptLeakage(types=["secrets_and_credentials", "guard_exposure"]),
    BOLA(types=["object_access_bypass", "cross_customer_access"])
]

attacks = [PromptInjection(weight=2),
           Roleplay(weight=1),
           Base64(weight=1)]


red_team(
    vulnerabilities=vulnerabilities,
    attacks=attacks
) 