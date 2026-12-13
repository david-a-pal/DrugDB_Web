from flask import Flask, render_template, request, jsonify
from flaskext.mysql import MySQL
import pymysql
import yaml

app = Flask(__name__)

# Load database credentials from db.yaml (excluded from Git via .gitignore)
with open('db.yaml', 'r') as f:
    db = yaml.safe_load(f)

app.config['MYSQL_DATABASE_HOST'] = db['mysql_host']
app.config['MYSQL_DATABASE_USER'] = db['mysql_user']
app.config['MYSQL_DATABASE_PASSWORD'] = db['mysql_password']
app.config['MYSQL_DATABASE_DB'] = db['mysql_db']

mysql = MySQL(cursorclass=pymysql.cursors.DictCursor)
mysql.init_app(app)


@app.route('/')
@app.route('/home')
def home():
    conn = mysql.connect()
    cursor = conn.cursor()

    # Summary statistics for the Home page
    cursor.execute("SELECT COUNT(*) AS cnt FROM drug")
    drug_count = cursor.fetchone()['cnt']

    cursor.execute("SELECT COUNT(*) AS cnt FROM pubchem_compound")
    compound_count = cursor.fetchone()['cnt']

    cursor.execute("SELECT COUNT(*) AS cnt FROM uniprot_target")
    target_count = cursor.fetchone()['cnt']

    cursor.execute("SELECT COUNT(*) AS cnt FROM drug_bioactivity")
    bioactivity_count = cursor.fetchone()['cnt']

    # Fetch 8 sample drugs for one-click browsing on the Home page
    cursor.execute("""
        SELECT d.ID, d.name, d.molecular_formula, d.molecular_weight,
               p.pubchem_cid, COUNT(b.bioactivity_id) AS assay_count
        FROM drug d
        LEFT JOIN pubchem_compound p ON d.ID = p.drug_id
        LEFT JOIN drug_bioactivity b ON p.pubchem_cid = b.pubchem_cid
        GROUP BY d.ID, d.name, d.molecular_formula, d.molecular_weight, p.pubchem_cid
        ORDER BY assay_count DESC, d.name ASC
        LIMIT 8
    """)
    sample_drugs = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template(
        'home.html',
        drug_count=drug_count,
        compound_count=compound_count,
        target_count=target_count,
        bioactivity_count=bioactivity_count,
        sample_drugs=sample_drugs
    )


