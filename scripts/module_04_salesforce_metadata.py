"""Generate project-isolated Salesforce metadata artifacts; no org connection."""
from __future__ import annotations

import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1] / "integrations" / "salesforce"
FIELDS = {
    "Account": [("Supademo_Engine_ID__c", "External ID", "Text", 80)],
    "Contact": [("Supademo_Engine_ID__c", "External ID", "Text", 80),
                ("Supademo_Consent__c", "Marketing Consent", "Checkbox", None),
                ("Supademo_Fit_Score__c", "Fit Score", "Number", None),
                ("Supademo_Intent_Score__c", "Intent Score", "Number", None),
                ("Supademo_Qualification__c", "Qualification Rationale", "LongTextArea", None),
                ("Supademo_Next_Action__c", "Recommended Next Action", "Text", 255),
                ("Supademo_PQL_Status__c", "Illustrative PQL Status", "Checkbox", None),
                ("Supademo_Acquisition_Source__c", "Acquisition Source", "Text", 255),
                ("Supademo_Source_Reference__c", "Public Source Reference", "LongTextArea", None)],
    "Campaign": [("Supademo_Engine_ID__c", "External ID", "Text", 80)],
    "Opportunity": [("Supademo_Engine_ID__c", "External ID", "Text", 80)],
}


def field_xml(name: str, label: str, field_type: str, length: int | None) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<CustomField xmlns="http://soap.sforce.com/2006/04/metadata">',
             f'  <fullName>{name}</fullName>', f'  <label>{escape(label)}</label>', f'  <type>{field_type}</type>']
    if length:
        lines.append(f'  <length>{length}</length>')
    if field_type == "Text" and name.endswith("Engine_ID__c"):
        lines.extend(['  <externalId>true</externalId>', '  <unique>true</unique>', '  <caseSensitive>false</caseSensitive>'])
    if field_type == "Checkbox":
        lines.append('  <defaultValue>false</defaultValue>')
    if field_type == "Number":
        lines.extend(['  <precision>3</precision>', '  <scale>0</scale>'])
    if field_type == "LongTextArea":
        lines.extend(['  <length>1000</length>', '  <visibleLines>3</visibleLines>'])
    return "\n".join(lines + ['</CustomField>', ''])


def main() -> None:
    (ROOT / "force-app" / "main" / "default" / "objects").mkdir(parents=True, exist_ok=True)
    members = []
    for obj, fields in FIELDS.items():
        folder = ROOT / "force-app" / "main" / "default" / "objects" / obj / "fields"
        folder.mkdir(parents=True, exist_ok=True)
        for name, label, field_type, length in fields:
            (folder / f"{name}.field-meta.xml").write_text(field_xml(name, label, field_type, length), encoding="utf-8")
            members.append(f"{obj}.{name}")
    package = ['<?xml version="1.0" encoding="UTF-8"?>', '<Package xmlns="http://soap.sforce.com/2006/04/metadata">', '  <types>']
    package.extend(f'    <members>{member}</members>' for member in members)
    package.extend(['    <name>CustomField</name>', '  </types>', '  <version>61.0</version>', '</Package>', ''])
    (ROOT / "package.xml").write_text("\n".join(package), encoding="utf-8")
    (ROOT / "sfdx-project.json").write_text(json.dumps({"packageDirectories": [{"path": "force-app", "default": True}], "name": "supademo-growth-engine", "namespace": "", "sfdcLoginUrl": "https://login.salesforce.com", "sourceApiVersion": "61.0"}, indent=2), encoding="utf-8")
    print(f"Prepared {len(members)} isolated custom fields in {ROOT}")


if __name__ == "__main__":
    main()
