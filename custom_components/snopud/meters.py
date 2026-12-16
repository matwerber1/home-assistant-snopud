"""Entry identity, action routing and Energy preferences."""

from hashlib import sha256


def meter_key(data):
    """Return a stable duplicate key without embedding raw account identifiers."""
    if data.get("scope") == "account" or "meter" not in data:
        return sha256(f"account:{data['account']}".encode()).hexdigest()
    return sha256(f"{data['account']}:{data['meter']}".encode()).hexdigest()


def select_entry(entries, target):
    """Allow implicit routing only when exactly one meter is configured."""
    if target is None and len(entries) != 1:
        raise ValueError("Select a SnoPUD account.")
    for entry in entries:
        if target is None or entry.entry_id == target:
            if entry.state.value != "loaded":
                raise ValueError("Load the selected SnoPUD entry first.")
            return entry
    raise ValueError("Unknown SnoPUD entry.")


def should_add_grid(sources, prefix, enabled):
    """Keep legacy first-source behavior and never duplicate an import."""
    imports = {s.get("stat_energy_from") for s in sources if s["type"] == "grid"}
    imports.update(
        flow.get("stat_energy_from")
        for s in sources
        if s["type"] == "grid"
        for flow in s.get("flow_from", [])
    )
    imports.discard(None)
    if enabled is None:
        return not imports
    return enabled and prefix + "_energy" not in imports
