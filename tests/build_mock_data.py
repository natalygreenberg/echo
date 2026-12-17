"""Generates the mock dataset in data/. Run: python tests/build_mock_data.py

All companies, people and conversations are fictional. Gaps are illustrative, built for
the exercise: they are NOT claims about Bob's actual capabilities or roadmap. Module names
follow Bob's public product structure; "available" capabilities in the catalog are taken
from public sources so the enablement routing is realistic."""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
DATA.mkdir(exist_ok=True)


def write(name, header, rows):
    with open(DATA / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


# ---------------- CRM: accounts ----------------
accounts = [
    # id, name, segment, region, arr, renewal_date, health, usage_trend, strategic, csm,
    # crm_risk (open risk record set by the CSM: churn_risk = churn, downsell_risk = downsell), lifecycle_stage, go_live_date
    ("A01", "Northwind Logistics", "Enterprise", "UK", 240000, "2027-02-10", 42, "declining", True, "Dana Levi", "churn_risk", "live", ""),
    ("A02", "Brightpath Health", "Enterprise", "US", 180000, "2027-08-30", 78, "stable", True, "Dana Levi", "none", "live", ""),
    ("A03", "Lumen Fintech", "Mid-Market", "UK", 96000, "2027-01-25", 55, "declining", False, "Josh Miller", "churn_risk", "live", ""),
    ("A04", "Cedar & Co Retail", "Mid-Market", "US", 72000, "2027-06-15", 81, "growing", False, "Josh Miller", "none", "live", ""),
    ("A05", "Orbit Games", "Mid-Market", "DE", 84000, "2027-03-20", 48, "declining", False, "Maya Cohen", "downsell_risk", "live", ""),
    ("A06", "Tidewater Manufacturing", "Enterprise", "DE", 210000, "2027-04-05", 63, "stable", True, "Maya Cohen", "downsell_risk", "live", ""),
    ("A07", "Pixel Studio", "SMB", "IL", 18000, "2027-01-10", 70, "stable", False, "Emma Clark", "none", "live", ""),
    ("A08", "Greenleaf Foods", "SMB", "US", 22000, "2027-09-01", 85, "growing", False, "Emma Clark", "none", "live", ""),
    ("A09", "Atlas Engineering", "Mid-Market", "UK", 66000, "2027-02-28", 58, "stable", False, "Josh Miller", "none", "live", ""),
    ("A10", "Harbor Legal", "SMB", "US", 15000, "2027-05-12", 74, "stable", False, "Emma Clark", "none", "live", ""),
    ("A11", "Quantix Analytics", "Mid-Market", "US", 108000, "2027-10-20", 88, "growing", True, "Maya Cohen", "none", "live", ""),
    ("A12", "Summit Education", "Enterprise", "NL", 160000, "2027-01-31", 51, "declining", True, "Dana Levi", "churn_risk", "live", ""),
    ("A13", "Nova Robotics", "SMB", "DE", 26000, "2027-07-07", 66, "stable", False, "Emma Clark", "none", "live", ""),
    ("A14", "Riverbend Hotels", "Mid-Market", "UK", 78000, "2027-03-05", 45, "declining", False, "Josh Miller", "churn_risk", "live", ""),
    ("A15", "Juniper Dental", "SMB", "US", 14000, "2027-04-18", 79, "stable", False, "Emma Clark", "none", "live", ""),
    ("A16", "Kite Couriers", "SMB", "UK", 21000, "2027-06-02", 72, "stable", False, "Emma Clark", "none", "live", ""),
    ("A17", "Mosaic Design", "SMB", "IL", 12000, "2027-08-14", 80, "growing", False, "Emma Clark", "none", "live", ""),
    ("A18", "Fjord Outdoor", "SMB", "DE", 17000, "2027-03-28", 68, "stable", False, "Emma Clark", "none", "live", ""),
    ("A19", "Halcyon Insurance", "Enterprise", "US", 230000, "2027-05-20", 82, "growing", True, "Dana Levi", "none", "live", ""),
    ("A20", "Meridian Biotech", "Mid-Market", "US", 88000, "2027-09-15", 76, "stable", False, "Maya Cohen", "none", "implementation", "2027-01-20"),
    # accounts with little or no feedback in the period: most customers don't raise product gaps
    ("A21", "Corvid Security", "Mid-Market", "UK", 92000, "2027-05-30", 84, "growing", False, "Josh Miller", "none", "live", ""),
    ("A22", "Larkspur Media", "SMB", "US", 19000, "2027-02-14", 77, "stable", False, "Emma Clark", "none", "live", ""),
    ("A23", "Helio Energy", "Enterprise", "DE", 195000, "2027-11-01", 80, "stable", True, "Maya Cohen", "none", "live", ""),
    ("A24", "Bramble & Finch", "SMB", "UK", 16000, "2027-07-21", 73, "stable", False, "Emma Clark", "none", "live", ""),
]
accounts += [
    ("A25", "Sterling Pharma", "Enterprise", "UK", 220000, "2027-03-15", 58, "declining", True, "Dana Levi", "churn_risk", "live", ""),
    ("A26", "Polar Freight", "Mid-Market", "DE", 74000, "2027-02-20", 61, "stable", False, "Maya Cohen", "none", "live", ""),
    ("A27", "Bluefin Retail", "Mid-Market", "US", 81000, "2027-07-10", 77, "stable", False, "Josh Miller", "none", "live", ""),
    ("A28", "Copperline Media", "SMB", "UK", 19000, "2027-04-02", 70, "stable", False, "Emma Clark", "none", "live", ""),
    ("A29", "Vantage Consulting", "Enterprise", "US", 205000, "2027-06-30", 72, "growing", True, "Dana Levi", "none", "live", ""),
    # missing ARR on purpose: impact must show as incomplete, never as $0
    ("A30", "Nimbus Labs", "Mid-Market", "IL", "", "2027-05-05", 69, "stable", False, "Maya Cohen", "none", "live", ""),
]
write("accounts.csv",
      ["account_id", "account_name", "segment", "region", "arr_usd", "renewal_date",
       "health_score", "usage_trend", "strategic", "csm", "crm_risk", "lifecycle_stage", "go_live_date"], accounts)

# ---------------- Usage: module adoption (active users, last 30 days) ----------------
modules = ["Core HR", "Time Off", "Time & Attendance", "Payroll", "Hiring", "Performance", "Analytics"]
usage_profile = {
    "A01": [92, 70, 31, 64, 40, 41, 45], "A02": [95, 85, 60, 70, 72, 66, 58], "A03": [88, 64, 0, 52, 35, 30, 33],
    "A04": [96, 88, 37, 0, 55, 52, 61], "A05": [85, 52, 20, 28, 30, 28, 35], "A06": [94, 80, 58, 33, 45, 60, 49],
    "A07": [80, 75, 0, 0, 20, 0, 30], "A08": [97, 90, 45, 0, 40, 40, 62], "A09": [90, 61, 30, 50, 52, 45, 39],
    "A10": [86, 82, 0, 0, 15, 20, 25], "A11": [98, 92, 55, 70, 80, 74, 81], "A12": [87, 66, 25, 22, 38, 38, 33],
    "A13": [83, 78, 30, 0, 25, 35, 40], "A14": [84, 55, 22, 31, 33, 25, 36], "A15": [90, 84, 0, 0, 10, 30, 52],
    "A16": [88, 80, 35, 0, 15, 26, 48], "A17": [93, 86, 0, 0, 30, 45, 60], "A18": [85, 77, 28, 0, 20, 22, 44],
    "A19": [97, 91, 70, 72, 76, 70, 78], "A20": [94, 87, 52, 58, 61, 63, 69],
    "A21": [96, 89, 0, 61, 58, 66, 70], "A22": [91, 85, 0, 0, 22, 35, 50], "A23": [95, 90, 64, 40, 60, 68, 72],
    "A24": [89, 83, 0, 0, 18, 30, 41],
}
usage_profile.update({
    "A25": [90, 72, 40, 55, 44, 48, 38], "A26": [92, 81, 46, 0, 33, 40, 41], "A27": [95, 86, 50, 0, 47, 52, 55],
    "A28": [88, 83, 0, 0, 20, 28, 34], "A29": [97, 90, 0, 66, 71, 69, 74], "A30": [91, 84, 38, 47, 42, 50, 46],
})
write("usage.csv", ["account_id", "module", "active_user_pct_30d"],
      [(a, m, p) for a, pcts in usage_profile.items() for m, p in zip(modules, pcts)])

# ---------------- Product capabilities catalog ----------------
# status: available (exists today -> enablement) | planned (on the roadmap) | by_design (deliberately not built)
catalog = [
    ("CAP01", "Integrations", "Approvals in Slack and Microsoft Teams", "Managers can approve time-off and other requests directly in Slack or Microsoft Teams through the Bob apps.", "available", ""),
    ("CAP02", "Core HR", "Custom employee fields", "Admins can add their own custom fields to employee profiles and use them across the platform.", "available", ""),
    ("CAP03", "Core HR", "Multiple employers and work sites", "Several legal employers can be configured, each with multiple work locations underneath.", "available", ""),
    ("CAP04", "Time & Attendance", "Shift scheduling via marketplace integrations", "Shift workers sync from Bob to dedicated scheduling tools (e.g. Deputy, Quinyx) for rota planning.", "available", ""),
    ("CAP05", "Bob AI", "MCP connector", "Bob data can be queried from AI assistants such as Claude through the Bob MCP connector, respecting user permissions (beta).", "available", ""),
    ("CAP06", "Payroll", "Native US and UK payroll", "Bob runs payroll natively for the US and the UK; other countries connect through Payroll Hub to a local provider.", "available", ""),
    ("CAP07", "Core HR", "Bulk data import", "Admins can update many employee records at once by uploading a spreadsheet.", "available", ""),
    ("CAP08", "Time Off", "Manager approval reminders", "Managers get reminders for pending requests by email and in Slack or Teams.", "available", ""),
    ("CAP20", "Bob AI", "App Studio: build custom AI apps on Bob data", "Customers will be able to build their own AI apps and workflows on top of their Bob data.", "planned", "Planned: Q1 2027"),
    ("CAP21", "Integrations", "User-level (OAuth) AI access in Microsoft Teams", "Bob AI and MCP in Microsoft Teams with each user's own permissions, not only an admin service user.", "planned", "Planned: H1 2027"),
    ("CAP30", "Hiring", "Auto-ranking candidates by AI match score", "Sorting or auto-filtering candidates by AI match score is deliberately not offered: automated decisions about candidates conflict with the EU AI Act. Scores stay transparent and humans decide.", "by_design", "By design: EU AI Act"),
]
write("product_catalog.csv", ["capability_id", "module", "capability", "description", "status", "note"], catalog)

# ---------------- Feedback sources ----------------
calls = [
    ("CALL-101", "A01", "2026-11-20", "Dana Levi (CSM); Priya Shah (HR Director)",
     "Dana: How are things going with the warehouse teams?\n"
     "Priya: Honestly, rotas are the problem. We have 900 shift workers and we still build schedules in spreadsheets and "
     "then copy them around. We need scheduling inside Bob, next to time and attendance, not another system to pay for.\n"
     "Dana: Have you looked at the scheduling integrations?\n"
     "Priya: Procurement won't approve another vendor. Leadership asked me to evaluate an HR suite with built-in scheduling before our renewal."),
    ("CALL-102", "A09", "2026-10-28", "Josh Miller (CSM); Tom Wright (People Ops Lead)",
     "Tom: Last week someone uploaded the wrong column in a bulk import and 60 job titles got overwritten. "
     "There was no way to undo it, so we fixed them one by one.\n"
     "Josh: Painful. Anything else?\n"
     "Tom: The approval reminder emails have been arriving twice since last Tuesday, can someone check that?"),
    ("CALL-103", "A12", "2026-12-03", "Dana Levi (CSM); Helen Brooks (CHRO)",
     "Helen: I'll be direct. We run payroll for 1,400 people in the Netherlands through a local provider and a monthly file. "
     "Another vendor showed us native Dutch payroll in the same platform, and we're evaluating them ahead of the renewal.\n"
     "Dana: Understood. Can I set up time with our product team?\n"
     "Helen: Please do, soon."),
    ("CALL-104", "A06", "2026-11-12", "Maya Cohen (CSM); Lukas Becker (HR Manager)",
     "Lukas: Payroll is still the blocker for us. Germany is our biggest country and we can't run payroll in Bob, "
     "so finance re-checks every change against the provider each month.\n"
     "Maya: That's a lot of manual work.\n"
     "Lukas: It is. Thanks for the session on review cycles by the way, it was really helpful."),
    ("CALL-105", "A14", "2026-11-26", "Josh Miller (CSM); Sarah Mills (Head of People)",
     "Sarah: Peak season is coming and our hotel managers schedule housekeeping and front desk shifts on paper. "
     "We clock in through Bob, but the rota lives somewhere else, so nobody trusts the hours.\n"
     "Josh: Which part hurts most?\n"
     "Sarah: Not having the rota where the people data is. It's a must-have for us."),
    ("CALL-106", "A11", "2026-11-18", "Maya Cohen (CSM); Ravi Menon (People Analytics Lead)",
     "Ravi: We'd love to build our own small internal apps on top of our Bob data, like an onboarding buddy matcher. "
     "Right now we export everything into a separate tool to do that. It's not urgent, but it would be great."),
    ("CALL-107", "A02", "2026-09-30", "Dana Levi (CSM); Mark Ellis (Talent Lead)",
     "Mark: The AI match score on candidates is great. Our recruiters keep asking why they can't sort the whole pipeline "
     "by it and auto-reject anyone below 40 percent. It would save hours."),
    ("CALL-108", "A07", "2026-11-05", "Emma Clark (CSM); Gal Amir (Office Manager)",
     "Gal: I did a bulk import to update start dates for our freelancers and used the wrong file. "
     "There's no undo, so I spent an afternoon putting the old values back by hand."),
    ("CALL-109", "A04", "2026-12-02", "Josh Miller (CSM); Jenna Ruiz (Store Operations Director)",
     "Jenna: Our store managers build weekly rotas in a separate app and then check hours in Bob. "
     "If the two can't live in one place, our CFO wants to move time tracking into the scheduling app and stop using "
     "Bob's time and attendance module."),
]
calls += [
    ("CALL-111", "A08", "2026-09-14", "Emma Clark (CSM); Ana Costa (HR Generalist)",
     "Emma: Some customers ask for scheduling inside Bob. How is it for you?\n"
     "Ana: Honestly we're happy with Deputy for rotas, it syncs fine. We don't need that in Bob."),
    ("CALL-112", "A25", "2026-11-30", "Dana Levi (CSM); Oliver Grant (Group HR Director)",
     "Oliver: Two things keep coming up. Our scientists report to a line manager and a project lead, and Bob only shows "
     "one manager, so approvals and reviews go to the wrong person.\n"
     "Dana: Understood. And the second?\n"
     "Oliver: Compensation. We pay in pounds, euros and dollars, and the pay bands only work in one currency, so the "
     "comp team keeps a separate spreadsheet per country. We're reviewing our whole HR stack before the March renewal."),
    ("CALL-113", "A29", "2026-12-01", "Dana Levi (CSM); Priyanka Rao (VP Total Rewards)",
     "Priyanka: We planned to roll out Bob Compensation to all twelve countries next year. "
     "We can't do that until pay bands support multiple currencies. Today it's one country at a time in Excel.\n"
     "Dana: So the rollout is on hold?\n"
     "Priyanka: Until that's solved, yes."),
    ("CALL-114", "A27", "2026-07-22", "Josh Miller (CSM); Leo Park (HR Manager)",
     "Leo: When a manager goes on holiday, nobody can approve their team's time off. "
     "We end up asking IT to change the approver by hand."),
]
write("calls.csv", ["call_id", "account_id", "date", "participants", "transcript"], calls)

tickets = [
    ("TCK-2001", "A15", "2026-11-24", "Undo an import?",
     "We uploaded a bulk import with the wrong department codes for 9 people. Is there a way to roll back an import instead of fixing each profile?", "Low"),
    ("TCK-2002", "A03", "2026-11-22", "Import stopped halfway",
     "Our bulk import of 1,200 rows stopped at row 214 with an error and the rest wasn't processed. We need it to finish.", "High"),
    ("TCK-2003", "A16", "2026-12-07", "Reverting a bulk update",
     "After a bulk upload I realised the job titles column was shifted. I need to restore the previous values for about 40 drivers.", "Medium"),
    ("TCK-2004", "A10", "2026-10-02", "Bulk import mistake",
     "Is there any way to revert a bulk import? We overwrote manager fields for 30 employees.", "Low"),
    ("TCK-2005", "A07", "2026-11-14", "Undo bulk import again",
     "Following up: we made another mistake in a bulk import and again had to fix each profile manually.", "Medium"),
    ("TCK-2006", "A07", "2026-12-01", "Mobile login loop",
     "Since the latest app update, some employees get stuck in a login loop on the mobile app.", "High"),
    ("TCK-2007", "A05", "2026-12-05", "Payroll for Germany",
     "We still export every change to our German payroll provider and reconcile by hand. If this isn't solved by Q2, "
     "finance wants to stop paying for Payroll Hub and handle payroll fully outside Bob.", "High"),
    ("TCK-2008", "A09", "2026-11-03", "Duplicate approval emails",
     "Approval reminder emails are being sent twice to managers since 30 Oct.", "Medium"),
    ("TCK-2009", "A16", "2026-11-19", "Driver rotas",
     "Our dispatch team schedules drivers' shifts in a spreadsheet. A simple rota inside Bob would help a lot.", "Low"),
    ("TCK-2010", "A18", "2026-11-28", "Roll back import",
     "Can an admin undo the last bulk import? We loaded seasonal staff with the wrong start dates.", "Low"),
    ("TCK-2011", "A13", "2026-12-09", "Revert bulk changes",
     "We need a way to revert a bulk upload. Fixing records one at a time is not realistic.", "Medium"),
    ("TCK-2012", "A18", "2026-12-08", "Lohnabrechnung",
     "Wir übertragen jeden Monat alle Änderungen manuell an unseren Lohnabrechnungsanbieter. "
     "Eine deutsche Lohnabrechnung direkt in Bob würde uns viel Zeit sparen.", "Low"),
]
tickets += [
    ("TCK-2014", "A28", "2026-11-25", "Limited reports", "Reports feel a bit limited sometimes.", "Low"),
    ("TCK-2015", "A99", "2026-12-02", "Access", "We need help changing who can see salary data in reports.", "Medium"),
    ("TCK-2016", "A21", "2026-08-05", "Delegate approvals",
     "Our managers can't delegate approvals while they're away. Requests sit for a week.", "Medium"),
    ("TCK-2017", "A22", "2026-07-11", "Approver on leave",
     "Is there a way to set a backup approver when a manager is on leave?", "Low"),
    ("TCK-2018", "A26", "2026-11-18", "Dotted-line managers",
     "Our drivers report to a depot lead and a regional manager. We need both in Bob, not just one manager.", "Medium"),
    ("TCK-2019", "A21", "2026-10-09", "Second manager",
     "Can an employee have a secondary (dotted-line) manager for reviews?", "Low"),
]
write("tickets.csv", ["ticket_id", "account_id", "date", "subject", "description", "priority"], tickets)

feedback = [
    ("FB-301", "A17", "2026-12-03", "Studio Manager", "Undo for bulk imports",
     "Please add an undo or rollback for bulk imports, with a preview of what will change."),
    ("FB-302", "A08", "2026-10-25", "HR Generalist", "Import history",
     "Would love an import history with a revert button someday."),
    ("FB-303", "A07", "2026-12-10", "Office Manager", "UNDO IMPORT PLEASE",
     "Still no way to undo a bulk import. Please prioritize this."),
    ("FB-304", "A13", "2026-11-09", "Operations Manager", "Payroll in Germany",
     "It would be nice to run German payroll inside Bob one day instead of through our provider."),
    ("FB-305", "A20", "2026-11-17", "Lab Operations Lead", "Lab shift planning",
     "Our lab technicians work rotating shifts and we can't take the lab sites live on Bob until the rota lives next to "
     "time tracking. Today we plan shifts in a weekly spreadsheet."),
    ("FB-306", "A02", "2026-11-15", "People Systems Manager", "Custom apps on Bob data",
     "We'd like to build lightweight internal tools on our Bob data without exporting it. We manage with exports for now."),
    ("FB-307", "A06", "2026-10-08", "IT Business Partner", "Teams and AI",
     "We're a Microsoft shop. We want employees to ask Bob AI questions in Teams with their own permissions, not only admins."),
    ("FB-308", "A09", "2026-11-30", "Talent Acquisition Partner", "Sort by AI score",
     "Please let us sort and filter candidates by the AI match score so we can screen faster."),
    ("FB-309", "A10", "2026-11-28", "HR Manager", "Custom fields on profiles",
     "We need to add a 'bar admission number' field to employee profiles but there's no way to add our own fields."),
    ("FB-310", "A18", "2026-11-17", "HR Admin", "Safer bulk updates",
     "A rollback option for bulk imports would make me much less nervous about using them."),
    ("FB-311", "A23", "2026-11-30", "Finance Business Partner", "Cross-module reporting",
     "Let us combine Time & Attendance and Payroll data in one custom report. Today we export both and join "
     "them in a spreadsheet every month."),
]
feedback += [
    ("FB-312", "A28", "2026-08-19", "Office Manager", "Delegate approvals",
     "Let managers hand over approvals to someone else while they're on holiday."),
    ("FB-313", "A23", "2026-10-28", "Head of Reward", "Multi-currency pay bands",
     "Pay bands need to support several currencies. We maintain a separate band sheet for each country."),
    ("FB-314", "A30", "2026-11-20", "People Ops", "Matrix org",
     "Support dotted-line managers in the org chart, we run a matrix organization."),
]
write("product_feedback.csv", ["feedback_id", "account_id", "date", "submitted_by", "title", "details"], feedback)

emails = [
    ("EM-401", "A01", "2026-12-09", "priya.shah@northwind.example", "Scheduling before renewal",
     "Hi Dana, following up on our call. Built-in shift scheduling is now a requirement from our COO. "
     "If it isn't on the roadmap, we'll have to reconsider our setup at renewal. Can you share a timeline?"),
    ("EM-402", "A01", "2026-11-02", "priya.shah@northwind.example", "Re: weekly rotas",
     "Attaching the spreadsheet we rebuild every week because the rota can't live in Bob."),
    ("EM-403", "A12", "2026-12-11", "helen.brooks@summit.example", "Payroll decision",
     "Following our call: native payroll for the Netherlands is the deciding factor for us before our January renewal."),
    ("EM-404", "A04", "2026-11-19", "ops@cedarco.example", "Approvals on the go",
     "Our store managers miss time-off requests because they're never at a desk. Can they approve from Slack?"),
    ("EM-405", "A11", "2026-11-21", "lead@quantix.example", "Bob AI in Teams",
     "Our engineers live in Teams. Could Bob AI work there with each person's own access level?"),
    ("EM-406", "A06", "2026-12-10", "lukas.becker@tidewater.example", "Payroll Hub",
     "Maya, if we still can't run German payroll in Bob by Q2, finance wants to drop Payroll Hub and keep only Core HR "
     "in Bob. I'd rather avoid that, but they need a decision."),
    ("EM-407", "A15", "2026-12-12", "office@juniperdental.example", "Re: Undo an import?",
     "Thanks for the reply. So there's really no rollback for imports? We'll keep fixing them manually, just flagging it."),
    ("EM-408", "A11", "2026-12-04", "lead@quantix.example", "Thank you",
     "Just wanted to say the new onboarding flow is great. The team loves it."),
    ("EM-409", "A02", "2026-12-01", "mark.ellis@brightpath.example", "QBR scheduling",
     "Can we move our QBR to the second week of January?"),
    ("EM-410", "A08", "2026-11-11", "hr@greenleaf.example", "Scheduling shifts",
     "Is there any way to schedule our packing-line shifts with Bob? We use Deputy for rotas today."),
    ("EM-411", "A19", "2026-12-02", "people@halcyon.example", "Renewal paperwork",
     "Hi Dana, procurement will send the renewal paperwork next week. Please send over the updated order form."),
    ("EM-412", "A20", "2026-11-26", "hrops@meridianbio.example", "Entities",
     "We're adding a second legal entity in Boston with two lab sites. Can Bob hold both employers with their own sites?"),
    ("EM-413", "A03", "2026-11-08", "people@lumen.example", "Claude and Bob",
     "Our analysts use Claude. Is there a way to ask questions about our Bob data from there?"),
]
emails += [
    ("EM-414", "A01", "2026-12-09", "priya.shah@northwind.example", "Scheduling before renewal",
     "Hi Dana, following up on our call. Built-in shift scheduling is now a requirement from our COO. "
     "If it isn't on the roadmap, we'll have to reconsider our setup at renewal. Can you share a timeline?"),
    ("EM-416", "A27", "2026-11-06", "hr@bluefin.example", "Approvals in Teams",
     "Can our store managers approve time off directly in Microsoft Teams?"),
    ("EM-417", "A22", "2026-06-24", "people@larkspur.example", "Holiday cover for approvals",
     "When our editor-in-chief is away nobody can approve leave for her team. Can approvals be delegated?"),
]
write("emails.csv", ["email_id", "account_id", "date", "from", "subject", "body"], emails)

# ---------------- CRM: product feedback records and the votes CSMs logged by hand ----------------
# A common CRM pattern: one record per customer need, one vote per account with its use case and business impact.
records = [
    ("PFR-1042", "Bulk import rollback", "Core HR",
     "Admins want to revert a bulk import that went wrong instead of fixing records one by one."),
    ("PFR-0988", "Native payroll: DE and NL", "Payroll",
     "Customers in other countries want to run payroll natively in Bob instead of through a local provider."),
    ("PFR-1107", "Native shift scheduling", "Time & Attendance",
     "Plan shifts for hourly staff next to time and attendance."),
    ("PFR-1120", "Bob AI in Teams (user-level)", "Integrations",
     "Employees want to use Bob AI in Teams with their own access level."),
]
records += [
    ("PFR-1131", "Cross-module reports", "Analytics",
     "Combine fields from several modules (e.g. attendance and payroll) in one report."),
    ("PFR-1150", "Approval delegation during leave", "Time Off",
     "Managers hand over approvals to a backup while they are away."),
]
write("crm_feedback_records.csv", ["record_id", "title", "product_area", "description"], records)
votes = [
    # record, account, date, use case, business impact (as logged by the CSM)
    ("PFR-1042", "A07", "2026-11-06", "Fix a wrong import", "Should have"),
    ("PFR-1042", "A10", "2026-10-03", "Revert manager field changes", "Should have"),
    ("PFR-1042", "A15", "2026-11-25", "Roll back department codes", "Nice to have"),
    ("PFR-1042", "A16", "2026-12-08", "Restore job titles", "Should have"),
    ("PFR-1042", "A17", "2026-12-04", "Undo bulk import", "Nice to have"),
    ("PFR-1042", "A18", "2026-11-29", "Undo import", "Nice to have"),
    ("PFR-1042", "A13", "2026-12-10", "Revert bulk upload", "Should have"),
    ("PFR-0988", "A13", "2026-11-10", "German payroll", "Nice to have"),
    ("PFR-0988", "A06", "2026-11-13", "Run German payroll in Bob", "Must have"),
    ("PFR-1107", "A14", "2026-11-27", "Hotel shift rotas", "Must have"),
    ("PFR-1120", "A06", "2026-10-09", "Bob AI in Teams", "Should have"),
]
votes += [
    ("PFR-1131", "A23", "2026-10-29", "Combine T&A and payroll in one report", "Should have"),
    ("PFR-1150", "A21", "2026-08-06", "Backup approver", "Should have"),
    ("PFR-1150", "A22", "2026-07-12", "Delegate approvals on leave", "Nice to have"),
    ("PFR-1150", "A28", "2026-08-20", "Holiday approval cover", "Nice to have"),
]
write("crm_feedback_votes.csv", ["record_id", "account_id", "date", "use_case", "business_impact"], votes)

# ---------------- Answer key (hand labels) ----------------
GAPS = {
    "G1": "Bulk import rollback",
    "G2": "Native payroll: DE and NL",
    "G3": "Native shift scheduling",
    "G4": "Custom apps on Bob data",
    "G5": "Bob AI in Teams (user-level)",
    "G6": "Sort candidates by AI score",
    "G7": "Cross-module reports",
    "G8": "Approval delegation during leave",
    "G9": "Multi-currency pay bands",
    "G10": "Dotted-line (matrix) managers",
}
# class: product_gap | enablement | bug | not_actionable ; gaps separated by |
# commercial signal: none | contraction (drop a module / seats / move a process elsewhere) | churn (leave, evaluate a competitor)
labels = [
    ("CALL-101", "A01", "product_gap", "G3", "blocker", "churn"),
    ("CALL-102", "A09", "product_gap", "G1", "workaround", "none"),   # also mentions a bug (duplicate emails)
    ("CALL-103", "A12", "product_gap", "G2", "blocker", "churn"),
    ("CALL-104", "A06", "product_gap", "G2", "blocker", "none"),
    ("CALL-105", "A14", "product_gap", "G3", "blocker", "none"),
    ("CALL-106", "A11", "product_gap", "G4", "nice_to_have", "none"),
    ("CALL-107", "A02", "product_gap", "G6", "workaround", "none"),
    ("CALL-108", "A07", "product_gap", "G1", "workaround", "none"),
    ("CALL-109", "A04", "product_gap", "G3", "workaround", "contraction"),
    ("FB-311", "A23", "product_gap", "G7", "workaround", "none"),
    ("TCK-2001", "A15", "product_gap", "G1", "workaround", "none"),
    ("TCK-2002", "A03", "bug", "", "", "none"),                       # sounds like an import gap, but it's a failure
    ("TCK-2003", "A16", "product_gap", "G1", "workaround", "none"),
    ("TCK-2004", "A10", "product_gap", "G1", "workaround", "none"),
    ("TCK-2005", "A07", "product_gap", "G1", "workaround", "none"),
    ("TCK-2006", "A07", "bug", "", "", "none"),
    ("TCK-2007", "A05", "product_gap", "G2", "blocker", "contraction"),
    ("TCK-2008", "A09", "bug", "", "", "none"),
    ("TCK-2009", "A16", "product_gap", "G3", "workaround", "none"),
    ("TCK-2010", "A18", "product_gap", "G1", "workaround", "none"),
    ("TCK-2011", "A13", "product_gap", "G1", "workaround", "none"),
    ("TCK-2012", "A18", "product_gap", "G2", "workaround", "none"),   # written in German
    ("FB-301", "A17", "product_gap", "G1", "workaround", "none"),
    ("FB-302", "A08", "product_gap", "G1", "nice_to_have", "none"),
    ("FB-303", "A07", "product_gap", "G1", "workaround", "none"),
    ("FB-304", "A13", "product_gap", "G2", "nice_to_have", "none"),
    ("FB-305", "A20", "product_gap", "G3", "blocker", "none"),   # blocks go-live
    ("FB-306", "A02", "product_gap", "G4", "workaround", "none"),
    ("FB-307", "A06", "product_gap", "G5", "workaround", "none"),
    ("FB-308", "A09", "product_gap", "G6", "workaround", "none"),
    ("FB-309", "A10", "enablement", "", "", "none"),                  # custom fields exist
    ("FB-310", "A18", "product_gap", "G1", "nice_to_have", "none"),
    ("EM-401", "A01", "product_gap", "G3", "blocker", "churn"),
    ("EM-402", "A01", "product_gap", "G3", "workaround", "none"),
    ("EM-403", "A12", "product_gap", "G2", "blocker", "churn"),
    ("EM-404", "A04", "enablement", "", "", "none"),                  # Slack approvals exist
    ("EM-405", "A11", "product_gap", "G5", "nice_to_have", "none"),
    ("EM-406", "A06", "product_gap", "G2", "blocker", "contraction"),
    ("EM-407", "A15", "product_gap", "G1", "workaround", "none"),
    ("EM-408", "A11", "not_actionable", "", "", "none"),
    ("EM-409", "A02", "not_actionable", "", "", "none"),
    ("EM-410", "A08", "enablement", "", "", "none"),                  # scheduling via Deputy integration exists
    ("EM-411", "A19", "not_actionable", "", "", "none"),
    ("EM-412", "A20", "enablement", "", "", "none"),                  # multiple employers exist
    ("EM-413", "A03", "enablement", "", "", "none"),                  # MCP connector exists
    ("CALL-111", "A08", "not_actionable", "", "", "none"),            # conflicting feedback: doesn't need scheduling
    ("CALL-112", "A25", "product_gap", "G10|G9", "blocker", "churn"),  # one call, two atomic signals
    ("CALL-113", "A29", "product_gap", "G9", "blocker", "none"),       # expansion (rollout) at stake
    ("CALL-114", "A27", "product_gap", "G8", "workaround", "none"),
    ("TCK-2014", "A28", "product_gap", "G7", "nice_to_have", "none"),  # low-confidence evidence
    ("TCK-2015", "A99", "enablement", "", "", "none"),                 # unknown account: isolated
    ("TCK-2016", "A21", "product_gap", "G8", "workaround", "none"),
    ("TCK-2017", "A22", "product_gap", "G8", "nice_to_have", "none"),
    ("TCK-2018", "A26", "product_gap", "G10", "workaround", "none"),
    ("TCK-2019", "A21", "product_gap", "G10", "nice_to_have", "none"),
    ("FB-312", "A28", "product_gap", "G8", "nice_to_have", "none"),
    ("FB-313", "A23", "product_gap", "G9", "workaround", "none"),
    ("FB-314", "A30", "product_gap", "G10", "workaround", "none"),
    ("EM-414", "A01", "product_gap", "G3", "blocker", "churn"),       # duplicate of EM-401 (same text)
    ("EM-416", "A27", "enablement", "", "", "none"),                  # Teams approvals exist (similar wording, not G5)
    ("EM-417", "A22", "product_gap", "G8", "workaround", "none"),
    ("CALL-110", "A19", "product_gap", "G7", "workaround", "contraction"),   # incoming batch: the brief's example
    ("TCK-2013", "A05", "product_gap", "G7", "workaround", "none"),   # incoming: asks "is this a bug?" but it's a gap
    ("EM-415", "A19", "product_gap", "G7", "workaround", "none"),     # incoming
]
write("labels.csv", ["source_id", "account_id", "expected_class", "expected_gaps",
                     "expected_severity", "expected_commercial_signal"], labels)
write("labels_gap_names.csv", ["gap_id", "gap_name"], list(GAPS.items()))
print("mock data written to", DATA, "-", len(labels), "items")

# ---------------- Module ARR (what each module contributes to the account's ARR) ----------------
# A downsell (module) risk exposes only that module's ARR, not the whole account.
MODULE_SHARE = {"Core HR": 0.35, "Time Off": 0.08, "Time & Attendance": 0.15, "Payroll": 0.20, "Hiring": 0.08,
                "Performance": 0.07, "Analytics": 0.07}
arr_by_acc = {a[0]: a[4] for a in accounts}
rows = []
for a, pcts in usage_profile.items():
    owned = [m for m, p in zip(modules, pcts) if p > 0]
    tot = sum(MODULE_SHARE[m] for m in owned)
    for m in owned:
        arr = arr_by_acc.get(a)
        rows.append((a, m, round(float(arr) * MODULE_SHARE[m] / tot) if arr not in ("", None) else ""))
write("module_arr.csv", ["account_id", "module", "arr_usd"], rows)

# ---------------- Incoming batch: arrives after the last run ----------------
# The brief's own example: one reporting limitation in a call, a ticket and an email. A19 reports it twice (counted once).
incoming = [
    ("CALL-110", "Call transcript", "A19", "2026-12-08",
     "Dana: How's the board reporting going?\n"
     "Rachel: Our board wants one view every month: overtime hours next to payroll cost, by site. "
     "Bob has both, but we can't put attendance and payroll fields in the same report. "
     "So someone exports both to Excel and joins them by hand.\n"
     "Dana: How long does that take?\n"
     "Rachel: About two days a month, and the numbers never quite match. Our CFO is now asking if we should move "
     "reporting to a BI tool and drop Bob's analytics at renewal."),
    ("TCK-2013", "Support ticket", "A05", "2026-12-04",
     "Report with attendance and payroll fields. I'm trying to build a report with attendance hours and payroll cost "
     "per department, but I can't add fields from both modules to the same report. Is this a bug?"),
    ("EM-415", "Email", "A19", "2026-12-11",
     "Overtime vs payroll cost. Hi Dana, our CFO asks every month for overtime hours next to payroll cost. "
     "We still can't combine attendance and payroll data in one report, so finance rebuilds it in Excel."),
]
write("incoming_batch.csv", ["source_id", "channel", "account_id", "date", "text"], incoming)

# ---------------- CRM: open risk records (several per account possible) ----------------
# scope: account (churn) | module (downsell). outcome: renewal | go_live | adoption | expansion.
risks = [
    ("RSK-501", "A01", "account", "", "renewal", "high", "open", "2026-11-21", "Evaluating HR suites with built-in scheduling"),
    ("RSK-502", "A12", "account", "", "renewal", "high", "open", "2026-12-04", "Evaluating a vendor with native Dutch payroll"),
    ("RSK-503", "A03", "account", "", "renewal", "medium", "open", "2026-11-10", "Champion left; usage declining"),
    ("RSK-504", "A14", "account", "", "renewal", "high", "open", "2026-11-28", "Peak season; rota outside Bob"),
    ("RSK-505", "A05", "module", "Payroll", "renewal", "medium", "open", "2026-12-06", "May drop Payroll Hub"),
    ("RSK-506", "A06", "module", "Payroll", "renewal", "high", "open", "2026-12-10", "Finance wants to drop Payroll Hub"),
    ("RSK-507", "A25", "account", "", "renewal", "medium", "open", "2026-12-01", "HR stack review before renewal"),
]
write("crm_risks.csv", ["risk_id", "account_id", "scope", "module", "outcome", "severity", "status", "created", "note"], risks)

# ---------------- CRM: feature requests linked to feedback records ----------------
write("crm_feature_requests.csv", ["fr_id", "record_id", "title", "status"], [
    ("FR-410", "PFR-1107", "Shift scheduling MVP", "Discovery"),
    ("FR-388", "PFR-1120", "Bob AI in Teams with OAuth", "Planned"),
])

# ---------------- Product decisions already recorded ----------------
write("product_decisions.csv", ["gap_id", "status", "note", "owner", "effort", "target_date"], [
    ("PFR-1120", "Planned", "User-level AI access in Teams is on the H1 2027 roadmap.", "Ryan Carter (PM, Integrations)",
     "2-3 sprints", "2027-06-30"),
])
print("extra files written")
