"""Writes a fictional company handbook (corpus/docs/*.md) and a question set with the exact fact each
answer must contain (corpus/questions.json). The facts are made up, so the model cannot know them
without retrieval: a right answer proves the RAG path worked."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "corpus"

# (doc id, title, [(fact sentence, question, expected substring)])
DOCS = [
    (
        "expenses",
        "Travel and expense policy",
        [
            (
                "Hotel stays are reimbursed up to 185 euros per night in Tier 1 cities and 140 euros elsewhere.",
                "What is the hotel limit per night in a Tier 1 city?",
                "185",
            ),
            (
                "Expense reports must be filed within 21 days of the trip ending.",
                "Within how many days must an expense report be filed?",
                "21",
            ),
            (
                "Business class is allowed only on flights longer than 7 hours.",
                "From what flight length is business class allowed?",
                "7 hours",
            ),
            ("The daily meal allowance is 62 euros.", "What is the daily meal allowance?", "62"),
        ],
    ),
    (
        "security",
        "Information security standard",
        [
            (
                "Laptops lock automatically after 4 minutes without input.",
                "After how many minutes do laptops lock automatically?",
                "4 minutes",
            ),
            (
                "Production access requires a hardware key of type FIDO2 and is granted for 8 hours at a time.",
                "How long is production access granted for?",
                "8 hours",
            ),
            (
                "Security incidents are reported to the channel #sec-oncall within 15 minutes.",
                "Where are security incidents reported?",
                "#sec-oncall",
            ),
            (
                "Passwords for service accounts rotate every 45 days.",
                "How often do service account passwords rotate?",
                "45 days",
            ),
        ],
    ),
    (
        "retention",
        "Data retention schedule",
        [
            (
                "Application logs are kept for 30 days and audit logs for 400 days.",
                "How long are audit logs kept?",
                "400 days",
            ),
            (
                "Customer support tickets are deleted 26 months after closing.",
                "When are support tickets deleted?",
                "26 months",
            ),
            ("Backups of the main database are kept for 35 days.", "How long are database backups kept?", "35 days"),
        ],
    ),
    (
        "oncall",
        "Engineering on-call",
        [
            (
                "A page must be acknowledged within 5 minutes; after that it escalates to the secondary.",
                "How fast must a page be acknowledged?",
                "5 minutes",
            ),
            (
                "On-call engineers receive 210 euros per week of on-call duty.",
                "How much is the on-call allowance per week?",
                "210",
            ),
            (
                "Each rotation is one week, starting Wednesday at 10:00 Berlin time.",
                "When does an on-call rotation start?",
                "Wednesday",
            ),
        ],
    ),
    (
        "leave",
        "Leave policy",
        [
            (
                "Employees get 28 days of paid leave per year plus public holidays.",
                "How many days of paid leave per year?",
                "28",
            ),
            (
                "Up to 5 unused days can be carried into the next year and must be used by March 31.",
                "By when must carried-over leave days be used?",
                "March 31",
            ),
            (
                "Parental leave is 16 weeks at full pay for every parent.",
                "How long is paid parental leave?",
                "16 weeks",
            ),
        ],
    ),
    (
        "hardware",
        "Equipment and laptops",
        [
            (
                "Laptops are replaced every 36 months, or earlier if repair costs more than 400 euros.",
                "How often are laptops replaced?",
                "36 months",
            ),
            ("Each employee may expense one monitor up to 450 euros.", "What is the monitor budget?", "450"),
            (
                "Lost devices must be reported to IT within 24 hours.",
                "How soon must a lost device be reported?",
                "24 hours",
            ),
        ],
    ),
    (
        "ai-use",
        "Use of AI tools",
        [
            (
                "Only the internal AI gateway may be used for company data; public chat tools are forbidden for anything marked Internal or above.",
                "Which AI service may be used for company data?",
                "internal AI gateway",
            ),
            (
                "Each team's monthly token quota is set by the platform team and reviewed every quarter.",
                "How often are team token quotas reviewed?",
                "quarter",
            ),
            (
                "Prompts and answers are logged for 90 days for abuse monitoring.",
                "How long are prompts and answers logged?",
                "90 days",
            ),
        ],
    ),
    (
        "deploys",
        "Release process",
        [
            (
                "Production deploys are frozen from December 20 to January 3.",
                "When is the deploy freeze?",
                "December 20",
            ),
            (
                "Every change needs one approving review and a green pipeline.",
                "How many approving reviews does a change need?",
                "one",
            ),
            (
                "Hotfixes may skip the staging soak of 2 hours, never the review.",
                "How long is the staging soak?",
                "2 hours",
            ),
        ],
    ),
    (
        "remote",
        "Remote work",
        [
            (
                "Employees may work from another EU country for up to 60 days a year.",
                "How many days a year can you work from another EU country?",
                "60",
            ),
            ("The home office stipend is 35 euros per month.", "What is the monthly home office stipend?", "35"),
        ],
    ),
    (
        "training",
        "Learning budget",
        [
            (
                "Each employee has a learning budget of 1,500 euros per year.",
                "What is the yearly learning budget?",
                "1,500",
            ),
            (
                "Conference trips count against the learning budget only for the ticket, not travel.",
                "Does conference travel count against the learning budget?",
                "not travel",
            ),
        ],
    ),
    (
        "procurement",
        "Buying software",
        [
            (
                "Software above 5,000 euros a year needs a security review before purchase.",
                "Above what yearly cost does software need a security review?",
                "5,000",
            ),
            (
                "Free trials longer than 30 days must be registered with procurement.",
                "Trials longer than how many days must be registered?",
                "30 days",
            ),
        ],
    ),
    (
        "incidents",
        "Incident management",
        [
            (
                "A severity 1 incident gets a status page update every 30 minutes.",
                "How often is the status page updated in a severity 1 incident?",
                "30 minutes",
            ),
            (
                "Postmortems are due within 5 working days and are blameless.",
                "When are postmortems due?",
                "5 working days",
            ),
        ],
    ),
]

FILLER = (
    "This policy applies to all employees and contractors of Northwind Labs. Questions go to the owner named "
    "in the header. Exceptions need written approval from a director and are reviewed once a year. "
)


def main() -> None:
    (ROOT / "docs").mkdir(parents=True, exist_ok=True)
    questions = []
    for doc_id, title, facts in DOCS:
        body = [f"# {title}", "", f"Owner: {doc_id.title()} team. Last review: 2026-10-01.", "", FILLER, ""]
        for i, (fact, q, expect) in enumerate(facts):
            body += [f"## Section {i + 1}", "", fact, "", FILLER, ""]
            questions.append({"question": q, "doc": doc_id, "expect": expect})
        (ROOT / "docs" / f"{doc_id}.md").write_text("\n".join(body), encoding="utf-8")
    (ROOT / "questions.json").write_text(json.dumps(questions, indent=1), encoding="utf-8")
    print(f"{len(DOCS)} documents, {len(questions)} questions")


if __name__ == "__main__":
    main()
