from engine.modules.seeded import build_seeded
from engine.cards.theme import C


def cards_red():
    return C["red"]


TASK = """Write a Red Flag scam-warning card from the SCAM data below.
Structure, each on its own short paragraph: (1) one hook sentence, (2) how the scam works in 2 short sentences,
(3) 'علامت:' the key warning sign, (4) 'چطور محافظت کنی:' what to do.
At most 95 words. Stay faithful to the data; do not add new facts or new numbers.
Do not greet or sign off. English words only if they appear in the data."""


def build(ctx, state):
    return build_seeded(ctx, state, file="curriculum/red_flags.yaml", ptr="redflag_next", header="🚩 Red Flag",
                        term_label="Type", task=TASK, last_key="defense", last_label="🛡 چطور محافظت کنی:", seed_suffix="redflag",
                        segment="RED FLAG", tag="هشدار کلاهبرداری", accent=cards_red(), example_label="نمونه", card_name="red_flag")
