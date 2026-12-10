"""Execute the notebook from a fresh Jupyter kernel, preserving outputs on failure."""
from pathlib import Path
import nbformat
from nbclient import NotebookClient

root=Path(__file__).resolve().parent
path=root/'ML.ipynb'
nb=nbformat.read(path,as_version=4)
client=NotebookClient(nb,timeout=900,kernel_name='python3',resources={'metadata':{'path':str(root)}})
try:
    client.execute()
finally:
    nbformat.write(nb,path)
print('NOTEBOOK EXECUTED')
