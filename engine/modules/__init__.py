from engine.modules import (gm_moon, the_read, moonset, moon_school, red_flag, moon_tea, rekt_files, orbit,
                            chart_crush, receipts)

REGISTRY = {"gm_moon": gm_moon.build, "the_read": the_read.build, "moonset": moonset.build,
            "moon_school": moon_school.build, "red_flag": red_flag.build, "moon_tea": moon_tea.build,
            "rekt_files": rekt_files.build, "orbit": orbit.build, "chart_crush": chart_crush.build,
            "receipts": receipts.build_weekly, "receipts_monthly": receipts.build_monthly}
# modules that legitimately post more than once a day
SLOTS = {"moon_tea": lambda ctx: "pm" if ctx.now.hour >= 15 else "am"}
