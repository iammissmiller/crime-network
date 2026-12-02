# AI-Powered Criminal Network Analysis System

Minor project based on problem statement 26189. The project uses fictional data and is implemented through **Stage 7 — Case Linking**, with an investigation web app in Stage 6.

The pipeline extracts entities from FIRs and intelligence reports, matches mentions to a fictional registry, loads records and accepted matches into Neo4j, and produces rankings and pattern flags with source record IDs.

## 1. Get the project and set up Python

This guide supports Windows, macOS, and Linux. Install **Python 3.12**. For the full graph pipeline, you also need a running Neo4j instance. The Docker setup below works across all three platforms, and the CSV-only analysis can run without Neo4j.

Clone the repository or extract its ZIP. Open a terminal in the repository root, where `generate.py`, `extract.py`, and `load_graph.py` are located:

```sh
git clone https://github.com/iammissmiller/crime-network.git
cd crime-network
```

**Windows PowerShell**

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS or Linux (Bash or Zsh)**

```sh
python3.12 -m venv venv
source venv/bin/activate
```

Run the remaining commands from the repository root with this environment active. On Windows, if PowerShell blocks activation, substitute `.\venv\Scripts\python.exe` for `python` in the commands below.

```sh
python -m pip install "spacy>=3.8,<3.9" rapidfuzz neo4j
python -m spacy download en_core_web_lg
```

## 2. Generate the Stage 2 data

```sh
python generate.py --seed 42
```

This generates 11 files under `data/`, including the registry, calls, transactions, incident, FIRs, surveillance, social media, criminal history, intelligence reports, and evaluation inputs. Seed 42 produces **500 people, 100,000 calls, 20,000 transfers, and 2,000 FIRs**. Keep this seed for the reference results below.

## 3. Run Stage 1 extraction on the generated reports

Both extraction runs write to the same root-level `entities.json`. Wait for each command to print its save message before copying its output. If extraction errors, stop there and fix the error before proceeding.

Extract and preserve the FIR results, then score them:

```sh
python extract.py data/synthetic_firs.json
python -c "from shutil import copyfile; copyfile('entities.json', 'data/fir_entities.json')"
python evaluate.py data/synthetic_fir_answers.json data/fir_entities.json
```

Extract and preserve the intelligence results:

```sh
python extract.py data/intelligence_reports.json
python -c "from shutil import copyfile; copyfile('entities.json', 'data/intelligence_entities.json')"
```

The FIR evaluation prints precision, recall, and F1. The generated FIRs are a synthetic extraction benchmark. The two input files for the Stage 3 matcher are now `data/fir_entities.json` and `data/intelligence_entities.json`.

## 4. Run Stage 3 entity matching

```sh
python match.py
python score_matching.py
```

`match.py` writes `data/matches.json`. Each decision identifies its source and carries the observed name, outcome, and reason. Review and unmatched outcomes remain available for inspection. `score_matching.py` uses the answer key to report correct matches, wrong matches, review cases, and misses alongside exact-name baselines.

## 5. Start Neo4j for Stage 4

The project was verified with **Neo4j Community 2026.10.2**. Use an existing local instance, or choose one of these setups:

