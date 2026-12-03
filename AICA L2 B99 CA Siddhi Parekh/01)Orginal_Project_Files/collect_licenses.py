"""Collect installed package license files at Windows build time; not legal clearance."""
import sys,shutil
from pathlib import Path
from importlib.metadata import distributions

def collect(dest):
    dest=Path(dest);dest.mkdir(parents=True,exist_ok=True);inventory=[]
    for dist in distributions():
        name=dist.metadata.get('Name','unknown');version=dist.version
        folder=dest/(name+'-'+version);folder.mkdir(exist_ok=True)
        copied=0
        for f in dist.files or []:
            if any(word in f.name.lower() for word in ('license','licence','copying','notice','copyright')) and not f.name.endswith(('.py','.pyc','.pyd')):
                src=Path(dist.locate_file(f))
                if src.is_file() and src.stat().st_size<10_000_000:
                    target=folder/('__'.join(f.parts[-3:]));shutil.copyfile(src,target);copied+=1
        inventory.append(f'{name} {version}: {copied} candidate notice files; {dist.metadata.get("License-Expression") or dist.metadata.get("License") or "Review package license"}')
    (dest/'INVENTORY.txt').write_text('\n'.join(sorted(inventory)),encoding='utf-8')
if __name__=='__main__':collect(sys.argv[1])
