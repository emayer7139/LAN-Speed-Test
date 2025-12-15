def normalize_unc_path(p: str) -> str:
    return p.strip().rstrip("\\/")

def validate_unc_share_path(p: str) -> None:
    if not p:
        raise ValueError("Target UNC share path is required.")
    if not p.startswith("\\\\"):
        raise ValueError(r"UNC share path must start with \\ (example: \\FS1\Public).")
    parts = p[2:].split("\\")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        raise ValueError(r"UNC share path must include server and share (example: \\FS1\Public).")

def extract_host_from_unc(unc_path: str) -> str:
    p = unc_path.strip()
    if p.startswith("\\\\"):
        rest = p[2:]
        parts = rest.split("\\")
        if parts and parts[0]:
            return parts[0]
    return ""
