PLAN_CODES = ("basic", "plus", "pro", "ultra")
PLAN_LABELS = {"basic": "Basic", "plus": "Plus", "pro": "Pro", "ultra": "Ultra"}
LEGACY_PLAN_CODES = {"professional": "plus", "enterprise": "pro"}


def canonical_plan(plan: str | None) -> str:
    value = (plan or "basic").casefold()
    value = LEGACY_PLAN_CODES.get(value, value)
    return value if value in PLAN_CODES else "basic"
