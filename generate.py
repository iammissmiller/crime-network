"""Generate the fictional datasets for criminal network analysis."""
import argparse
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path

SEED = 42  # same seed -> same data on every run
N_PEOPLE = 500
N_GROUPS = 4
N_CALLS = 100_000
N_TRANSACTIONS = 20_000
N_FIRS = 2_000
N_SURVEILLANCE = 300
N_SOCIAL_POSTS = 500
N_HISTORY = 120
N_INTELLIGENCE = 100
SOURCE_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
VEHICLE_STATES = ("DL", "MH", "GJ", "RJ", "UP", "KL", "TS", "PB", "HR")
ORGANISATIONS = ("Silver Oak Traders", "Blue River Logistics", "Meadow Couriers")
CALL_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
CALL_COLUMNS = ("call_id", "caller_phone", "callee_phone", "timestamp", "duration_seconds")
DATA = Path(__file__).parent / "data"

TRANSACTION_START = datetime(2026, 1, 1, tzinfo=timezone.utc)
TRANSACTION_COLUMNS = (
    "transaction_id", "from_account", "to_account", "timestamp", "amount_inr",
)

FIRST = ["Aarav", "Aditi", "Amit", "Anil", "Anjali", "Arjun", "Deepak", "Farhan",
         "Gurpreet", "Imran", "Kavita", "Kiran", "Lakshmi", "Manoj", "Meena",
         "Neha", "Nitin", "Pooja", "Priya", "Rahul", "Ravi", "Sana", "Sanjay",
         "Suresh", "Sunita", "Vikram", "Vinod", "Yusuf"]
LAST = ["Ali", "Bose", "Das", "Gupta", "Iyer", "Joshi", "Khan", "Kumar", "Mehta",
        "Menon", "Nair", "Patel", "Rao", "Reddy", "Sharma", "Sheikh", "Singh",
        "Verma", "Yadav"]
CITIES = ["Delhi", "Mumbai", "Pune", "Jaipur", "Surat", "Lucknow", "Kochi",
          "Hyderabad", "Ludhiana", "Gurugram"]


def make_people(rng):
    # sample() never repeats, so every phone and account is unique
    phones = rng.sample(range(100000), N_PEOPLE)
    accounts = rng.sample(range(10**11, 10**12), N_PEOPLE)
    return [
        {
            "person_id": f"P{i + 1:04d}",
            # Names CAN repeat: this tests entity resolution later
            "name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
            "phone": f"90000{phones[i]:05d}",
            "account": str(accounts[i]),
            "city": rng.choice(CITIES),
        }
        for i in range(N_PEOPLE)
    ]


def plant_groups(rng, people, seed=SEED):
    """Pick hidden groups and one middleman. This is the answer key."""
    ids = [p["person_id"] for p in people]
    rng.shuffle(ids)

    groups = {}
    start = 0
    for g in range(N_GROUPS):
        size = rng.randint(8, 12)
        groups[f"G{g + 1}"] = sorted(ids[start:start + size])
        start += size

    # The middleman belongs to no group but will connect two of them
    middleman = {"person_id": ids[start], "connects": ["G1", "G2"]}
    return {"seed": seed, "groups": groups, "middleman": middleman}