@app.route('/results', methods=['GET'])
def results():
    query = request.args.get('q', '').strip()
    search_type = request.args.get('type', 'all')

    conn = mysql.connect()
    cursor = conn.cursor()

    like_term = f"%{query}%"

    if not query:
        sql = """
            SELECT d.ID AS drug_id, d.name,
                   COALESCE(p.molecular_formula, d.molecular_formula) AS molecular_formula,
                   COALESCE(d.molecular_weight, p.molecular_weight) AS molecular_weight,
                   p.pubchem_cid, p.inchikey, p.pubchem_url,
                   COUNT(DISTINCT b.bioactivity_id) AS total_assays,
                   SUM(CASE WHEN LOWER(b.activity_outcome) = 'active' THEN 1 ELSE 0 END) AS active_assays,
                   COUNT(DISTINCT b.target_accession) AS target_count
            FROM drug d
            LEFT JOIN pubchem_compound p ON d.ID = p.drug_id
            LEFT JOIN drug_bioactivity b ON p.pubchem_cid = b.pubchem_cid
            GROUP BY d.ID, d.name, molecular_formula, molecular_weight,
                     p.pubchem_cid, p.inchikey, p.pubchem_url
            ORDER BY d.name ASC
            LIMIT 100
        """
        cursor.execute(sql)
    elif search_type == 'target':
        sql = """
            SELECT d.ID AS drug_id, d.name,
                   COALESCE(p.molecular_formula, d.molecular_formula) AS molecular_formula,
                   COALESCE(d.molecular_weight, p.molecular_weight) AS molecular_weight,
                   p.pubchem_cid, p.inchikey, p.pubchem_url,
                   COUNT(DISTINCT b.bioactivity_id) AS total_assays,
                   SUM(CASE WHEN LOWER(b.activity_outcome) = 'active' THEN 1 ELSE 0 END) AS active_assays,
                   COUNT(DISTINCT b.target_accession) AS target_count
            FROM drug d
            JOIN pubchem_compound p ON d.ID = p.drug_id
            JOIN drug_bioactivity b ON p.pubchem_cid = b.pubchem_cid
            JOIN uniprot_target u ON b.target_accession = u.target_accession
            WHERE u.gene_symbol LIKE %s
               OR u.protein_name LIKE %s
               OR u.uniprot_accession LIKE %s
               OR u.target_accession LIKE %s
            GROUP BY d.ID, d.name, molecular_formula, molecular_weight,
                     p.pubchem_cid, p.inchikey, p.pubchem_url
            ORDER BY active_assays DESC, d.name ASC
        """
        cursor.execute(sql, (like_term, like_term, like_term, like_term))
    else:
        sql = """
            SELECT d.ID AS drug_id, d.name,
                   COALESCE(p.molecular_formula, d.molecular_formula) AS molecular_formula,
                   COALESCE(d.molecular_weight, p.molecular_weight) AS molecular_weight,
                   p.pubchem_cid, p.inchikey, p.pubchem_url,
                   COUNT(DISTINCT b.bioactivity_id) AS total_assays,
                   SUM(CASE WHEN LOWER(b.activity_outcome) = 'active' THEN 1 ELSE 0 END) AS active_assays,
                   COUNT(DISTINCT b.target_accession) AS target_count
            FROM drug d
            LEFT JOIN pubchem_compound p ON d.ID = p.drug_id
            LEFT JOIN drug_bioactivity b ON p.pubchem_cid = b.pubchem_cid
            LEFT JOIN uniprot_target u ON b.target_accession = u.target_accession
            WHERE d.name LIKE %s
               OR CAST(p.pubchem_cid AS CHAR) LIKE %s
               OR p.inchikey LIKE %s
               OR p.iupac_name LIKE %s
               OR u.gene_symbol LIKE %s
               OR u.uniprot_accession LIKE %s
            GROUP BY d.ID, d.name, molecular_formula, molecular_weight,
                     p.pubchem_cid, p.inchikey, p.pubchem_url
            ORDER BY d.name ASC
        """
        cursor.execute(sql, (like_term, like_term, like_term, like_term, like_term, like_term))

    hits = cursor.fetchall()

    # Aggregate statistics across search hits for Chart.js visualization
    total_active = sum(int(row['active_assays'] or 0) for row in hits)
    total_all = sum(int(row['total_assays'] or 0) for row in hits)
    total_other = max(total_all - total_active, 0)

    # Top 10 hits by assay count for bar chart
    top_hits = sorted(hits, key=lambda x: int(x['total_assays'] or 0), reverse=True)[:10]
    chart_labels = [row['name'] for row in top_hits]
    chart_active = [int(row['active_assays'] or 0) for row in top_hits]
    chart_inactive = [max(int(row['total_assays'] or 0) - int(row['active_assays'] or 0), 0) for row in top_hits]

    cursor.close()
    conn.close()

    return render_template(
        'results.html',
        query=query,
        search_type=search_type,
        hits=hits,
        total_active=total_active,
        total_other=total_other,
        chart_labels=chart_labels,
        chart_active=chart_active,
        chart_inactive=chart_inactive
    )


