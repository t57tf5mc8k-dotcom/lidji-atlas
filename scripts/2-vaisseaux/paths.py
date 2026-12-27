"""Folders used by the scripts. ATLAS_DATA holds the downloaded and intermediate files (default: scripts/data)."""
import os, pathlib

HERE = pathlib.Path(__file__).resolve().parent
SOURCE = HERE.parent / '1-modeles' / 'source'
MODELS = str(HERE.parent.parent / 'atlas' / 'models') + '/'
DATA = str(pathlib.Path(os.environ.get('ATLAS_DATA', HERE.parent / 'data')).resolve()) + '/'
OUT = DATA + 'out/'
