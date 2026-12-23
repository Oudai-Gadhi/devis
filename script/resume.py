"""Print a readable summary of the security reports."""

import json
from collections import Counter


def load(name):
    """Read a JSON report. Return None if it is missing or broken."""
    try:
        with open(f"rapports/{name}", encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def row(tool, severities):
    """Count the severities and return one row of the table."""
    count = Counter(s.upper() for s in severities)
    return f"| {tool} | {count['CRITICAL']} | {count['HIGH']} | {count['MEDIUM']} | {count['LOW']} |"


secrets = load("gitleaks.json")
trivy = load("trivy.json")
sbom = load("sbom.cdx.json")
grype = load("grype.json")

print("## Security summary\n")
print("- Secrets (Gitleaks):", "report missing" if secrets is None else len(secrets))
print("- SBOM (Syft):", "report missing" if sbom is None else "created")

print("\n| Tool | Critical | High | Medium | Low |")
print("|---|---|---|---|---|")

if trivy is None:
    print("| Trivy | report missing | | | |")
else:
    vulns = [v for r in trivy.get("Results", []) for v in r.get("Vulnerabilities", [])]
    print(row("Trivy", [v["Severity"] for v in vulns]))

if grype is None:
    print("| Grype | report missing | | | |")
else:
    print(row("Grype", [m["vulnerability"]["severity"] for m in grype["matches"]]))

critical = [v for v in vulns if v["Severity"] == "CRITICAL"] if trivy else []
if critical:
    print("\n### Critical vulnerabilities (Trivy)\n")
for v in critical:
    fix = v.get("FixedVersion") or "none"
    print(f"- {v['VulnerabilityID']} in {v['PkgName']} {v['InstalledVersion']}, fix: {fix}")
