import timings

SPEED_CHOICES = ("both", "normal", "slow")


def build_order(rest_first: bool, slow_first: bool, ujjayi_first: bool, speeds: str = "both"):
    """Build trial order from the researcher's choices.

    Each trial is a dict:
      - {"type": "rest"}
      - {"type": "condition", "speed": "normal"|"slow", "technique": "regular"|"ujjayi"}

    speeds: "both" runs a normal block and a slow block (4 conditions);
    "normal" or "slow" runs just that block (2 conditions). slow_first only
    matters when both run.

    Speed blocks: both conditions of a speed run together. Ujjayi ordering
    applies identically within every block.

    Rest placement:
      - rest_first=True:  a rest before every condition, none after the last
      - rest_first=False: a rest between conditions only
    """
    if speeds not in SPEED_CHOICES:
        raise ValueError(f"speeds must be one of {SPEED_CHOICES}, got {speeds!r}")
    if speeds == "both":
        speeds = ["slow", "normal"] if slow_first else ["normal", "slow"]
    else:
        speeds = [speeds]
    techniques = ["ujjayi", "regular"] if ujjayi_first else ["regular", "ujjayi"]

    conditions = []
    for speed in speeds:
        for technique in techniques:
            conditions.append(
                {"type": "condition", "speed": speed, "technique": technique}
            )

    order = []
    if rest_first:
        for c in conditions:
            order.append({"type": "rest"})
            order.append(c)
    else:
        for i, c in enumerate(conditions):
            if i > 0:
                order.append({"type": "rest"})
            order.append(c)
    return order


def order_to_str(order):
    parts = []
    for t in order:
        if t["type"] == "rest":
            parts.append("rest")
        else:
            parts.append(f"{t['speed']}_{t['technique']}")
    return " -> ".join(parts)


def speeds_in(order):
    """Speeds the order uses, in calibration order (normal always first)."""
    used = {t["speed"] for t in order if t["type"] == "condition"}
    return [s for s in timings.SPEEDS if s in used]
