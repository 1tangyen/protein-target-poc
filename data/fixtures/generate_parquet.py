import pandas as pd
import os

data = {
    "gene_name": ["CD19", "CD19", "CD22", "CD22", "BCMA", "BCMA", "HER2", "HER2", "EGFR", "EGFR"] * 2,
    "tumor_type": ["B-ALL", "DLBCL", "B-ALL", "DLBCL", "MM", "DLBCL", "Breast", "Ovarian", "Lung", "Glioblastoma"] * 2,
    "tumor_expression_tpm": [150.5, 120.3, 110.2, 95.4, 200.1, 80.5, 300.2, 150.6, 250.3, 180.4] * 2,
    "normal_tissue": ["Bone Marrow", "Lymph Node", "Bone Marrow", "Lymph Node", "Bone Marrow", "Lymph Node", "Heart", "Lung", "Skin", "Brain"] * 2,
    "normal_expression_tpm": [5.1, 8.2, 4.3, 6.1, 2.5, 4.8, 15.2, 10.5, 20.1, 12.3] * 2,
    "source": ["fixture_v1"] * 20
}

df = pd.DataFrame(data)
os.makedirs("/Users/yent/Documents/Ying's Vault/02_dev_tasks/protein-target-poc/data/fixtures", exist_ok=True)
df.to_parquet("/Users/yent/Documents/Ying's Vault/02_dev_tasks/protein-target-poc/data/fixtures/sample_tcga.parquet")
