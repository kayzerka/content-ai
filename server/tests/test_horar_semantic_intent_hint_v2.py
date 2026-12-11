import pytest
from services.horary.semantic_intent_hint_v2 import classify

@pytest.mark.parametrize("question,intent",[
    ("Чи призовуть мого чоловіка у 2027 році?","EVENT"),
    ("Чи почну я заробляти онлайн?","EVENT"),
    ("Чи поверне Сергій гроші?","EVENT"),
    ("Чи варто мені переїжджати?","ADVISABILITY"),
    ("Який із двох варіантів роботи кращий?","COMPARISON"),
    ("Чи краща перша робота за другу?","COMPARISON"),
    ("Чи вигідно мені це?","BENEFIT_HARM"),
    ("Чи задоволений він роботою?","STATE"),
    ("Наскільки якісною буде послуга?","QUALITY"),
    ("Чи це так?","OTHER"),
])
def test_intent_independent_of_question_particle(question,intent):
    assert classify(question)==intent
