# PharmaChemDB (`DrugDB_Web`)

Full-stack web application and RESTful API built with **Python (Flask)**, **MySQL)**, **HTML5/Jinja2**, **custom CSS**, and **Chart.js** for exploring pharmaceutical compounds integrated with **PubChem** physicochemical descriptors and **UniProt** target bioactivity data.

## Features
- **Home Dashboard (``/``)**: Live relational table statistics, multi-field search bar (drug name, PubChem CID, InChIKey, UniProt accession, gene symbol), and quick-browse top annotated compounds.
- **Interactive Search Results (``/results``)**: Parameterized SQL `JOIN` queries across `drug`, `pubchem_compound`, `drug_bioactivity`, and `uniprot_target` with Chart.js bioactivity outcome pie charts and stacked assay coverage bar plots.
- **Compound Detail View (`/drug/<id>`)**: Full structural identifiers (IUPAC name, Canonical SMILES, InChIKey), quantitative bioassay endpoints (IC<sub>50</sub> / EC<sub>50</sub> / K<sub>i</sub> in &mu;M), and outbound links to PubChem, UniProt, and PubMed.
- **About & Schema Documentation (`/about`)**: Relational schema overview and live REST API documentation.
- **RESTful JSON API (`/api/drug/<query>`)**: Programmatic JSON access to compound metadata and linked bioactivities.

## Setup & Local Execution
1. Import the `pharma` MySQL database dump (`sql/pharma_database.sql`):
   ```bash
   mysql -u root -p < sql/pharma_database.sql
   ```
2. Create and activate the Conda environment:
   ```bash
   conda create -n drug_web python=3.11
   conda activate drug_web
   conda install -c conda-forge flask pymysql pyyaml
   pip install --no-deps flask-mysql
   ```
3. Copy `db.yaml.example` to `db.yaml` and enter your MySQL credentials.
4. Run the Flask server:
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.
