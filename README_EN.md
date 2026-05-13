# Call Anomaly Pattern Miner

## Project Description

Mining suspicious behavior patterns from HIS call queue logs, helping head nurses and outpatient office staff quickly identify anomalies in the call queue system.

## Core Features

- Read call queue logs exported from HIS as CSV
- Build patient/doctor call sequences
- Mine frequent call patterns using PrefixSpan algorithm
- Detect anomalous behaviors based on low-frequency patterns
- Output CLI-friendly checklists and HTML visual reports

## Usage

```bash
python -m src.main --input data/call_log.csv --output report.html
```

## Project Structure

```
call-anomaly-miner/
├── data/          # Sample data
├── templates/     # HTML report templates
├── src/           # Source code
└── README.md
```
