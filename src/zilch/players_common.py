MIN_PLAYERS, MAX_PLAYERS = 2, 6


def duplicate_name(names: list[str]) -> str | None:
    """The first name entered twice (ignoring case), or None."""
    seen: set[str] = set()
    for name in names:
        key = name.strip().casefold()
        if key in seen:
            return name
        seen.add(key)
    return None
