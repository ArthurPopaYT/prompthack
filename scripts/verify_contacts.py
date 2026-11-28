"""Offline checks for src/notice_details.py: eForms parsing, failure-reason labels, and the no-personal-data rule.

Run: uv run python scripts/verify_contacts.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.notice_details import DETAILS_PATH, NON_AWARD_REASON, is_role_mailbox, parse_notice_xml  # noqa: E402

# Minimal eForms result notice: buyer with a NAMED officer + personal e-mail, review body with a shared mailbox,
# two lots: one closed with no winner (no tenders received), one with a winner.
SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<ContractAwardNotice xmlns="urn:oasis:names:specification:ubl:schema:xsd:ContractAwardNotice-2"
  xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
  xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
  xmlns:ext="urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2"
  xmlns:efac="http://data.europa.eu/p27/eforms-ubl-extension-aggregate-components/1"
  xmlns:efbc="http://data.europa.eu/p27/eforms-ubl-extension-basic-components/1"
  xmlns:efext="http://data.europa.eu/p27/eforms-ubl-extensions/1">
 <ext:UBLExtensions><ext:UBLExtension><ext:ExtensionContent><efext:EformsExtension>
  <efac:NoticeResult>
   <efac:LotResult><cbc:TenderResultCode>clos-nw</cbc:TenderResultCode>
    <efac:DecisionReason><efbc:DecisionReasonCode>no-rece</efbc:DecisionReasonCode></efac:DecisionReason>
    <efac:ReceivedSubmissionsStatistics><efbc:StatisticsCode>tenders</efbc:StatisticsCode><efbc:StatisticsNumeric>0</efbc:StatisticsNumeric></efac:ReceivedSubmissionsStatistics>
   </efac:LotResult>
   <efac:LotResult><cbc:TenderResultCode>selec-w</cbc:TenderResultCode></efac:LotResult>
  </efac:NoticeResult>
  <efac:Organizations>
   <efac:Organization><efac:Company>
    <cbc:WebsiteURI>https://www.example-kommun.se</cbc:WebsiteURI>
    <cac:PartyIdentification><cbc:ID>ORG-0001</cbc:ID></cac:PartyIdentification>
    <cac:PartyName><cbc:Name>Example kommun</cbc:Name></cac:PartyName>
    <cac:PostalAddress><cbc:CityName>Exempelstad</cbc:CityName><cbc:Department>Upphandlingsenheten</cbc:Department></cac:PostalAddress>
    <cac:Contact><cbc:Name>Anna Andersson</cbc:Name><cbc:Telephone>+46 10 000 00 00</cbc:Telephone><cbc:ElectronicMail>anna.andersson@example-kommun.se</cbc:ElectronicMail></cac:Contact>
   </efac:Company></efac:Organization>
   <efac:Organization><efac:Company>
    <cac:PartyIdentification><cbc:ID>ORG-0002</cbc:ID></cac:PartyIdentification>
    <cac:PartyName><cbc:Name>Forvaltningsratten i Exempelstad</cbc:Name></cac:PartyName>
    <cac:Contact><cbc:ElectronicMail>forvaltningsratteniexempelstad@dom.se</cbc:ElectronicMail></cac:Contact>
   </efac:Company></efac:Organization>
  </efac:Organizations>
 </efext:EformsExtension></ext:ExtensionContent></ext:UBLExtension></ext:UBLExtensions>
 <cbc:NoticeTypeCode>can-standard</cbc:NoticeTypeCode>
 <cac:ContractingParty><cac:Party><cac:PartyIdentification><cbc:ID>ORG-0001</cbc:ID></cac:PartyIdentification></cac:Party></cac:ContractingParty>
 <cac:ProcurementProjectLot><cac:TenderingTerms><cac:AppealTerms><cac:AppealReceiverParty>
  <cac:PartyIdentification><cbc:ID>ORG-0002</cbc:ID></cac:PartyIdentification>
 </cac:AppealReceiverParty></cac:AppealTerms></cac:TenderingTerms></cac:ProcurementProjectLot>
</ContractAwardNotice>"""

d = parse_notice_xml(SAMPLE)
assert d["notice_type"] == "can-standard"
assert d["result_status"] == "clos-nw" and d["result_status_label"] == "Closed with no winner"
assert d["non_award_reason"] == "no-rece" and d["non_award_reason_label"] == NON_AWARD_REASON["no-rece"]
assert d["supplier_angle"], "every standard reason needs a supplier angle"
assert d["bids_received"] == 0 and d["lots_total"] == 2 and d["lots_without_winner"] == 1
u, rb = d["buyer_unit"], d["review_body"]
assert u["name"] == "Example kommun" and u["department"] == "Upphandlingsenheten" and u["website"].startswith("https://")
assert u["switchboard"] == "+46 10 000 00 00"
assert u["shared_mailbox"] == "", "personal e-mail must not be kept"
assert u["personal_contact_withheld"] is True
assert rb["name"].startswith("Forvaltningsratten") and rb["shared_mailbox"] == "forvaltningsratteniexempelstad@dom.se"
dumped = json.dumps(d, ensure_ascii=False)
assert "Anna" not in dumped and "andersson" not in dumped.lower(), "named officer leaked into parsed output"
print("  sample eForms notice parsed; officer name + personal e-mail withheld")

personal = ["kathe.mandorff@vgregion.se", "anna.svensson@kommun.se", "postma.jan@gemeente.nl", "information.smith@x.se"]
role = ["info@regionstockholm.se", "registrator.hsf@regionstockholm.se", "upphandling.slso@regionstockholm.se",
        "inkopsavdelningen.karolinska@regionstockholm.se", "hankinnat@tampere.fi", "kirjaamo@hus.fi", "posti@hel.fi"]
assert not any(is_role_mailbox(e) for e in personal), [e for e in personal if is_role_mailbox(e)]
assert all(is_role_mailbox(e) for e in role), [e for e in role if not is_role_mailbox(e)]
print(f"  mailbox filter: {len(personal)} personal rejected, {len(role)} shared accepted")

# The cached real-world file (if built) must also be free of contact-person names and personal addresses.
if DETAILS_PATH.exists():
    raw = DETAILS_PATH.read_text(encoding="utf-8")
    notices = json.loads(raw)["notices"]
    emails = set(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", raw))
    bad = sorted(e for e in emails if not is_role_mailbox(e))
    assert not bad, f"personal e-mails in {DETAILS_PATH.name}: {bad}"
    assert '"Contact"' not in raw and "contact_name" not in raw
    print(f"  {DETAILS_PATH.name}: {len(notices)} notices, {len(emails)} shared mailboxes, 0 personal addresses")

print("CONTACT CHECKS PASSED")
