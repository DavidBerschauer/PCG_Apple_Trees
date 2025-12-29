
# PCG_Trees – Prozeduraler Apfelbaum-Generator

Dieses Projekt erzeugt prozedural eine einfache 3D-Apfelbaum-Struktur (Stamm + Äste) und kann das Ergebnis als JSON exportieren. Falls Blender/`bpy` verfügbar ist, kann zusätzlich eine Visualisierung erfolgen und ein STL exportiert werden.

## Beispiele

![Ein einzelner generierter Baum](examples/single_tree.png)

![Zwei Reihen / mehrere Instanzen](examples/example_2_rows.png)

Im Ordner `examples/` liegen außerdem Beispiel-Outputs:

- `examples/generated_example_1.json`
- `examples/generated_example_1.stl`

## Voraussetzungen

- Python >= 3.11
- Optional für Visualisierung/STL: Blender bzw. `bpy`

Hinweis: Der JSON-Export funktioniert auch ohne Blender. Für `--stl` muss `bpy` verfügbar sein (z.B. durch Ausführung über Blender).

## Installation

Wenn du ein virtuelles Environment nutzt (empfohlen), installiere die Abhängigkeiten aus `pyproject.toml`.

Beispiel mit `pip`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install .
```

## Nutzung

### Hinweis (Refactoring)

Die ursprüngliche Implementierung wurde in ein kleines Paket unter `pcg_trees/` aufgeteilt.
Das Script `generate_trees.py` bleibt als kompatibler Entry-Point bestehen (u.a. für Blender-Aufrufe).

### 1) JSON generieren

```bash
python3 generate_trees.py --json generated_tree.json --no-blender
```

Alternativ (als Modul):

```bash
python3 -m pcg_trees --json generated_tree.json --no-blender
```

Optional: Details (Blätter/Blüten) als Post-Process generieren und in JSON exportieren:

```bash
python3 -m pcg_trees --details --details-seed 123 --json generated_tree_with_details.json --no-blender
```

### 2) JSON + STL (mit Blender/`bpy`)

Wenn `bpy` in deiner Python-Umgebung verfügbar ist:

```bash
python3 generate_trees.py --stl --json generated_tree.json
```

Alternativ über Blender (Headless):

```bash
blender --background --python generate_trees.py -- --stl --json generated_tree.json
```

Alternativ über Blender (Headless) mit Modul-Aufruf:

```bash
blender --background --python -m pcg_trees -- --stl --json generated_tree.json
```

## Parameter

Das Script akzeptiert folgende Argumente:

- `--height` (float, default: `3.5`) – Gesamthöhe des Baums
- `--width` (float, default: `1.0`) – grobe Kronenbreite / Seitenausdehnung
- `--thickness` (float, default: `0.10`) – Stammdicke (als Durchmesser interpretiert)
- `--branching-factor` (float, default: `3.0`) – steuert Astanzahl und Verzweigungen
- `--seed` (int, default: `None`) – reproduzierbare Zufallsinitialisierung
- `--json` (str, default: `generated_tree.json`) – Pfad für den JSON-Export
- `--stl` (Flag) – exportiert zusätzlich STL (benötigt `bpy`)
- `--no-blender` (Flag) – überspringt Schritte, die `bpy` benötigen
- `--details` (Flag) – generiert Details (Blätter/Blüten) nachträglich und schreibt sie ins JSON
- `--details-seed` (int, default: `None`) – optionaler Seed nur für Detail-Platzierung

## Output-Format (JSON)

Der JSON-Export enthält:

- `nodes`: Knoten mit Position und Radius
- `segments`: Verbindungen zwischen Knoten (inkl. Tiefe/Depth)
- `meta`: Metadaten/Parameter

Optional (nur bei `--details`):

- `decorations`: zusätzliche Instanzen nach Typ (unter `decorations.instances`, z.B. `leaf`, `blossom`)

