# test_parse.py
import sys, os, time
from app.ingestion.loaders.pdf import parse_pdf

path = sys.argv[1]
print(f"{os.path.getsize(path)/1e6:.1f} MB")
t = time.time()
text = parse_pdf(path)
print(len(text), "chars in", round(time.time() - t, 1), "s")