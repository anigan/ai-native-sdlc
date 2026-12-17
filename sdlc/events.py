"""Read an explicitly exported issue, work item, alert or normalized tool result."""
from .engine import load, require, meaningful


def decode(kind, file):
    require(file.stat().st_size <= 1_000_000, "Export a smaller, redacted event")
    event = load(file)
    require(isinstance(event, dict), "Expected a JSON object")
    if kind == "github":
        item = event.get("issue", event)
        title, source = item["title"], item["html_url"]
    elif kind == "ado":
        item = event.get("resource", event)
        title, source = item["fields"]["System.Title"], item["url"]
    elif kind == "azure-monitor":
        item = event["data"]["essentials"]
        require(item["monitorCondition"] == "Fired", "Alert is not firing")
        title, source = item["alertRule"], item["alertId"]
    elif kind == "mcp":
        title, source = event["title"], event["source"]
    else:
        raise ValueError("Unknown event format")
    for field in (title, source):
        require(meaningful(field) and len(field) <= 512 and field.isprintable(), "Invalid event field")
    return title, source
