"""Load the fictional registry and optional call and transfer records into Neo4j."""

import argparse
import csv
import json
from datetime import datetime
from getpass import getpass
from os import getenv
from pathlib import Path


FIELDS = ("person_id", "name", "city", "phone", "account", "vehicle")
IDENTIFIERS = ("person_id", "phone", "account", "vehicle")
SCHEMA = (
    ("person_id_unique", "Person", "person_id"),
    ("phone_number_unique", "Phone", "number"),
    ("account_number_unique", "Account", "number"),
    ("vehicle_registration_unique", "Vehicle", "registration"),
)
LOAD_PEOPLE = """
UNWIND $people AS row
MERGE (person:Person {person_id: row.person_id})
SET person.name = row.name, person.city = row.city
MERGE (phone:Phone {number: row.phone})
MERGE (account:Account {number: row.account})
MERGE (vehicle:Vehicle {registration: row.vehicle})
MERGE (person)-[owns_phone:OWNS]->(phone)
MERGE (person)-[owns_account:OWNS]->(account)
MERGE (person)-[owns_vehicle:OWNS]->(vehicle)
SET owns_phone.source_file = $source_file, owns_phone.source_record_id = row.person_id,
    owns_account.source_file = $source_file, owns_account.source_record_id = row.person_id,
    owns_vehicle.source_file = $source_file, owns_vehicle.source_record_id = row.person_id
RETURN count(*) AS people
"""
COUNTS = """
CALL () { MATCH (:Person) RETURN count(*) AS people }
CALL () { MATCH (:Phone) RETURN count(*) AS phones }
CALL () { MATCH (:Account) RETURN count(*) AS accounts }
CALL () { MATCH (:Vehicle) RETURN count(*) AS vehicles }
CALL () { MATCH (:Person)-[:OWNS]->() RETURN count(*) AS owns }
RETURN people, phones, accounts, vehicles, owns
"""


LOAD_CALLS = """
UNWIND $rows AS row
MATCH (caller:Phone {number: row.caller_phone})
MATCH (callee:Phone {number: row.callee_phone})
MERGE (caller)-[event:CALLED {call_id: row.call_id}]->(callee)
SET event.timestamp = datetime(row.timestamp), event.duration_seconds = row.duration_seconds,
    event.source_file = $source_file, event.source_record_id = row.call_id
RETURN count(*) AS loaded
"""
LOAD_TRANSFERS = """
UNWIND $rows AS row
MATCH (sender:Account {number: row.from_account})
MATCH (recipient:Account {number: row.to_account})
MERGE (sender)-[event:TRANSFERRED {transaction_id: row.transaction_id}]->(recipient)
SET event.timestamp = datetime(row.timestamp), event.amount_inr = row.amount_inr,
    event.source_file = $source_file, event.source_record_id = row.transaction_id
RETURN count(*) AS loaded
"""
EVENT_COUNTS = """
CALL () { MATCH ()-[:CALLED]->() RETURN count(*) AS calls }
CALL () { MATCH ()-[:TRANSFERRED]->() RETURN count(*) AS transfers }
RETURN calls, transfers
"""
EVENT_SOURCES = (
    ("calls.csv", "call_id", ("caller_phone", "callee_phone"), "phone",
     "duration_seconds", LOAD_CALLS),
    ("transactions.csv", "transaction_id", ("from_account", "to_account"), "account",
     "amount_inr", LOAD_TRANSFERS),
)
BATCH_SIZE = 2_000


