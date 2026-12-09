"""The rubrics of the openehr terminology codes that the compiler and the export write."""

OPENEHR = {
    # composition category
    "431": "persistent",
    "433": "event",
    "451": "episodic",
    # setting
    "225": "home",
    "227": "emergency care",
    "228": "primary medical care",
    "229": "primary nursing care",
    "230": "primary allied health care",
    "231": "midwifery care",
    "232": "secondary medical care",
    "233": "secondary nursing care",
    "234": "secondary allied health care",
    "235": "complementary health care",
    "236": "dental care",
    "237": "nursing home care",
    "238": "other care",
    # event math function
    "144": "maximum",
    "145": "minimum",
    "146": "mean",
    "147": "change",
    "148": "total",
    "149": "variation",
    "150": "decrease",
    "151": "increase",
    "267": "mode",
    "268": "median",
    # instruction state machine (ISM_TRANSITION.current_state)
    "524": "initial",
    "526": "planned",
    "527": "postponed",
    "528": "cancelled",
    "529": "scheduled",
    "245": "active",
    "530": "suspended",
    "531": "aborted",
    "532": "completed",
    # null flavour
    "253": "unknown",
    "271": "no information",
    "272": "masked",
    "273": "not applicable",
}


def rubric(code: str) -> str:
    return OPENEHR.get(code, code)