def write_calls(rng, people, truth, count, path):
    phones = {p["person_id"]: p["phone"] for p in people}
    groups = truth["groups"]
    middleman = truth["middleman"]
    members = sorted(person_id for group in groups.values() for person_id in group)
    ordinary = sorted(phones.keys() - set(members) - {middleman["person_id"]})
    delivery, volunteer = rng.sample(ordinary, 2)
    background_people = sorted(phones.keys() - {delivery, volunteer, middleman["person_id"]})

    contacts = [rng.sample(groups[group_id], 6) for group_id in middleman["connects"]]
    bridge_contacts = [person_id for group in contacts for person_id in group]
    volunteer_contacts = [
        person_id for group_id in middleman["connects"]
        for person_id in rng.sample(groups[group_id], 6)
    ]
    delivery_contacts = rng.sample(background_people, min(180, count // 6))

    middleman["contact_ids"] = bridge_contacts
    truth["innocent_connector"] = {
        "person_id": volunteer, "role": "community volunteer",
        "contact_ids": volunteer_contacts,
    }
    truth["high_volume_caller"] = {
        "person_id": delivery, "role": "delivery agent", "contact_ids": delivery_contacts,
    }

    within_group = [pair for group in groups.values() for pair in combinations(group, 2)]
    # Random contacts drawn from a stable pool. Group members can have ordinary contacts.
    background = rng.sample(list(combinations(background_people, 2)), 4_000)
    calls = [
        (*pair, None) for pair in rng.choices(within_group, k=count * 35 // 100)
    ]
    calls.extend((middleman["person_id"], person_id, None) for person_id in bridge_contacts)
    calls.extend((volunteer, person_id, None) for person_id in volunteer_contacts)
    calls.extend((delivery, person_id, None) for person_id in delivery_contacts)
    calls.extend(
        (delivery, person_id, None)
        for person_id in rng.sample(delivery_contacts, len(delivery_contacts) // 2)
    )
    for connector, people_contacted in (
        (middleman["person_id"], bridge_contacts), (volunteer, volunteer_contacts)
    ):
        repeats = min(count // 500, 120)
        calls.extend((connector, p, None) for p in rng.choices(people_contacted, k=repeats))

    incident_id = "SYN-INC-00001"
    incident_at = CALL_START + timedelta(days=15, hours=12)
    # Two similar bursts: only the first happens just before a logged incident.
    innocent_at = CALL_START + timedelta(days=22, hours=19)
    burst_count = min(80, max(4, count // 250))
    burst_rows = {}
    for label, group_id, window_end in (
        ("call_burst", "G3", incident_at), ("innocent_burst", "G4", innocent_at)
    ):
        pairs = list(combinations(groups[group_id], 2))
        for _ in range(burst_count):
            caller, callee = rng.choice(pairs)
            when = window_end - timedelta(seconds=rng.randint(1, 30 * 60))
            burst_rows[len(calls)] = label
            calls.append((caller, callee, when))

    background_count = count - len(calls)
    missing_count = max(1, background_count // 20)
    background_calls = rng.choices(background, k=background_count + missing_count)
    omitted = set(rng.sample(range(len(background_calls)), missing_count))
    omitted_rows = {len(calls) + index for index in omitted}
    calls.extend((caller, callee, None) for caller, callee in background_calls)

    # Shuffle before numbering, then omit sampled rows to leave realistic gaps in the export.
    order = list(range(len(calls)))
    rng.shuffle(order)
    missing_ids = []
    burst_ids = {"call_burst": [], "innocent_burst": []}
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(CALL_COLUMNS)
        for index, source_index in enumerate(order, start=1):
            call_id = f"C{index:06d}"
            if source_index in omitted_rows:
                missing_ids.append(call_id)
                continue
            caller, callee, timestamp = calls[source_index]
            if rng.getrandbits(1):
                caller, callee = callee, caller
            if timestamp is None:
                timestamp = CALL_START + timedelta(seconds=rng.randrange(30 * 24 * 60 * 60))
            if source_index in burst_rows:
                burst_ids[burst_rows[source_index]].append(call_id)
            writer.writerow((
                call_id, phones[caller], phones[callee],
                timestamp.isoformat(timespec="seconds"), rng.randint(5, 600),
            ))

    incident = {
        "incident_id": incident_id, "timestamp": incident_at.isoformat(timespec="seconds"),
        "location": rng.choice(CITIES), "description": "Fictional incident logged in the case register.",
    }
    write_source_csv(path.with_name("incidents.csv"), tuple(incident), [incident])
    truth["call_burst"] = {
        "incident_id": incident_id, "group_id": "G3", "window_minutes": 30,
        "call_ids": burst_ids["call_burst"],
    }
    truth["innocent_burst"] = {
        "group_id": "G4", "window_minutes": 30,
        "call_ids": burst_ids["innocent_burst"],
    }
    truth["missing_background_call_ids"] = missing_ids


def make_cycle(rng, participants, amounts, gap):
    """Create three transfers that return to the starting account."""
    start = TRANSACTION_START + timedelta(days=rng.randrange(1, 24))
    accounts = [person["account"] for person in participants]
    return [
        (start + index * gap, accounts[index], accounts[(index + 1) % 3], amount)
        for index, amount in enumerate(amounts)
    ]


def write_transactions(rng, people, truth, count, path):
    accounts = [person["account"] for person in people]
    people_by_id = {person["person_id"]: person for person in people}
    group_members = {person_id for group in truth["groups"].values() for person_id in group}
    ordinary = [
        person for person in people
        if person["person_id"] not in group_members
        and person["person_id"] != truth["middleman"]["person_id"]
    ]
    planted = rng.sample(truth["groups"]["G1"], 3)
    friends = rng.sample(ordinary, 3)
    planted_cycle = make_cycle(
        rng, [people_by_id[person_id] for person_id in planted],
        [48_000, 47_800, 47_600], timedelta(minutes=20),
    )
    friends_cycle = make_cycle(rng, friends, [36_000, 35_800, 35_600], timedelta(minutes=24))

    # The label is kept in the answer key; every transfer has the same CSV columns.
    transfers = [(transfer, "planted_cycle") for transfer in planted_cycle]
    transfers.extend((transfer, "friends_cycle") for transfer in friends_cycle)
    for _ in range(count - len(transfers)):
        sender, receiver = rng.sample(accounts, 2)
        timestamp = TRANSACTION_START + timedelta(seconds=rng.randrange(30 * 24 * 60 * 60))
        amount = rng.randint(100, 60_000)
        transfers.append(((timestamp, sender, receiver, amount), None))

    cycles = {
        "planted_cycle": {"person_ids": planted, "transaction_ids": []},
        "friends_cycle": {
            "person_ids": [person["person_id"] for person in friends],
            "transaction_ids": [],
        },
    }
    transfers.sort(key=lambda entry: entry[0][0])
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(TRANSACTION_COLUMNS)
        for index, ((timestamp, sender, receiver, amount), label) in enumerate(transfers, 1):
            transaction_id = f"T{index:06d}"
            writer.writerow((
                transaction_id, sender, receiver, timestamp.isoformat(timespec="seconds"), amount,
            ))
            if label is not None:
                cycles[label]["transaction_ids"].append(transaction_id)
    truth["transaction_cycles"] = cycles


def misspell(rng, name):
    """Drop one interior first-name letter in roughly one name in ten."""
    if rng.random() >= 0.10:
        return name
    first, last = name.split()
    letter = rng.randrange(1, len(first) - 1)
    return f"{first[:letter]}{first[letter + 1:]} {last}"


def make_fir(rng, person, index, vehicles):
    """Render one report and label the entities actually mentioned in its text."""
    name = misspell(rng, person["name"])

    city = person["city"]
    expected = [["PERSON", name], ["LOCATION", city]]
    kind = (index - 1) % 4
    if kind == 0:
        phone = person["phone"]
        shown = rng.choice((phone, f"+91 {phone[:5]}-{phone[5:]}", f"{phone[:5]} {phone[5:]}"))
        text = f"{name} filed a complaint in {city}. The report lists mobile number {shown}."
        expected.append(["PHONE", phone])
    elif kind == 1:
        account = person["account"]
        cue = rng.choice(("account no.", "A/c", "account number:"))
        text = f"{name} reported an unexpected debit in {city}. The statement lists {cue} {account}."
        expected.append(["ACCOUNT", account])
    else:
        registration = vehicles[person["person_id"]]
        shown = rng.choice(("", " ", "-")).join(registration)
        if kind == 2:
            text = f"{name} gave a statement in {city}. The witness noted the person's vehicle registration {shown}."
        else:
            organisation = rng.choice(ORGANISATIONS)
            text = (
                f"{name} reported a delayed delivery in {city}. "
                f"Their vehicle, registration {shown}, appeared in a delivery log from {organisation}."
            )
            expected.append(["ORG", organisation])
        expected.append(["VEHICLE", "".join(registration)])

    return {"id": f"SYN-FIR-{index:05d}", "text": text}, expected, name


def write_firs(rng, people, truth, count, directory, vehicles):
    reports = []
    answers = []
    person_mentions = {}
    for index in range(1, count + 1):
        person = rng.choice(people)
        report, expected, name = make_fir(rng, person, index, vehicles)
        reports.append(report)
        answers.append({"id": report["id"], "expected": expected})
        person_mentions[report["id"]] = {
            "person_id": person["person_id"], "text": name,
        }

    for filename, records in (
        ("synthetic_firs.json", reports),
        ("synthetic_fir_answers.json", answers),
    ):
        (directory / filename).write_text(json.dumps(records, indent=2), encoding="utf-8")
    truth["fir_person_mentions"] = person_mentions


def source_timestamp(rng):
    return (SOURCE_START + timedelta(minutes=rng.randrange(30 * 24 * 60))).isoformat(
        timespec="seconds"
    )


def write_source_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def write_surveillance(rng, people, matches, directory, groups, vehicles):
    rows = []
    by_id = {person["person_id"]: person for person in people}
    group_people = [[by_id[person_id] for person_id in group] for group in groups.values()]
    # One row in five shares a group; chosen at random so record IDs reveal nothing.
    group_rows = set(rng.sample(range(1, N_SURVEILLANCE + 1), N_SURVEILLANCE // 5))
    for index in range(1, N_SURVEILLANCE + 1):
        candidates = rng.choice(group_people) if index in group_rows else people
        subject, companion = rng.sample(candidates, 2)
        record_id = f"SYN-SURV-{index:05d}"
        rows.append({
            "record_id": record_id,
            "timestamp": source_timestamp(rng),
            "location": subject["city"],
            "subject_name": misspell(rng, subject["name"]),
            "companion_name": misspell(rng, companion["name"]),
            "vehicle_registration": "-".join(vehicles[subject["person_id"]]),
            "observation": "Both names were recorded in the same observation.",
        })
        matches[record_id] = {
            "subject_name": subject["person_id"],
            "companion_name": companion["person_id"],
        }
    columns = ("record_id", "timestamp", "location", "subject_name", "companion_name",
               "vehicle_registration", "observation")
    write_source_csv(directory / "surveillance.csv", columns, rows)


def write_social_posts(rng, people, matches, directory):
    handles = dict(zip(
        (person["person_id"] for person in people),
        rng.sample(range(100_000, 1_000_000), len(people)),
    ))
    rows = []
    for index in range(1, N_SOCIAL_POSTS + 1):
        author = rng.choice(people)
        activity = rng.choice(("Attended a market", "Visited a friend", "Went to a community event"))
        record_id = f"SYN-SOC-{index:05d}"
        rows.append({
            "record_id": record_id,
            "timestamp": source_timestamp(rng),
            "handle": f"fictional_{handles[author['person_id']]}",
            "display_name": misspell(rng, author["name"]),
            "location": author["city"],
            "text": f"{activity} in {author['city']}.",
        })
        matches[record_id] = {"display_name": author["person_id"]}
    columns = ("record_id", "timestamp", "handle", "display_name", "location", "text")
    write_source_csv(directory / "social_media.csv", columns, rows)


def write_history(rng, people, matches, directory):
    rows = []
    for index, person in enumerate(rng.sample(people, N_HISTORY), 1):
        record_id = f"SYN-HIST-{index:05d}"
        case_date = (SOURCE_START - timedelta(days=rng.randint(31, 1_095))).date()
        rows.append({
            "record_id": record_id,
            "case_date": case_date.strftime("%Y/%m/%d") if index % 2 else case_date.isoformat(),
            "name": misspell(rng, person["name"]),
            "location": person["city"],
            "case_type": rng.choice(("theft", "fraud", "property damage")),
            "case_status": rng.choice(("open", "dismissed", "closed")),
        })
        matches[record_id] = {"name": person["person_id"]}
    columns = ("record_id", "case_date", "name", "location", "case_type", "case_status")
    write_source_csv(directory / "criminal_history.csv", columns, rows)


def write_intelligence(rng, people, matches, directory):
    reports = []
    for index in range(1, N_INTELLIGENCE + 1):
        person = rng.choice(people)
        record_id = f"SYN-INT-{index:05d}"
        if index % 2:
            detail = f"The source supplied mobile number {person['phone']}."
        else:
            detail = "The source supplied no contact number."
        text = (
            f"A source mentioned {misspell(rng, person['name'])} in {person['city']}. "
            f"{detail} The report is pending corroboration."
        )
        reports.append({"id": record_id, "text": text})
        matches[record_id] = {"person_mention": person["person_id"]}
    (directory / "intelligence_reports.json").write_text(
        json.dumps(reports, indent=2), encoding="utf-8"
    )


def write_additional_sources(seed, people, truth, directory, vehicles):
    matches = {}
    write_surveillance(
        random.Random(f"surveillance:{seed}"), people, matches, directory, truth["groups"], vehicles
    )
    for name, writer in (
        ("social_media", write_social_posts),
        ("criminal_history", write_history),
        ("intelligence", write_intelligence),
    ):
        writer(random.Random(f"{name}:{seed}"), people, matches, directory)
    truth["additional_source_person_matches"] = matches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--calls", type=int, default=N_CALLS)
    parser.add_argument("--transactions", type=int, default=N_TRANSACTIONS)
    parser.add_argument("--firs", type=int, default=N_FIRS)
    args = parser.parse_args()
    if args.calls < 100:
        parser.error("--calls must be at least 100 to hold all planted call patterns")

    if args.transactions < 6:
        parser.error("--transactions must be at least 6 to include both cycles")

    if args.firs < 1:
        parser.error("--firs must be at least 1")

    rng = random.Random(args.seed)
    people = make_people(rng)
    truth = plant_groups(rng, people, args.seed)

    vehicle_rng = random.Random(f"vehicles:{args.seed}")
    numbers = vehicle_rng.sample(range(10_000), len(people))  # unrelated to person ID
    vehicles = {
        person["person_id"]: (
            vehicle_rng.choice(VEHICLE_STATES), f"{vehicle_rng.randint(1, 49):02d}",
            "ZX", f"{number:04d}",
        )
        for person, number in zip(people, numbers)
    }
    # people.csv is the registry: who holds each phone, account and vehicle.
    for person in people:
        person["vehicle"] = "".join(vehicles[person["person_id"]])

    DATA.mkdir(exist_ok=True)
    with open(DATA / "people.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=people[0].keys())
        writer.writeheader()
        writer.writerows(people)
    write_calls(rng, people, truth, args.calls, DATA / "calls.csv")
    # Use a separate RNG so changing the call count leaves transactions reproducible.
    transaction_rng = random.Random(f"transactions:{args.seed}")
    write_transactions(
        transaction_rng, people, truth, args.transactions, DATA / "transactions.csv"
    )
    fir_rng = random.Random(f"firs:{args.seed}")
    write_firs(fir_rng, people, truth, args.firs, DATA, vehicles)
    write_additional_sources(args.seed, people, truth, DATA, vehicles)
    # Kept separate: analysis code must never read this file
    (DATA / "ground_truth.json").write_text(
        json.dumps(truth, indent=2), encoding="utf-8")

    names = [p["name"] for p in people]
    print(f"People: {len(people)}")
    print(f"Distinct names: {len(set(names))}")
    print(f"Group sizes: {[len(m) for m in truth['groups'].values()]}")
    print(f"Calls: {args.calls:,}")
    print("Incidents: 1")
    print(f"Transactions: {args.transactions:,}")
    print(f"FIRs: {args.firs:,}")
    print(f"Surveillance observations: {N_SURVEILLANCE:,}")
    print(f"Social media posts: {N_SOCIAL_POSTS:,}")
    print(f"Criminal history entries: {N_HISTORY:,}")
    print(f"Intelligence reports: {N_INTELLIGENCE:,}")
    print(f"Middleman: {truth['middleman']['person_id']}")


if __name__ == "__main__":
    main()
