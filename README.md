# AI-Powered Criminal Network Analysis System

Minor project based on problem statement 26189. The project uses fictional data and is implemented through **Stage 5 — Graph Analysis and Evaluation**.

The pipeline extracts entities from FIRs and intelligence reports, matches mentions to a fictional registry, loads records and accepted matches into Neo4j, and produces rankings and pattern flags with source record IDs.

## 1. Set up Python

Use **Python 3.12** on Windows. Open PowerShell in the project folder. If you downloaded the repository ZIP, extract it first and open the folder containing `generate.py`, `extract.py`, and `load_graph.py`.

For the original project checkout, use:

```powershell
Set-Location 'E:\minor project\crime-network'
```

Create the virtual environment and install the dependencies once. If the project already has a working `venv`, skip the first line.

```powershell
py -3.12 -m venv venv
$py = '.\venv\Scripts\python.exe'
& $py -m pip install "spacy>=3.8,<3.9" rapidfuzz neo4j
& $py -m spacy download en_core_web_lg
```

The commands below use `$py`, so there is no activation step. When you open a new PowerShell session, return to the project folder and set `$py = '.\venv\Scripts\python.exe'` again.

## 2. Generate the Stage 2 data

```powershell
& $py generate.py --seed 42
```

This generates 11 files under `data/`, including the registry, calls, transactions, incident, FIRs, surveillance, social media, criminal history, intelligence reports, and evaluation inputs. Seed 42 produces **500 people, 100,000 calls, 20,000 transfers, and 2,000 FIRs**. Keep this seed for the reference results below.

## 3. Run Stage 1 extraction on the generated reports

Both extraction runs write to the same root-level `entities.json`. Copy each successful result into `data/` before running extraction on the next source.

```powershell
& $py extract.py data/synthetic_firs.json | Select-Object -Last 5
if ($LASTEXITCODE -ne 0) { throw 'FIR extraction failed' }
Copy-Item .\entities.json .\data\fir_entities.json -Force

& $py evaluate.py data/synthetic_fir_answers.json data/fir_entities.json |
    Select-Object -First 5

& $py extract.py data/intelligence_reports.json | Select-Object -Last 5
if ($LASTEXITCODE -ne 0) { throw 'Intelligence extraction failed' }
Copy-Item .\entities.json .\data\intelligence_entities.json -Force
```

The FIR evaluation prints precision, recall, and F1. The generated FIRs are a synthetic extraction benchmark. The two input files for the Stage 3 matcher are now `data/fir_entities.json` and `data/intelligence_entities.json`.

## 4. Run Stage 3 entity matching

```powershell
& $py match.py
& $py score_matching.py
```

`match.py` writes `data/matches.json`. Each decision identifies its source and carries the observed name, outcome, and reason. Review and unmatched outcomes remain available for inspection. `score_matching.py` uses the answer key to report correct matches, wrong matches, review cases, and misses alongside exact-name baselines.

## 5. Start Neo4j for Stage 4

The project was verified with **Neo4j Community 2026.10.2** and **JDK 21**. Install JDK 21, check it with `java -version`, and download the Community Windows ZIP from the [Neo4j Deployment Center](https://neo4j.com/deployment-center/). Extract it outside the project folder. If Neo4j is already running at `bolt://localhost:7687`, continue to the authentication step.

In a **separate PowerShell window**, change to the extracted folder containing `bin` and `conf`. Adjust the example path to match your installation.

```powershell
Set-Location 'E:\neo4j\neo4j-community-2026.10.2'
$env:NEO4J_HOME = (Get-Location).Path
.\bin\neo4j.bat console
```

Wait for `Started.` and leave that window open. On a fresh install, open Cypher Shell from another PowerShell window, log in with username `neo4j` and initial password `neo4j`, and change it when prompted. Password keystrokes are hidden.

```powershell
& 'E:\neo4j\neo4j-community-2026.10.2\bin\cypher-shell.bat' -a bolt://localhost:7687 -u neo4j
```

In Cypher Shell, run `RETURN 1 AS ok;`. A result of `1` confirms the connection. Type `:exit` to return to PowerShell.

### Authenticate once per project PowerShell session

In the **project** PowerShell window, optionally set the password for the Python scripts. Use the new Neo4j password when prompted.

```powershell
$secret = Read-Host 'Neo4j password' -AsSecureString
$env:NEO4J_PASSWORD = [pscredential]::new('neo4j', $secret).GetNetworkCredential().Password
Remove-Variable secret
```

Both scripts prompt if the variable is absent. Closing the window or running `Remove-Item Env:NEO4J_PASSWORD` clears the session setting.

### Load the registry, events, and accepted matches

```powershell
& $py load_graph.py --events --matches
```

The default registry is always loaded. `--events` adds calls and transfers, and `--matches` adds only accepted decisions from `data/matches.json`. On a fresh graph using seed 42, expect **500 people, 500 phones, 500 accounts, 500 vehicles, 1,500 ownership links, 100,000 call links, and 20,000 transfer links**. The number of mention links depends on the matching results. Rerunning with the same dataset should preserve the counts. Use a fresh database for a different seed so old and new event records do not mix.

To inspect the evidence on matched links, run this in Cypher Shell:

```cypher
MATCH (p:Person)-[m:MENTIONED_IN]->(r:Record)
RETURN p.person_id, r.source_file, r.record_id, m.match_reason
LIMIT 5;
```

## 6. Run Stage 5 analysis

Back in the project PowerShell window, run:

```powershell
& $py analyze_graph.py --score
```

The command reads Neo4j and uses `data/incidents.csv` for incident times. It writes **`stage5_results.json`** in the current directory with person-to-person links, influence rankings, connector scores, call bursts, money circles, and the source IDs behind the results. `--score` adds the evaluation against `data/ground_truth.json`.

For seed 42, the verified reference run found **4,354 person pairs**, **four dense groups**, and **12 contacts for `P0286`**. It found two call bursts (one in the window before the incident) and two money circles (one passed the amount filter). The scores measure recovery of planted synthetic cases.

### Optional CSV-only run and multi-seed benchmark

The CSV mode runs the same Python analysis without opening Neo4j. Use a distinct output path if you want to retain the live graph result.

```powershell
& $py analyze_graph.py --csv --score --output stage5_csv_results.json
& $py benchmark_stage5.py --seeds 52 53 54 55 56 57 58 59 60 61
```

The benchmark generates each seed in a temporary directory. It leaves your project data untouched.

## Common problems

| Symptom | Check |
|---|---|
| `neo4j.bat` is not recognized | Run it from the extracted Neo4j folder containing `bin`. |
| The Neo4j console seems stuck at `Started.` | The foreground server is running. Use the project PowerShell window for Python commands. |
| Python cannot connect to Bolt | Check that the server console is open and Cypher Shell can connect to `localhost:7687`. |
| The loader or analyzer asks for a password again | Run `[bool]$env:NEO4J_PASSWORD` in the current project window. Set it there if it returns `False`. |
| `match.py` cannot find an extraction file | Complete both copy commands in Step 3. Running the extractor a second time replaces root-level `entities.json`. |
| Stage 5 counts differ from the reference run | Check the generator seed and whether Neo4j contains a previous dataset. The graph, incident file, and answer key must represent the same run. |

The repository's `.gitignore` already covers `venv/`, `data/`, `entities.json`, and `stage5_results.json`. Keep the optional `stage5_csv_results.json` local as well.
