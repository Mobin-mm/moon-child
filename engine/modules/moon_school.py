from engine.modules.seeded import build_seeded

TASK = """Write today's Moon School lesson (a 60-second card) from the LESSON data below.
Structure, each on its own short paragraph: (1) one hook sentence, (2) what it means in 2 short sentences,
(3) 'مثال:' one concrete example, (4) 'اشتباه رایج:' one common mistake.
At most 95 words. Stay faithful to the lesson data; do not add new facts or new numbers.
Do not greet or sign off. English words only if they appear in the lesson data."""


def build(ctx, state):
    return build_seeded(ctx, state, file="curriculum/lessons.yaml", ptr="school_next", header="🎓 Moon School",
                        term_label="Term", task=TASK, last_key="mistake", last_label="⚠️ اشتباه رایج:", seed_suffix="school",
                        segment="MOON SCHOOL", tag="درس امروز", card_name="moon_school")
