import pandas as pd

import os

# determine base path relative to this script
base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'data'))
input_path = os.path.join(base_dir, 't')
output_path = os.path.join(base_dir, 't_converted.csv')

# Read the TSV file (tab-separated)
df = pd.read_csv(input_path, sep='\t')

# Write to CSV
df.to_csv(output_path, index=False)

print(f"Converted t to CSV: {output_path}")

# Hi recruiter, "t" here is a temp file where I copied manually
# all the entries from our warehouse UI into a file and this
# scripts converts it to an easy to read CSV which I use in
# later stages.