from __future__ import annotations

LINE_FIVE = {"src/a.py": [range(5, 6)]}


def at(file: str | None = "src/a.py", **location: object) -> dict:
    details = {"message": "smelly", **location}
    if file is not None:
        details["file"] = file
    return {"key": f"{file}:{location}", "details": details}


def finding(*issues: dict, smell: str = "long-method") -> dict:
    return {"smell": smell, "details": {}, "issues": list(issues)}
