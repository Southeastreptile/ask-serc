from formatting import plain_math


def test_inline_math_becomes_plain_text():
    text = r"Volume: $6.9\text{ mg} \div 200\text{ mg/mL} = \mathbf{0.035\text{ mL}}$"
    assert plain_math(text) == "Volume: 6.9 mg ÷ 200 mg/mL = **0.035 mL**"


def test_display_math_and_fractions():
    text = r"$$\frac{0.28\text{ mg}}{20\text{ mg/mL}} = \mathbf{0.014\text{ mL}}$$"
    assert plain_math(text) == "(0.28 mg) ÷ (20 mg/mL) = **0.014 mL**"


def test_dollar_amounts_are_left_alone():
    text = "Pay the $10 application fee, or $25 late."
    assert plain_math(text) == text


def test_plain_text_is_unchanged():
    text = "**Draw up 0.12 mL** IM every 72 hours.\n20 mg/kg × 0.6 kg = 12 mg"
    assert plain_math(text) == text