RECORD_SOURCES = {
    "fir": "synthetic_firs.json",
    "intelligence": "intelligence_reports.json",
    "surveillance": "surveillance.csv",
    "social_media": "social_media.csv",
    "criminal_history": "criminal_history.csv",
}
LOAD_MATCHES = """
UNWIND $rows AS row
MATCH (person:Person {person_id: row.person_id})
MERGE (record:Record {record_key: row.record_key})
SET record.record_id = row.record_id, record.source = row.source,
    record.source_file = row.source_file
MERGE (person)-[mention:MENTIONED_IN {mention_key: row.mention_key}]->(record)
SET mention.source_file = row.source_file, mention.source_record_id = row.record_id,
    mention.field = row.field, mention.observed_name = row.name,
    mention.match_reason = row.reason, mention.imported_from = $source_file
RETURN count(*) AS loaded
"""
REMOVE_STALE_MATCHES = """
MATCH (person:Person)-[mention:MENTIONED_IN {imported_from: $source_file}]->(:Record)
WHERE NOT mention.mention_key IN $mention_keys
DELETE mention
"""
MATCH_COUNTS = """
MATCH (:Person)-[mention:MENTIONED_IN {imported_from: $source_file}]->(record:Record)
RETURN count(DISTINCT record) AS records, count(mention) AS mentions
"""


def read_people(path):
    seen = {field: set() for field in IDENTIFIERS}
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        missing = set(FIELDS) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
        for index, record in enumerate(reader, start=2):
            row = {field: (record[field] or "").strip() for field in FIELDS}
            for field, value in row.items():
                if not value:
                    raise ValueError(f"{path}:{index}: empty {field}")
            for field, values in seen.items():
                if row[field] in values:
                    raise ValueError(f"{path}:{index}: duplicate {field} {row[field]}")
                values.add(row[field])
            rows.append(row)
    if not rows:
        raise ValueError(f"{path} contains no people")
    return rows


def load_registry(tx, people, source_file):
    return tx.run(LOAD_PEOPLE, people=people, source_file=source_file).single(strict=True)["people"]


def read_events(path, id_field, endpoints, valid_identifiers, number_field):
    fields = (id_field, *endpoints, "timestamp", number_field)
    seen = set()
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        missing = set(fields) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
        for index, record in enumerate(reader, 2):
            row = {field: (record[field] or "").strip() for field in fields}
            try:
                if not row[id_field] or row[id_field] in seen:
                    raise ValueError(f"empty or duplicate {id_field}: {row[id_field]!r}")
                for field in endpoints:
                    if row[field] not in valid_identifiers:
                        raise ValueError(f"unknown {field}: {row[field]!r}")
                timestamp = datetime.fromisoformat(row["timestamp"])
                if timestamp.utcoffset() is None:
                    raise ValueError("timestamp must include a UTC offset")
                row["timestamp"] = timestamp.isoformat()
                row[number_field] = int(row[number_field])
                if row[number_field] <= 0:
                    raise ValueError(f"{number_field} must be positive")
            except ValueError as error:
                raise ValueError(f"{path}:{index}: {error}") from error
            seen.add(row[id_field])
            rows.append(row)
    if not rows:
        raise ValueError(f"{path} contains no events")
    return rows


def read_matches(path, valid_people):
    source_ids = {}
    for source, filename in RECORD_SOURCES.items():
        record_path = path.with_name(filename)
        if record_path.suffix == ".json":
            records = json.loads(record_path.read_text(encoding="utf-8"))
            source_ids[source] = {record["id"] for record in records}
        else:
            with record_path.open(newline="", encoding="utf-8-sig") as f:
                source_ids[source] = {row["record_id"] for row in csv.DictReader(f)}

    decisions = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(decisions, list) or not decisions:
        raise ValueError(f"{path} must contain a nonempty list of decisions")

    matched = {}
    for index, row in enumerate(decisions, 1):
        outcome = row["decision"]
        if outcome in {"review", "unmatched"}:
            continue
        if outcome != "matched":
            raise ValueError(f"{path}: decision {index} has unknown status {outcome!r}")
        source, record_id, field, name, person_id, reason = (
            row[key] for key in ("source", "record_id", "field", "name", "person_id", "reason")
        )
        if any(not isinstance(value, str) or not value.strip()
               for value in (source, record_id, field, name, person_id, reason)):
            raise ValueError(f"{path}: decision {index} has invalid match fields")
        if person_id not in valid_people or record_id not in source_ids.get(source, ()):
            raise ValueError(f"{path}: decision {index} refers to an unknown person or record")
        record_key = f"{source}:{record_id}"
        mention_key = json.dumps((record_key, field, name, person_id), ensure_ascii=False)
        matched.setdefault(mention_key, {
            "record_key": record_key, "mention_key": mention_key, "person_id": person_id,
            "source": source, "record_id": record_id, "source_file": RECORD_SOURCES[source],
            "field": field, "name": name, "reason": reason,
        })
    return list(matched.values())


