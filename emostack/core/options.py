import os


def on(name):
    """Night branch: a variant switched on by name in PRESENT_OPT (comma separated)."""
    return name in os.environ.get("PRESENT_OPT", "").split(",")
