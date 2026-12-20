import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from f146 import pipeline
import demo_data


def test():
    root = tempfile.mkdtemp()
    d, ids = demo_data.build(os.path.join(tempfile.mkdtemp(), "p.db"), root)
    by = {f["id"]: f for f in d.forms()}
    got = [pipeline.stage(root, by[i])[0] for i in ids]
    assert got == ["Draft", "Approved", "Uploaded and signed", "145 filed", "Complete"], got
    needs = [sorted(pipeline.needs(root, by[i])) for i in ids]
    assert needs == [[], ["upload"], ["dl145", "dl146"], ["dl145"], []], needs
    print("ok pipeline", got)


if __name__ == "__main__":
    test()
