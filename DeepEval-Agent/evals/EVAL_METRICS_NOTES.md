METRIC 1: TaskCompletionMetric

Category: Agentic / Trace-Level

What is measures: 
TaskCompletionMetric evaluates whether the AI Agent successfully completed the task the user asked it to do, end to end. It looks at the full trace of the agent's execution - the input, the tools it called, the intermediate results, and the final response - and judges whether the overall outcome satisfies the user's request.

Why it matters: 
An Agent might call the right tool but still fail the task (e.g, it looks up the order but gives the user incorrect information). Or it might call the wrong tool but still stumble into a helpful answer. TaskCompletion captures the holistic outcome - did the user walk away with what they needed?

METRIC 2: ToolCorrectnessMetric

Category: Agentic / Tool Calls

What is measures:
ToolCorrectnessMetric compares the tools the Agent actually called with the expected tools defined for the test. In the tested default configuration, it checks tool names against the expected list.

Why it matters:
An Agent can produce a plausible answer without using the right tool (e.g, it answers an order status question without calling get_order_status). ToolCorrectness checks whether the Agent used the expected tools, rather than judging the final answer alone.


METRIC 3: PromptAlignmentMetric

Category: Agentic / Instruction Following

What is measures:
PromptAlignmentMetric evaluates whether the Agent's final response follows the specified prompt instructions. In this test, those instructions ask the Agent to be friendly, use available tools for order and refund questions, and keep replies short and helpful.

Why it matters:
An Agent might provide a useful answer but ignore instructions about its tone or length. PromptAlignment checks whether the response respects those instructions; it does not by itself establish that the answer is correct or that a particular tool was called.


METRIC 4: StepEfficiencyMetric

Category: Agentic / Trace-Level

What is measures:
StepEfficiencyMetric evaluates how efficiently the Agent completes a task by examining the sequence of steps in its execution trace. It looks for unnecessary or redundant steps, such as repeated tool calls that do not help advance the task.

Why it matters:
An Agent might reach the correct answer but take extra steps along the way (e.g, repeatedly looking up the same order status). These steps can increase latency and cost. StepEfficiency helps identify inefficient execution, even when the final answer is useful.


WERSJA POLSKA

METRYKA 1: TaskCompletionMetric

Kategoria: Agentowa / Poziom trace

Co mierzy:
TaskCompletionMetric ocenia, czy agent pomyślnie wykonał całe zadanie, o które poprosił użytkownik. Analizuje pełny przebieg działania agenta - wejście, wywołane narzędzia, wyniki pośrednie i końcową odpowiedź - oraz ocenia, czy rezultat spełnia prośbę użytkownika.

Dlaczego to ważne:
Agent może wywołać właściwe narzędzie, ale mimo to nie wykonać zadania (np. sprawdzić zamówienie, ale podać użytkownikowi błędne informacje). Może też wywołać niewłaściwe narzędzie i mimo to udzielić pomocnej odpowiedzi. TaskCompletion ocenia całościowy wynik - czy użytkownik otrzymał to, czego potrzebował?


METRYKA 2: ToolCorrectnessMetric

Kategoria: Agentowa / Wywołania narzędzi

Co mierzy:
ToolCorrectnessMetric porównuje narzędzia faktycznie wywołane przez agenta z narzędziami oczekiwanymi w teście. W testowanej konfiguracji domyślnej porównuje nazwy narzędzi z oczekiwaną listą.

Dlaczego to ważne:
Agent może udzielić wiarygodnej odpowiedzi bez użycia właściwego narzędzia (np. odpowiedzieć na pytanie o status zamówienia bez wywołania get_order_status). ToolCorrectness sprawdza, czy agent użył oczekiwanych narzędzi, zamiast oceniać tylko końcową odpowiedź.


METRYKA 3: PromptAlignmentMetric

Kategoria: Agentowa / Przestrzeganie instrukcji

Co mierzy:
PromptAlignmentMetric ocenia, czy końcowa odpowiedź agenta jest zgodna z określonymi instrukcjami promptu. W tym teście instrukcje wymagają, aby agent był uprzejmy, używał dostępnych narzędzi do pytań o zamówienia i zwroty oraz udzielał krótkich i pomocnych odpowiedzi.

Dlaczego to ważne:
Agent może udzielić użytecznej odpowiedzi, ale zignorować instrukcje dotyczące tonu lub długości. PromptAlignment sprawdza zgodność odpowiedzi z instrukcjami; sama metryka nie potwierdza, że odpowiedź jest poprawna ani że wywołano konkretne narzędzie.


METRYKA 4: StepEfficiencyMetric

Kategoria: Agentowa / Poziom trace

Co mierzy:
StepEfficiencyMetric ocenia, jak efektywnie agent wykonuje zadanie, analizując sekwencję kroków w przebiegu jego działania. Szuka niepotrzebnych lub powtarzających się kroków, takich jak ponowne wywołania narzędzi, które nie przybliżają realizacji zadania.

Dlaczego to ważne:
Agent może udzielić poprawnej odpowiedzi, ale po drodze wykonać dodatkowe kroki (np. wielokrotnie sprawdzić status tego samego zamówienia). Takie kroki mogą zwiększać czas i koszt działania. StepEfficiency pomaga wykryć nieefektywny przebieg, nawet jeśli końcowa odpowiedź jest użyteczna.