def sync_matches(tx, filename, rows):
    for offset in range(0, len(rows), BATCH_SIZE):
        batch = rows[offset:offset + BATCH_SIZE]
        result = tx.run(LOAD_MATCHES, rows=batch, source_file=filename).single(strict=True)
        if result["loaded"] != len(batch):
            raise ValueError(f"Neo4j did not resolve every person in {filename}")
    tx.run(
        REMOVE_STALE_MATCHES, source_file=filename,
        mention_keys=[row["mention_key"] for row in rows],
    ).consume()


def load_dataset(tx, people, registry_file, events):
    loaded = load_registry(tx, people, registry_file)
    for filename, query, rows in events:
        for offset in range(0, len(rows), BATCH_SIZE):
            batch = rows[offset:offset + BATCH_SIZE]
            result = tx.run(query, rows=batch, source_file=filename).single(strict=True)
            if result["loaded"] != len(batch):
                raise ValueError(f"Neo4j did not resolve every endpoint in {filename}")
    return loaded


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--people", type=Path, default=Path(__file__).parent / "data" / "people.csv")
    parser.add_argument("--uri", default="bolt://localhost:7687")
    parser.add_argument("--database", default="neo4j")
    parser.add_argument("--user", default="neo4j")
    parser.add_argument("--matches", action="store_true", help="load accepted decisions from matches.json")
    parser.add_argument(
        "--events", action="store_true", help="also load calls.csv and transactions.csv beside people.csv"
    )
    args = parser.parse_args()
    try:
        people = read_people(args.people)
        events = []
        if args.events:
            for filename, id_field, endpoints, registry_field, number_field, query in EVENT_SOURCES:
                identifiers = {row[registry_field] for row in people}
                rows = read_events(
                    args.people.with_name(filename), id_field, endpoints, identifiers, number_field
                )
                events.append((filename, query, rows))
        matches_path = args.people.with_name("matches.json")
        if args.matches:
            matches = read_matches(matches_path, {row["person_id"] for row in people})
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.error(str(error))

    from neo4j import GraphDatabase

    password = getenv("NEO4J_PASSWORD") or getpass("Neo4j password: ")
    with GraphDatabase.driver(args.uri, auth=(args.user, password)) as driver:
        with driver.session(database=args.database) as session:
            for name, label, prop in SCHEMA:
                session.run(
                    f"CREATE CONSTRAINT {name} IF NOT EXISTS "
                    f"FOR (node:{label}) REQUIRE node.{prop} IS UNIQUE"
                ).consume()
            if args.matches:
                session.run(
                    "CREATE CONSTRAINT record_key_unique IF NOT EXISTS "
                    "FOR (record:Record) REQUIRE record.record_key IS UNIQUE"
                ).consume()
            loaded = session.execute_write(load_dataset, people, args.people.name, events)
            if args.matches:
                session.execute_write(sync_matches, matches_path.name, matches)
                match_totals = session.run(MATCH_COUNTS, source_file=matches_path.name).single(strict=True)
            totals = session.run(COUNTS).single(strict=True)
            if events:
                event_totals = session.run(EVENT_COUNTS).single(strict=True)

    print(f"Registry rows loaded: {loaded}")
    for label, key in (
        ("People", "people"), ("Phones", "phones"), ("Accounts", "accounts"),
        ("Vehicles", "vehicles"), ("OWNS relationships", "owns"),
    ):
        print(f"{label}: {totals[key]}")

    if events:
        print(f"CALLED relationships: {event_totals['calls']}")
        print(f"TRANSFERRED relationships: {event_totals['transfers']}")

    if args.matches:
        print(f"Records with accepted matches: {match_totals['records']}")
        print(f"MENTIONED_IN relationships: {match_totals['mentions']}")


if __name__ == "__main__":
    main()