- **Docker.** Start Docker Desktop on Windows or macOS, or Docker Engine on Linux. Run the following single-line command. It publishes Bolt and HTTP on the local machine and saves the database in a named volume. For an existing container with this name, run `docker start crime-network-neo4j`.

  ```sh
  docker run --name crime-network-neo4j -d -p 127.0.0.1:7474:7474 -p 127.0.0.1:7687:7687 -v crime-network-neo4j-data:/data neo4j:2026.10.2
  docker logs --follow crime-network-neo4j
  ```

  Wait for `Started.`. You can press Ctrl+C to exit the log viewer while the container continues to run. See the [Neo4j Docker guide](https://neo4j.com/docs/operations-manual/current/docker/introduction/).

- **Native installation.** Follow the [Neo4j installation guide](https://neo4j.com/docs/operations-manual/current/installation/) for your platform. Install the required JDK where applicable and start the server. For an extracted distribution, the launch command from its root is `.\bin\neo4j.bat console` in Windows PowerShell or `./bin/neo4j console` in a macOS or Linux shell.

### Verify the connection

With the server running, open Cypher Shell. For Docker:

```sh
docker exec -it crime-network-neo4j cypher-shell -a bolt://localhost:7687 -u neo4j
```

For an extracted native install, run the equivalent command from its root: `.\bin\cypher-shell.bat -a bolt://localhost:7687 -u neo4j` on Windows or `./bin/cypher-shell -a bolt://localhost:7687 -u neo4j` on macOS or Linux.

On a fresh default install, the initial password is `neo4j`. Set a new password when prompted. Password keystrokes are hidden. Run `RETURN 1 AS ok;` at the Cypher prompt and check for `1`. Type `:exit` to return to your shell.

### Optional password reuse

Both Python scripts prompt for your Neo4j password by default. They reuse `NEO4J_PASSWORD` if it is set in the current shell. Set it only in your project shell if you want to avoid repeated prompts.

**Windows PowerShell**

```powershell
$secret = Read-Host 'Neo4j password' -AsSecureString
$env:NEO4J_PASSWORD = [pscredential]::new('neo4j', $secret).GetNetworkCredential().Password
Remove-Variable secret
```

**macOS or Linux (Bash or Zsh)**

```sh
printf 'Neo4j password: '
IFS= read -rs NEO4J_PASSWORD
printf '\n'
export NEO4J_PASSWORD
```

Close the shell to clear its session setting.

### Load the registry, events, and accepted matches

```sh
python load_graph.py --events --matches
```

The default registry is always loaded. `--events` adds calls and transfers, and `--matches` adds only accepted decisions from `data/matches.json`. On a fresh graph using seed 42, expect **500 people, 500 phones, 500 accounts, 500 vehicles, 1,500 ownership links, 100,000 call links, and 20,000 transfer links**. The number of mention links depends on the matching results. Rerunning with the same dataset should preserve the counts. Use a fresh database for a different seed so old and new event records do not mix.

To inspect the evidence on matched links, run this in Cypher Shell:

```cypher
MATCH (p:Person)-[m:MENTIONED_IN]->(r:Record)
RETURN p.person_id, r.source_file, r.record_id, m.match_reason
LIMIT 5;
```

## 6. Run Stage 5 analysis

Back in the project terminal, run:

```sh
python analyze_graph.py --score
```

The command reads Neo4j and uses `data/incidents.csv` for incident times. It writes **`stage5_results.json`** in the current directory with person-to-person links, influence rankings, connector scores, call bursts, money circles, and the source IDs behind the results. `--score` adds the evaluation against `data/ground_truth.json`.

For seed 42, the verified reference run found **4,354 person pairs**, **four dense groups**, and **12 contacts for `P0286`**. It found two call bursts (one in the window before the incident) and two money circles (one passed the amount filter). The scores measure recovery of planted synthetic cases.

### Optional CSV-only run and multi-seed benchmark

For a CSV-only check from a fresh checkout, complete Steps 1 and 2, then run the commands below. The CSV mode runs the same Python analysis without opening Neo4j. Use a distinct output path if you want to retain the live graph result.

```sh
python analyze_graph.py --csv --score --output stage5_csv_results.json
python benchmark_stage5.py --seeds 52 53 54 55 56 57 58 59 60 61
```

The benchmark generates each seed in a temporary directory. It leaves your project data untouched.

## 7. Run the Stage 6 investigation web app

The app needs `data/` and `stage5_results.json` from the steps above. Install its two packages once:

```sh
python -m pip install -r requirements-web.txt
python app.py
```

Open http://localhost:8000. The screens are Overview, Search, Person file, Link finder, Cases, Watchlist and Log. Stop the app with Ctrl+C, and restart it after changing any `.py` file.

To search routes in Neo4j instead of the data files, keep the server running and start the app with `python app.py --neo4j`. It reuses `NEO4J_PASSWORD` or prompts for it.

### Investigator tools

- **Watchlist**: add someone on the Watchlist page or with WATCH + on a person file. Alerts cover new contacts with group members or flagged bridges, money with them, busy days, sightings and cases after a chosen date.
- **Evidence pack**: EVIDENCE PACK on a person, case or link opens a printable page listing every source record ID, with a SHA-256 fingerprint. Use the browser's Print → Save as PDF.
- **Access log**: the Log page shows who searched or opened what, and when.
- **Shared notes**: each case board has notes shared by every linked station.

These are saved in `app_data.db`, which stays local. Click the name box in the top bar to set the officer name used in the log. The name is typed in the browser and is not a login.

## 8. Run Stage 7 case linking

`generate.py` also writes `data/cases.csv`: 63 cases from 20 police stations, with one planted cross-city robbery series and three copycats.

```sh
python link_cases.py SYN-CASE-0041
python link_cases.py --score
python link_cases.py --seeds 62 63 64 65 66 67 68 69 70 71
```

The first command lists similar cases for one case, the second scores the planted series against the answer key, and the third benchmarks fresh datasets. For seed 42, the combined score finds **3 of 3 linked cases with no false alarms and no copycats**.

## 9. Check the app against the answer key

```sh
python -m pip install pytest
python -m pytest tests -q
python evaluate_app.py
python evaluate_app.py --seeds 52 53 54 55 56 57 58 59 60 61 --json evaluation.json
```

Expect **97 passed and 1 skipped**. The skipped test compares Neo4j routes with the data files and runs when `NEO4J_PASSWORD` is set. `evaluate_app.py` scores search, person roles, the link finder and case linking, with timings. Keep `evaluation.json` local unless you want it as evidence.

## Common problems

| Symptom | Check |
|---|---|
| `neo4j.bat` is not recognized | Run it from the extracted Neo4j folder containing `bin`. |
| The Neo4j console seems stuck at `Started.` | The foreground server is running. Use a separate terminal for Python commands. |
| Python cannot connect to Bolt | Check that the server console is open and Cypher Shell can connect to `localhost:7687`. |
| The loader or analyzer asks for a password again | Set the session variable in the same terminal where you run the Python scripts. |
| `match.py` cannot find an extraction file | Complete both copy commands in Step 3. Running the extractor a second time replaces root-level `entities.json`. |
| The app shows "Couldn't load data" or old behaviour | Stop `python app.py` with Ctrl+C and start it again after code changes. |
| Stage 5 counts differ from the reference run | Check the generator seed and whether Neo4j contains a previous dataset. The graph, incident file, and answer key must represent the same run. |

The repository's `.gitignore` already covers `venv/`, `data/`, `entities.json`, `stage5_results.json` and `app_data.db`. Keep the optional `stage5_csv_results.json` and `evaluation.json` local as well.
