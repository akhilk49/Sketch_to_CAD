"""CLI wrapper for the shared actual-STL view renderer."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sketch_to_cad.model_views import render_stl_views

if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('stl',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--label',default='Actual exported CAD mesh')
    args=parser.parse_args()
    render_stl_views(args.stl,args.output,args.label)