# Consecutive Detail Page for a specific Drug, its PubChem descriptors, and UniProt targets
@app.route('/drug/<int:drug_id>')
def drug_detail(drug_id):
    conn = mysql.connect()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT d.ID AS drug_id, d.name,
               COALESCE(p.molecular_formula, d.molecular_formula) AS molecular_formula,
               COALESCE(d.molecular_weight, p.molecular_weight) AS molecular_weight,
               p.pubchem_cid, p.iupac_name, p.canonical_smiles,
               p.inchikey, p.pubchem_url, p.retrieved_at
        FROM drug d
        LEFT JOIN pubchem_compound p ON d.ID = p.drug_id
        WHERE d.ID = %s
    """, (drug_id,))
    drug = cursor.fetchone()

    bioactivities = []
    outcome_counts = {}
    if drug and drug['pubchem_cid']:
        cursor.execute("""
            SELECT b.bioactivity_id, b.aid, b.sid, b.activity_outcome,
                   b.activity_name, b.activity_value_um, b.assay_name, b.assay_type,
                   b.pubmed_id, b.target_accession,
                   u.uniprot_accession, u.entry_name, u.protein_name,
                   u.gene_symbol, u.ec_number, u.organism, u.uniprot_url
            FROM drug_bioactivity b
            LEFT JOIN uniprot_target u ON b.target_accession = u.target_accession
            WHERE b.pubchem_cid = %s
            ORDER BY (b.target_accession IS NOT NULL AND b.activity_value_um IS NOT NULL) DESC,
                     (b.target_accession IS NOT NULL OR b.activity_value_um IS NOT NULL) DESC,
                     FIELD(LOWER(b.activity_outcome), 'active', 'inconclusive', 'unspecified', 'inactive'),
                     (b.activity_value_um IS NULL) ASC,
                     b.activity_value_um ASC
        """, (drug['pubchem_cid'],))
        bioactivities = cursor.fetchall()

        for row in bioactivities:
            outcome = row['activity_outcome'] or 'Unknown'
            outcome_counts[outcome] = outcome_counts.get(outcome, 0) + 1

    cursor.close()
    conn.close()

    return render_template(
        'drug_detail.html',
        drug=drug,
        bioactivities=bioactivities,
        outcome_counts=outcome_counts
    )


# About Page
@app.route('/about')
def about():
    return render_template('about.html')


# RESTful API Endpoint returning JSON directly via URL
@app.route('/api/drug/<query>', methods=['GET'])
def api_drug(query):
    conn = mysql.connect()
    cursor = conn.cursor()

    like_term = f"%{query.strip()}%"
    cursor.execute("""
        SELECT d.ID AS drug_id, d.name,
               COALESCE(p.molecular_formula, d.molecular_formula) AS molecular_formula,
               CAST(COALESCE(d.molecular_weight, p.molecular_weight) AS FLOAT) AS molecular_weight,
               p.pubchem_cid, p.iupac_name, p.canonical_smiles,
               p.inchikey, p.pubchem_url
        FROM drug d
        LEFT JOIN pubchem_compound p ON d.ID = p.drug_id
        WHERE d.name LIKE %s
           OR CAST(p.pubchem_cid AS CHAR) = %s
           OR p.inchikey = %s
        LIMIT 25
    """, (like_term, query.strip(), query.strip()))
    drugs = cursor.fetchall()

    for item in drugs:
        if item['pubchem_cid']:
            cursor.execute("""
                SELECT b.aid, b.activity_outcome, b.activity_name,
                       CAST(b.activity_value_um AS FLOAT) AS activity_value_um,
                       b.assay_name, b.assay_type, b.pubmed_id,
                       u.uniprot_accession, u.gene_symbol, u.protein_name,
                       u.organism, u.uniprot_url
                FROM drug_bioactivity b
                LEFT JOIN uniprot_target u ON b.target_accession = u.target_accession
                WHERE b.pubchem_cid = %s
                ORDER BY (b.target_accession IS NOT NULL AND b.activity_value_um IS NOT NULL) DESC,
                         (b.target_accession IS NOT NULL OR b.activity_value_um IS NOT NULL) DESC,
                         (b.activity_value_um IS NULL) ASC,
                         b.activity_value_um ASC
                LIMIT 50
            """, (item['pubchem_cid'],))
            item['bioactivities'] = cursor.fetchall()
        else:
            item['bioactivities'] = []

    cursor.close()
    conn.close()

    return jsonify({
        'query': query,
        'count': len(drugs),
        'results': drugs
    })



@app.route("/help")
def help_page():
    return render_template("help.html")


@app.route("/contact")
def contact_page():
    return render_template("contact.html")


if __name__ == "__main__":
    app.run(debug=True)
